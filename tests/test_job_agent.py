import base64
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from job_agent.digest_formatter import format_digest_html, format_digest_markdown
from job_agent.filters.groq_evaluator import SYSTEM_PROMPT, GroqEvaluator, _sanitize_copy
from job_agent.filters.prefilter import clean_emails, evaluate_prefilter, is_posted_today
from job_agent.gmail_client import _build_mime_message, resolve_resume_attachment
from job_agent.models import FitAssessment, JobPosting
from job_agent.pipeline import MatchedJob, RunConfig, run_pipeline
from job_agent.settings_service import (
    UiSettingsPayload,
    load_effective_settings,
    save_ui_settings,
    should_run_scheduled_tick,
)
from job_agent.sources.apify_posts import _parse_iso, _pick_apply_url
from job_agent.sources.linkedin_jobs import parse_linkedin_detail, parse_linkedin_search_cards
from job_agent.store import SeenJobStore
from job_agent.web import app


def _utc(year: int, month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def test_strict_ist_today_filter():
    # 2026-12-15 03:00 UTC = 08:30 IST (Dec 15)
    now = _utc(2026, 12, 15, 3, 0)
    # 2026-12-14 18:00 UTC = 2026-12-14 23:30 IST (yesterday in IST, even though <10h ago!)
    yesterday_ist = JobPosting(
        uid="1",
        source="linkedin_job",
        title="AI Engineer",
        url="https://example.com/1",
        description="Hiring AI Engineer with RAG and Python experience.",
        posted_at=_utc(2026, 12, 14, 18, 0),
    )
    today_ist = yesterday_ist.model_copy(update={"posted_at": _utc(2026, 12, 14, 19, 0)})  # 00:30 IST Dec 15

    assert not is_posted_today(yesterday_ist, now_utc=now, mode="ist_day")
    assert is_posted_today(yesterday_ist, now_utc=now, mode="24h")
    assert is_posted_today(today_ist, now_utc=now, mode="ist_day")


def test_prefilter_enforces_ai_role_and_experience_cap_without_false_rejections():
    now = _utc(2026, 12, 15, 5, 0)

    # Reject non-AI role that mentions AI in passing
    non_ai = JobPosting(
        uid="a",
        source="linkedin_post",
        title="Hiring React Frontend Engineer",
        url="https://linkedin.com/1",
        description="We are an AI startup hiring a React Frontend Engineer in India. Email hr@startup.in",
        posted_at=now,
        emails_in_text=["hr@startup.in"],
    )
    assert evaluate_prefilter(non_ai, max_required_years=3, now_utc=now).reason == "not_ai_engineer_role"

    # Reject Senior title and 7+ years experience separately
    senior = JobPosting(
        uid="b",
        source="linkedin_job",
        title="Senior AI Engineer",
        location="Bengaluru, India",
        url="https://linkedin.com/2",
        description="Looking for an AI Engineer building production LLM and RAG platforms in Bengaluru.",
        posted_at=now,
    )
    assert evaluate_prefilter(senior, max_required_years=3, now_utc=now).reason == "senior_exec_role"

    over_exp = senior.model_copy(
        update={
            "title": "AI Engineer",
            "description": "Looking for an AI Engineer with 7+ years experience building ML platforms.",
        }
    )
    assert evaluate_prefilter(over_exp, max_required_years=3, now_utc=now).reason == "experience_too_high_7y"

    # Accept 1-3 yrs AI Engineer even if post mentions "10-year-old company" or "mentor interns"
    good = JobPosting(
        uid="c",
        source="linkedin_post",
        title="Hiring AI Engineer (1-3 years)",
        location="Hyderabad, India",
        url="https://linkedin.com/3",
        description=(
            "Our 10-year-old SaaS company is hiring an AI Engineer (1-3 years experience) to build RAG "
            "pipelines with Python and Qdrant and mentor junior interns. Send CV to careers@acme.in"
        ),
        posted_at=now,
        emails_in_text=["noreply@acme.in", "careers@acme.in", "logo@2x.png"],
    )
    decision = evaluate_prefilter(good, max_required_years=3, now_utc=now)
    assert decision.kept
    assert decision.clean_emails == ["careers@acme.in"]
    assert clean_emails(["no-reply@x.com", "accommodations@co.ai", "hr@real.ai"]) == ["hr@real.ai"]

    # Reject non-AI ATS titles even when company intro mentions "Generative AI"
    ats_non_ai = JobPosting(
        uid="d",
        source="ats_ashby",
        title="Deal Operations Analyst",
        location="Bengaluru, India",
        url="https://jobs.ashbyhq.com/x/1",
        description="We build Generative AI tools for law firms. Email accommodations@x.ai for disability help.",
        posted_at=now,
        emails_in_text=["accommodations@x.ai"],
    )
    assert evaluate_prefilter(ats_non_ai, max_required_years=3, now_utc=now).reason == "not_ai_engineer_role"

    # Reject foreign-only locations like "United States" or "Tokyo, Japan"
    us_only = JobPosting(
        uid="e",
        source="ats_greenhouse",
        title="AI Engineer",
        location="United States",
        url="https://boards.greenhouse.io/x/2",
        description="Build production RAG and LLM agents with Python, FastAPI, and Qdrant vector search.",
        posted_at=now,
    )
    assert evaluate_prefilter(us_only, max_required_years=3, now_utc=now).reason == "location_or_auth_ineligible"

    iit_only = JobPosting(
        uid="f",
        source="linkedin_post",
        title="Hiring GenAI Engineer (0-2 yrs)",
        url="https://linkedin.com/4",
        description="Eligibility: IIT Background Only. Hiring GenAI Engineer in Bangalore. Email hr@x.com",
        posted_at=now,
        emails_in_text=["hr@x.com"],
    )
    assert evaluate_prefilter(iit_only, max_required_years=3, now_utc=now).reason == "college_restriction"
    assert _parse_iso({"date": "2026-12-15T06:09:38.062Z", "timestamp": 1797314978062}) is not None

    link_post = JobPosting(
        uid="g",
        source="linkedin_post",
        title="Hiring AI Engineer in Bengaluru",
        url="https://linkedin.com/5",
        description="We are hiring an AI Engineer (RAG, LLM agents) in Bengaluru! Apply here: https://careers.example.com/ai-engineer",
        posted_at=now,
        emails_in_text=[],
    )
    link_decision = evaluate_prefilter(link_post, max_required_years=3, now_utc=now)
    assert link_decision.kept and link_decision.clean_emails == []

    opt_post = JobPosting(
        uid="h",
        source="linkedin_post",
        title="WE'RE HIRING | Junior AI Engineer | USA-Based Candidates Only",
        url="https://linkedin.com/6",
        description="Junior AI Engineer for OPT/CPT/F1 candidates. Email hr@usonly.com",
        posted_at=now,
        emails_in_text=["hr@usonly.com"],
    )
    assert evaluate_prefilter(opt_post, max_required_years=3, now_utc=now).reason == "location_or_auth_ineligible"

    mts_ai = JobPosting(
        uid="i",
        source="ats_ashby",
        title="Member of Technical Staff",
        location="Bengaluru, India",
        url="https://jobs.ashbyhq.com/sarvam/9",
        description="Build multi-agent RAG orchestration, LLM tool-calling, and Qdrant retrieval pipelines (1-3 yrs).",
        posted_at=now,
    )
    assert evaluate_prefilter(mts_ai, max_required_years=3, now_utc=now).kept is True

    staff_ai = JobPosting(
        uid="j",
        source="ats_greenhouse",
        title="Staff AI Engineer",
        location="Bengaluru, India",
        url="https://boards.greenhouse.io/x/9",
        description="Lead architecture across production RAG pipelines, LLM inference, and distributed systems.",
        posted_at=now,
    )
    assert evaluate_prefilter(staff_ai, max_required_years=3, now_utc=now).reason == "senior_exec_role"

    crud_backend = JobPosting(
        uid="k",
        source="ats_greenhouse",
        title="Backend Engineer",
        location="Hyderabad, India",
        url="https://boards.greenhouse.io/x/10",
        description="Build Spring Boot microservices and MySQL schemas. Use Copilot/Cursor to ship faster.",
        posted_at=now,
    )
    assert evaluate_prefilter(crud_backend, max_required_years=3, now_utc=now).reason == "not_ai_engineer_role"

    meltwater_words = JobPosting(
        uid="l",
        source="linkedin_post",
        title="Meltwater is hiring an AI Engineer in Hyderabad",
        url="https://linkedin.com/7",
        description=(
            "Meltwater is hiring an AI Engineer in Hyderabad.\n"
            "Five plus years of experience is expected, with strong Python and LLM fundamentals. https://lnkd.in/x"
        ),
        posted_at=now,
    )
    assert evaluate_prefilter(meltwater_words, max_required_years=3, now_utc=now).reason == "experience_too_high_5y"

    multi_role_post = JobPosting(
        uid="m",
        source="linkedin_post",
        title="We're hiring! Two open roles",
        url="https://linkedin.com/8",
        description=(
            "We're hiring! Two open roles\n"
            "1️⃣ AI Engineer | Bangalore / Hyderabad (Hybrid)\n"
            "Agents that call tools, Python, Docker, guardrails.\n"
            "2️⃣ Java Backend Developer | Bangalore (Hybrid)\n"
            "For someone with 5+ years who can join within 15 days.\n"
            "Share resume at hr@humanwiz.space"
        ),
        posted_at=now,
        emails_in_text=["hr@humanwiz.space"],
    )
    multi_dec = evaluate_prefilter(multi_role_post, max_required_years=3, now_utc=now)
    assert multi_dec.kept is True and multi_dec.clean_emails == ["hr@humanwiz.space"]
    assert _sanitize_copy("Built RAG with sub-second response times.") == "Built RAG with <1.5s response times."


def test_linkedin_html_parsers_extract_external_apply_url():
    cards_html = """
    <ul>
      <li>
        <a class="base-card__full-link" href="https://www.linkedin.com/jobs/view/4123456789?trk=abc"></a>
        <h3 class="base-search-card__title">AI Engineer</h3>
        <h4 class="base-search-card__subtitle">Acme AI</h4>
        <span class="job-search-card__location">Bengaluru, India</span>
        <time datetime="2026-12-15">2 hours ago</time>
      </li>
    </ul>
    """
    cards = parse_linkedin_search_cards(cards_html)
    assert len(cards) == 1
    assert cards[0]["job_id"] == "4123456789"
    assert cards[0]["title"] == "AI Engineer"

    detail_html = """
    <div class="show-more-less-html__markup">Build LLM RAG pipelines in Python and FastAPI.</div>
    <code id="applyUrl">"https://boards.greenhouse.io/acmeai/jobs/999"</code>
    """
    desc, apply_url = parse_linkedin_detail(detail_html)
    assert "LLM RAG" in desc
    assert apply_url == "https://boards.greenhouse.io/acmeai/jobs/999"


def test_groq_evaluator_retries_429_and_parses_structured_json():
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(429, headers={"retry-after": "0.01"})
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"is_ai_engineer_role": true, "max_years_required": 2, '
                                '"location_eligible": true, "fit_score": 9, '
                                '"target_email": "hr@acme.ai", "reason": "Strong RAG & Python fit.", '
                                '"draft_subject": "AI Engineer Application - Sathwik Kotha", '
                                '"draft_body": "Hi, I build RAG systems...", '
                                '"career_form_blurb": "Built TrueCore AI Assist and CodeSeek."}'
                            )
                        }
                    }
                ]
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    evaluator = GroqEvaluator("fake-key", {"name": "Sathwik"}, min_interval_s=0.0, client=client)
    posting = JobPosting(
        uid="p1",
        source="linkedin_post",
        title="AI Engineer",
        url="https://linkedin.com/p1",
        description="Hiring AI Engineer with RAG experience. Email hr@acme.ai",
    )
    res = evaluator.assess(posting, ["hr@acme.ai"])
    assert attempts["n"] == 2
    assert res.fit_score == 9
    assert res.target_email == "hr@acme.ai"


