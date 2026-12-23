"""End-to-end orchestration: fetch -> IST/AI prefilter -> dedupe -> Groq score -> Drafts + Digest + Store."""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from job_agent.digest_formatter import format_digest_html, format_digest_markdown, split_action_groups
from job_agent.filters.groq_evaluator import GroqEvaluator
from job_agent.filters.prefilter import evaluate_prefilter
from job_agent.gmail_client import GmailClient, resolve_resume_attachment
from job_agent.models import FitAssessment, JobPosting
from job_agent.sources.apify_posts import fetch_linkedin_posts
from job_agent.sources.free_boards import fetch_all_free_boards
from job_agent.sources.linkedin_jobs import fetch_linkedin_public_jobs
from job_agent.store import SeenJobStore

logger = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30), name="IST")


@dataclass(frozen=True)
class MatchedJob:
    posting: JobPosting
    assessment: FitAssessment
    draft_created: bool = False


@dataclass(frozen=True)
class RunConfig:
    candidate_profile: dict
    boards_config: dict
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    apify_token: str = ""
    apify_max_posts: int = 10
    enable_linkedin_public_jobs: bool = False
    enable_free_ats_boards: bool = True
    enable_remote_apis: bool = True
    max_required_years: int = 3
    min_fit_score: int = 7
    max_drafts_per_run: int = 25
    today_mode: str = "24h"
    dry_run: bool = False
    send_digest_email: bool = True
    trigger_kind: str = "manual"
    allow_interactive_oauth: bool = True
    database_url: str = ""
    db_path: Path = Path("data/seen_jobs.db")
    output_dir: Path = Path("output")
    resume_pdf: Path | None = None
    credentials_file: Path = Path("credentials.json")
    token_file: Path = Path("token.json")
    digest_recipient: str = ""


def _fallback_assessment(posting: JobPosting, clean_emails: list[str], min_years: int | None) -> FitAssessment:
    target = clean_emails[0] if clean_emails else ""
    return FitAssessment(
        is_ai_engineer_role=True,
        max_years_required=min_years,
        location_eligible=True,
        fit_score=8,
        target_email=target,
        reason="Passed Stage-1 AI Engineer + IST today prefilter (Groq skipped: dry-run/no key).",
        draft_subject=f"Application for {posting.title[:60]} — Sathwik Kotha",
        draft_body=(
            f"Hi,\n\nI saw your post for {posting.title}. I am an AI Engineer with ~1.2 years of production "
            "experience building multi-tenant RAG systems, agentic tool-calling, and evaluation harnesses "
            "(TrueCore AI Assist & CodeSeek) using Python, FastAPI, Java/Spring Boot, and Qdrant.\n\n"
            "I have attached my resume and would welcome a brief conversation.\n\nBest regards,\nSathwik Kotha"
        )
        if target
        else "",
        career_form_blurb=(
            "I build production RAG and agentic tool-calling systems across Python/FastAPI, Java/Spring Boot, "
            "and Qdrant, with hands-on experience in hybrid search, RRF reranking, LLM guardrails, and "
            "evaluation harnesses."
        ),
    )


def _to_run_item(category: str, job: MatchedJob) -> dict[str, Any]:
    p = job.posting
    a = job.assessment
    return {
        "uid": p.uid,
        "category": category,
        "source": p.source,
        "title": p.title,
        "company": p.company,
        "location": p.location,
        "url": p.url,
        "apply_url": p.apply_url or p.url,
        "fit_score": a.fit_score,
        "target_email": a.target_email,
        "reason": a.reason,
        "draft_subject": a.draft_subject,
        "draft_body": a.draft_body,
        "career_form_blurb": a.career_form_blurb,
        "draft_created": job.draft_created,
    }