def test_store_and_pipeline_dry_run(tmp_path: Path):
    db = tmp_path / "seen.db"
    store = SeenJobStore(db)
    assert not store.has_seen("x1")
    store.mark_seen("x1", "ats_greenhouse", "AI Engineer", "Acme", 9)
    assert store.has_seen("x1")
    store.close()

    cfg = RunConfig(
        candidate_profile={"name": "Sathwik Kotha"},
        boards_config={},
        enable_linkedin_public_jobs=False,
        enable_free_ats_boards=False,
        dry_run=True,
        db_path=tmp_path / "run.db",
        output_dir=tmp_path / "out",
    )
    stats = run_pipeline(cfg, now_utc=_utc(2026, 12, 15, 5, 0))
    assert stats["scraped"] == 0
    assert (tmp_path / "out" / "digest_2026-12-15.md").is_file()
    assert (tmp_path / "out" / "digest_2026-12-15.html").is_file()


def test_pick_apply_url_prefers_google_form_and_strips_punctuation():
    post_text = "About us: https://acme.ai. Apply via Google Form: https://forms.gle/xyz987."
    assert _pick_apply_url(post_text, "https://linkedin.com/p") == "https://forms.gle/xyz987"
    assert ">=30%" in SYSTEM_PROMPT


def test_html_digest_sections_and_mime_alternative():
    draft_job = MatchedJob(
        posting=JobPosting(
            uid="d1",
            source="linkedin_post",
            title="Hiring AI Engineer",
            company="Founder A",
            url="https://linkedin.com/p1",
            description="Build RAG agents. Email hr@a.ai",
        ),
        assessment=FitAssessment(
            is_ai_engineer_role=True,
            max_years_required=2,
            location_eligible=True,
            fit_score=9,
            target_email="hr@a.ai",
            reason="Core RAG & agents role.",
            draft_subject="App",
            draft_body="Hi",
            career_form_blurb="Built RAG.",
        ),
    )
    form_job = MatchedJob(
        posting=JobPosting(
            uid="f1",
            source="linkedin_post",
            title="GenAI Engineer <India>",
            company="Startup B",
            url="https://linkedin.com/p2",
            apply_url="https://forms.gle/form123",
            description="Apply form",
        ),
        assessment=FitAssessment(
            is_ai_engineer_role=True,
            max_years_required=2,
            location_eligible=True,
            fit_score=8,
            target_email="",
            reason="LLM orchestration focus.",
            draft_subject="",
            draft_body="",
            career_form_blurb="Built CodeSeek.",
        ),
    )
    ats_job = MatchedJob(
        posting=JobPosting(
            uid="a1",
            source="ats_ashby",
            title="AI Engineer",
            company="sarvam",
            location="Bengaluru, India",
            url="https://jobs.ashbyhq.com/sarvam/1",
            apply_url="https://jobs.ashbyhq.com/sarvam/1/application",
            description="RAG + Agents",
        ),
        assessment=FitAssessment(
            is_ai_engineer_role=True,
            max_years_required=2,
            location_eligible=True,
            fit_score=8,
            target_email="",
            reason="Sarvam Bengaluru AI fit.",
            draft_subject="",
            draft_body="",
            career_form_blurb="Built TrueCore AI Assist.",
        ),
    )
    stats = {"scraped": 10, "prefiltered": 3, "min_fit_score": 7}
    md = format_digest_markdown("2026-12-16", [draft_job], [form_job, ats_job], [], stats)
    html_out = format_digest_html("2026-12-16", [draft_job], [form_job, ats_job], [], stats)
    assert "Google Forms & Direct Post Links" in md
    assert "https://forms.gle/form123" in html_out
    assert "sarvam" in html_out
    assert "&lt;India&gt;" in html_out
    msg = _build_mime_message("u@example.com", "Digest", md, html_body=html_out)
    assert "raw" in msg and len(msg["raw"]) > 50


def test_schedule_gate_settings_persistence_and_resume_base64(monkeypatch, tmp_path: Path):
    # 12:15 IST = 06:45 UTC; check 06:40 UTC (12:10 IST) vs 06:46 UTC (12:16 IST)
    assert should_run_scheduled_tick(_utc(2026, 12, 16, 6, 40), "12:15", True, False) is False
    assert should_run_scheduled_tick(_utc(2026, 12, 16, 6, 46), "12:15", True, False) is True
    assert should_run_scheduled_tick(_utc(2026, 12, 16, 6, 46), "12:15", True, True) is False
    assert should_run_scheduled_tick(_utc(2026, 12, 16, 6, 46), "12:15", False, False) is False

    store = SeenJobStore(tmp_path / "settings.db")
    try:
        save_ui_settings(
            store,
            UiSettingsPayload(
                schedule_time_ist="11:45",
                min_fit_score=8,
                boards_config={"ashby_boards": ["sarvam"]},
            ),
        )
        eff = load_effective_settings(store, boards_path=tmp_path / "missing.json")
        assert eff["schedule_time_ist"] == "11:45"
        assert eff["min_fit_score"] == 8
        assert eff["boards_config"]["ashby_boards"] == ["sarvam"]
    finally:
        store.close()

    monkeypatch.setenv("RESUME_PDF_BASE64", base64.b64encode(b"%PDF-1.4 mock").decode("ascii"))
    monkeypatch.setenv("RESUME_PDF_NAME", "CloudResume.pdf")
    att = resolve_resume_attachment(tmp_path / "nonexistent.pdf")
    assert att == ("CloudResume.pdf", b"%PDF-1.4 mock")
    att_db = resolve_resume_attachment(
        tmp_path / "nonexistent.pdf",
        stored_b64=base64.b64encode(b"%PDF-1.5 db").decode("ascii"),
        stored_name="DbResume.pdf",
    )
    assert att_db == ("DbResume.pdf", b"%PDF-1.5 db")