def run_pipeline(cfg: RunConfig, now_utc: datetime | None = None) -> dict[str, Any]:
    now = now_utc or datetime.now(timezone.utc)
    started_at = now.isoformat()
    today_str = now.astimezone(IST).strftime("%Y-%m-%d")
    run_id = f"{today_str}_{now.strftime('%H%M%S')}_{uuid.uuid4().hex[:6]}"

    store = SeenJobStore(cfg.db_path, database_url=cfg.database_url)
    gmail: GmailClient | None = None
    gmail_error = ""
    evaluator: GroqEvaluator | None = None
    raw: list[JobPosting] = []
    drafts: list[MatchedJob] = []
    career_links: list[MatchedJob] = []
    rejected_stage2: list[MatchedJob] = []
    prefiltered_count = 0
    eval_errors = 0

    try:
        if not cfg.dry_run:
            stored_tok = str(store.get_setting("gmail_token_json", "") or "")
            try:
                gmail = GmailClient.from_env(
                    credentials_file=cfg.credentials_file,
                    token_file=cfg.token_file,
                    stored_token_json=stored_tok,
                    allow_interactive=cfg.allow_interactive_oauth,
                    on_token_refresh=lambda tok: store.set_setting("gmail_token_json", tok),
                )
            except Exception as exc:
                gmail_error = f"Gmail OAuth failed (matches saved to dashboard only): {exc}"
                logger.warning("Gmail auth unavailable for this run: %s", exc)
        stored_b64 = str(store.get_setting("resume_pdf_base64", "") or "")
        stored_name = str(store.get_setting("resume_pdf_name", "") or "")
        resume_bytes = resolve_resume_attachment(cfg.resume_pdf, stored_b64=stored_b64, stored_name=stored_name)

        if cfg.apify_token:
            raw.extend(
                fetch_linkedin_posts(
                    cfg.apify_token,
                    cfg.boards_config.get("linkedin_post_queries", []),
                    max_posts_per_query=cfg.apify_max_posts,
                )
            )
        if cfg.enable_linkedin_public_jobs:
            raw.extend(fetch_linkedin_public_jobs(cfg.boards_config.get("linkedin_job_queries", [])))
        if cfg.enable_free_ats_boards:
            raw.extend(
                fetch_all_free_boards(
                    cfg.boards_config.get("greenhouse_boards", []),
                    cfg.boards_config.get("lever_boards", []),
                    cfg.boards_config.get("ashby_boards", []),
                    include_remote_apis=cfg.enable_remote_apis,
                )
            )

        evaluator = (
            GroqEvaluator(cfg.groq_api_key, cfg.candidate_profile, model=cfg.groq_model)
            if cfg.groq_api_key
            else None
        )
        seen_uids = store.load_seen_uids()

        for posting in raw:
            if posting.uid in seen_uids:
                continue
            decision = evaluate_prefilter(
                posting,
                max_required_years=cfg.max_required_years,
                now_utc=now,
                today_mode=cfg.today_mode,
            )
            if not decision.kept:
                continue
            prefiltered_count += 1

            try:
                assessment = (
                    evaluator.assess(posting, decision.clean_emails)
                    if evaluator is not None
                    else _fallback_assessment(posting, decision.clean_emails, decision.min_years_found)
                )
            except Exception as exc:
                eval_errors += 1
                logger.warning("Skipping %s after Groq failure (will retry next run): %s", posting.uid, exc)
                continue
            too_senior = (
                assessment.max_years_required is not None
                and assessment.max_years_required > cfg.max_required_years
            )
            if (
                not assessment.is_ai_engineer_role
                or not assessment.location_eligible
                or assessment.fit_score < cfg.min_fit_score
                or too_senior
            ):
                rejected_stage2.append(MatchedJob(posting, assessment))
                if not cfg.dry_run:
                    seen_uids.add(posting.uid)
                    store.mark_seen(
                        posting.uid,
                        posting.source,
                        posting.title,
                        posting.company,
                        assessment.fit_score,
                        assessment.reason,
                    )
                continue

            if posting.source == "linkedin_post" and assessment.target_email and len(drafts) < cfg.max_drafts_per_run:
                draft_created = False
                if gmail is not None:
                    gmail.create_draft(
                        assessment.target_email,
                        assessment.draft_subject,
                        assessment.draft_body,
                        cfg.resume_pdf,
                        resume_bytes=resume_bytes,
                    )
                    draft_created = True
                drafts.append(MatchedJob(posting, assessment, draft_created=draft_created))
            else:
                career_links.append(MatchedJob(posting, assessment))

            if not cfg.dry_run:
                seen_uids.add(posting.uid)
                store.mark_seen(
                    posting.uid,
                    posting.source,
                    posting.title,
                    posting.company,
                    assessment.fit_score,
                    assessment.reason,
                )

        career_links.sort(key=lambda m: m.assessment.fit_score, reverse=True)
        drafts.sort(key=lambda m: m.assessment.fit_score, reverse=True)
        post_links, board_links = split_action_groups(career_links)

        stats: dict[str, Any] = {
            "run_id": run_id,
            "date_ist": today_str,
            "scraped": len(raw),
            "prefiltered": prefiltered_count,
            "drafts": len(drafts),
            "post_links": len(post_links),
            "ats_links": len(board_links),
            "career_links": len(career_links),
            "skipped": len(rejected_stage2),
            "eval_errors": eval_errors,
            "min_fit_score": cfg.min_fit_score,
        }
        digest_md = format_digest_markdown(today_str, drafts, career_links, rejected_stage2, stats)
        digest_html = format_digest_html(today_str, drafts, career_links, rejected_stage2, stats)

        if gmail is not None and cfg.send_digest_email and cfg.digest_recipient and (drafts or career_links):
            subj = (
                f"AI Engineer Digest ({today_str}): {len(drafts)} drafts, "
                f"{len(post_links)} forms, {len(board_links)} ATS"
            )
            gmail.send_digest(
                cfg.digest_recipient,
                subj,
                digest_md,
                html_body=digest_html,
            )

        eval_note = f"{eval_errors} job(s) skipped due to Groq errors" if eval_errors else ""
        notes = [m for m in (gmail_error, eval_note) if m]
        run_status = "partial" if gmail_error else "completed"
        finished_at = datetime.now(timezone.utc).isoformat()
        store.save_run(
            run_id=run_id,
            started_at=started_at,
            finished_at=finished_at,
            date_ist=today_str,
            trigger_kind=cfg.trigger_kind,
            status=run_status,
            stats=stats,
            digest_html=digest_html,
            digest_md=digest_md,
            error_text=" | ".join(notes),
        )
        items = (
            [_to_run_item("draft", m) for m in drafts]
            + [_to_run_item("post_link", m) for m in post_links]
            + [_to_run_item("ats_link", m) for m in board_links]
            + [_to_run_item("skipped", m) for m in rejected_stage2]
        )
        store.save_run_items(run_id, items)

        cfg.output_dir.mkdir(parents=True, exist_ok=True)
        (cfg.output_dir / f"digest_{today_str}.md").write_text(digest_md, encoding="utf-8")
        (cfg.output_dir / f"digest_{today_str}.html").write_text(digest_html, encoding="utf-8")
        drafts_payload = [
            {"posting": m.posting.model_dump(mode="json"), "assessment": m.assessment.model_dump()}
            for m in drafts
        ]
        (cfg.output_dir / f"drafts_{today_str}.json").write_text(
            json.dumps(drafts_payload, indent=2),
            encoding="utf-8",
        )
        return stats
    except Exception as exc:
        if not cfg.dry_run:
            try:
                store.save_run(
                    run_id=run_id,
                    started_at=started_at,
                    finished_at=datetime.now(timezone.utc).isoformat(),
                    date_ist=today_str,
                    trigger_kind=cfg.trigger_kind,
                    status="failed",
                    stats={
                        "run_id": run_id,
                        "date_ist": today_str,
                        "scraped": len(raw),
                        "prefiltered": prefiltered_count,
                        "drafts": len(drafts),
                        "career_links": len(career_links),
                        "skipped": len(rejected_stage2),
                        "eval_errors": eval_errors,
                        "min_fit_score": cfg.min_fit_score,
                    },
                    error_text=str(exc)[:1000],
                )
            except Exception:
                logger.exception("Failed to record failed pipeline run")
        raise
    finally:
        if evaluator is not None:
            evaluator.close()
        store.close()