def test_web_auth_settings_and_cron_tick(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "web.db"))
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("RESUME_PDF_PATH", str(tmp_path / "missing.pdf"))
    monkeypatch.setenv("RESUME_PDF_BASE64", "")
    monkeypatch.setenv("DASHBOARD_PASSWORD", "secret-pass")
    monkeypatch.setenv("CRON_SECRET", "cron-secret")
    monkeypatch.setenv("SESSION_SECRET", "sess-secret")

    client = TestClient(app)
    assert client.get("/healthz").json() == {"ok": True}
    assert client.get("/api/dashboard").status_code == 401
    assert client.post("/api/tick?secret=wrong").status_code == 401

    login_bad = client.post("/login", data={"password": "nope"}, follow_redirects=False)
    assert login_bad.status_code == 401

    login_ok = client.post("/login", data={"password": "secret-pass"}, follow_redirects=False)
    assert login_ok.status_code == 303

    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    assert dash.json()["settings"]["schedule_time_ist"] == "12:15"
    assert dash.json()["integrations"]["resume"] is False

    up = client.post(
        "/api/upload-resume",
        json={
            "filename": "MyResume.pdf",
            "content_b64": base64.b64encode(b"%PDF-1.4 test-bytes").decode("ascii"),
        },
    )
    assert up.status_code == 200
    assert client.get("/api/dashboard").json()["integrations"]["resume"] is True

    saved = client.post(
        "/api/settings",
        json={"schedule_time_ist": "23:59", "schedule_enabled": True, "min_fit_score": 8},
    )
    assert saved.status_code == 200
    assert client.get("/api/dashboard").json()["settings"]["schedule_time_ist"] == "23:59"

    # Disable schedule and verify tick respects it cleanly without executing scraper
    client.post("/api/settings", json={"schedule_time_ist": "12:15", "schedule_enabled": False})
    tick = client.post("/api/tick?secret=cron-secret")
    assert tick.status_code == 200
    assert tick.json()["ran"] is False
    st = client.get("/api/run-status")
    assert st.status_code == 200 and st.json()["running"] is False

    store = SeenJobStore(tmp_path / "batch.db")
    try:
        store.mark_seen("u1", "ats_ashby", "AI Engineer", "Sarvam", 8)
        assert store.load_seen_uids() == {"u1"}
    finally:
        store.close()


def test_gmail_stored_token_beats_env_and_pipeline_survives_gmail_or_groq_errors(monkeypatch, tmp_path: Path):
    import json

    from job_agent.gmail_client import GmailClient

    monkeypatch.setenv("GMAIL_TOKEN_JSON", json.dumps({"token": "env-stale", "refresh_token": "r1"}))
    captured: dict[str, str] = {}

    def fake_init(self, **kwargs):
        captured["token_json"] = kwargs.get("token_json", "")

    monkeypatch.setattr(GmailClient, "__init__", fake_init)
    GmailClient.from_env(stored_token_json=json.dumps({"token": "db-fresh", "refresh_token": "r2"}))
    assert "db-fresh" in captured["token_json"]

    # Groq retries transient 503 + transport error
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise httpx.ConnectError("blip", request=request)
        if attempts["n"] == 2:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"is_ai_engineer_role": true, "max_years_required": 2, '
                                '"location_eligible": true, "fit_score": 8, '
                                '"target_email": "hr@acme.ai", "reason": "Good fit.", '
                                '"draft_subject": "App", "draft_body": "Hi, I build RAG.", '
                                '"career_form_blurb": "I build RAG."}'
                            )
                        }
                    }
                ]
            },
        )

    ev = GroqEvaluator(
        "k",
        {"name": "Sathwik"},
        min_interval_s=0.0,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    monkeypatch.setattr("time.sleep", lambda _s: None)
    out = ev.assess(
        JobPosting(
            uid="t1",
            source="linkedin_post",
            title="AI Engineer",
            url="https://linkedin.com/t1",
            description="Hiring AI Engineer with RAG in India. Email hr@acme.ai",
        ),
        ["hr@acme.ai"],
    )
    assert attempts["n"] == 3 and out.fit_score == 8

    # Pipeline continues & records partial status if Gmail OAuth raises RefreshError, and survives 1 bad Groq item
    def failing_gmail_from_env(*args, **kwargs):
        raise RuntimeError("invalid_grant: Token has been expired or revoked.")

    monkeypatch.setattr("job_agent.pipeline.GmailClient.from_env", failing_gmail_from_env)
    now = _utc(2026, 12, 23, 8, 0)
    post1 = JobPosting(
        uid="p_err",
        source="linkedin_post",
        title="AI Engineer 1",
        url="https://linkedin.com/1",
        description="Hiring AI Engineer with RAG and Python in India. Email a@x.in",
        posted_at=now,
        emails_in_text=["a@x.in"],
    )
    post2 = JobPosting(
        uid="p_ok",
        source="linkedin_post",
        title="AI Engineer 2",
        url="https://linkedin.com/2",
        description="Hiring AI Engineer with Agents and Qdrant in India. Email b@x.in",
        posted_at=now,
        emails_in_text=["b@x.in"],
    )
    monkeypatch.setattr("job_agent.pipeline.fetch_linkedin_posts", lambda *a, **kw: [post1, post2])

    class FlakyEvaluator:
        def __init__(self, *args, **kwargs):
            self.calls = 0

        def assess(self, posting, emails):
            self.calls += 1
            if posting.uid == "p_err":
                raise RuntimeError("Groq exhausted")
            return FitAssessment(
                is_ai_engineer_role=True,
                max_years_required=2,
                location_eligible=True,
                fit_score=9,
                target_email="b@x.in",
                reason="Strong RAG fit.",
                draft_subject="App",
                draft_body="Hi",
                career_form_blurb="Built RAG.",
            )

        def close(self):
            pass

    monkeypatch.setattr("job_agent.pipeline.GroqEvaluator", FlakyEvaluator)
    db_file = tmp_path / "partial.db"
    cfg = RunConfig(
        candidate_profile={"name": "Sathwik Kotha"},
        boards_config={"linkedin_post_queries": ["ai engineer"]},
        groq_api_key="fake-groq",
        apify_token="fake-apify",
        enable_linkedin_public_jobs=False,
        enable_free_ats_boards=False,
        dry_run=False,
        db_path=db_file,
        output_dir=tmp_path / "out",
    )
    stats = run_pipeline(cfg, now_utc=now)
    assert stats["drafts"] == 1
    assert stats["eval_errors"] == 1

    check_store = SeenJobStore(db_file)
    try:
        latest = check_store.get_latest_run()
        assert latest is not None
        assert latest["status"] == "partial"
        assert "invalid_grant" in latest["error_text"]
        assert check_store.has_seen("p_ok")
        assert not check_store.has_seen("p_err")
    finally:
        check_store.close()
