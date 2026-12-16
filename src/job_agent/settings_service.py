"""Runtime settings resolution, IST schedule logic, and RunConfig builder."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from job_agent.pipeline import RunConfig
from job_agent.store import SeenJobStore

IST = timezone(timedelta(hours=5, minutes=30), name="IST")
TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")

DEFAULT_BOARDS_PATH = Path("config/ats_boards.json")
DEFAULT_PROFILE_PATH = Path("config/candidate_profile.json")


class UiSettingsPayload(BaseModel):
    schedule_time_ist: str = "12:15"
    schedule_enabled: bool = True
    send_digest_email: bool = True
    today_mode: str = "24h"
    min_fit_score: int = Field(default=7, ge=0, le=10)
    max_required_years: int = Field(default=3, ge=0, le=10)
    max_drafts_per_run: int = Field(default=25, ge=1, le=100)
    apify_max_posts: int = Field(default=10, ge=1, le=50)
    enable_linkedin_public_jobs: bool = False
    enable_free_ats_boards: bool = True
    enable_remote_apis: bool = True
    digest_recipient: str = ""
    boards_config: dict[str, Any] = Field(default_factory=dict)


def _load_json_file(path: Path) -> dict[str, Any]:
    if path.is_file():
        return dict(json.loads(path.read_text(encoding="utf-8")))
    return {}


def parse_hhmm(value: str) -> tuple[int, int]:
    m = TIME_RE.match(value.strip())
    if not m:
        return (12, 15)
    return (int(m.group(1)), int(m.group(2)))


def should_run_scheduled_tick(
    now_utc: datetime,
    schedule_time_ist: str,
    schedule_enabled: bool,
    already_ran_today: bool,
) -> bool:
    """Return True if scheduled daily window has opened today (IST) and has not completed yet."""
    if not schedule_enabled or already_ran_today:
        return False
    target_h, target_m = parse_hhmm(schedule_time_ist)
    now_ist = now_utc.astimezone(IST)
    return (now_ist.hour, now_ist.minute) >= (target_h, target_m)


def load_effective_settings(
    store: SeenJobStore,
    boards_path: Path = DEFAULT_BOARDS_PATH,
) -> dict[str, Any]:
    file_boards = _load_json_file(boards_path)
    default_time = os.environ.get("DEFAULT_SCHEDULE_TIME_IST", "12:15").strip() or "12:15"
    h, m = parse_hhmm(default_time)
    defaults: dict[str, Any] = {
        "schedule_time_ist": f"{h:02d}:{m:02d}",
        "schedule_enabled": True,
        "send_digest_email": True,
        "today_mode": "24h",
        "min_fit_score": int(os.environ.get("MIN_FIT_SCORE", "7")),
        "max_required_years": int(os.environ.get("MAX_REQUIRED_YEARS", "3")),
        "max_drafts_per_run": int(os.environ.get("MAX_DRAFTS_PER_RUN", "25")),
        "apify_max_posts": int(os.environ.get("APIFY_MAX_POSTS_PER_QUERY", "10")),
        "enable_linkedin_public_jobs": os.environ.get("ENABLE_LINKEDIN_PUBLIC_JOBS", "false").lower() == "true",
        "enable_free_ats_boards": os.environ.get("ENABLE_FREE_ATS_BOARDS", "true").lower() == "true",
        "enable_remote_apis": os.environ.get("ENABLE_REMOTE_APIS", "true").lower() == "true",
        "digest_recipient": os.environ.get("DIGEST_RECIPIENT_EMAIL", ""),
        "boards_config": file_boards,
    }
    saved = store.get_all_settings()
    for key in defaults:
        if key in saved and saved[key] is not None:
            defaults[key] = saved[key]
    th, tm = parse_hhmm(str(defaults["schedule_time_ist"]))
    defaults["schedule_time_ist"] = f"{th:02d}:{tm:02d}"
    return defaults


def save_ui_settings(store: SeenJobStore, payload: UiSettingsPayload) -> dict[str, Any]:
    th, tm = parse_hhmm(payload.schedule_time_ist)
    mode = payload.today_mode if payload.today_mode in ("24h", "ist_day") else "24h"
    normalized = payload.model_copy(update={"schedule_time_ist": f"{th:02d}:{tm:02d}", "today_mode": mode})
    data = normalized.model_dump()
    for key, val in data.items():
        store.set_setting(key, val)
    return data


def build_run_config(
    settings: dict[str, Any],
    dry_run: bool = False,
    trigger_kind: str = "manual",
    profile_path: Path = DEFAULT_PROFILE_PATH,
    allow_interactive_oauth: bool = False,
) -> RunConfig:
    profile = _load_json_file(profile_path)
    resume_env = os.environ.get("RESUME_PDF_PATH", "resume/Sathwik_Kotha_Resume.pdf")
    return RunConfig(
        candidate_profile=profile,
        boards_config=dict(settings.get("boards_config") or {}),
        groq_api_key=os.environ.get("GROQ_API_KEY", ""),
        groq_model=os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"),
        apify_token=os.environ.get("APIFY_TOKEN", ""),
        apify_max_posts=int(settings.get("apify_max_posts", 10)),
        enable_linkedin_public_jobs=bool(settings.get("enable_linkedin_public_jobs", False)),
        enable_free_ats_boards=bool(settings.get("enable_free_ats_boards", True)),
        enable_remote_apis=bool(settings.get("enable_remote_apis", True)),
        max_required_years=int(settings.get("max_required_years", 3)),
        min_fit_score=int(settings.get("min_fit_score", 7)),
        max_drafts_per_run=int(settings.get("max_drafts_per_run", 25)),
        today_mode=str(settings.get("today_mode", "24h")),
        dry_run=dry_run,
        send_digest_email=bool(settings.get("send_digest_email", True)),
        trigger_kind=trigger_kind,
        allow_interactive_oauth=allow_interactive_oauth,
        database_url=os.environ.get("DATABASE_URL", ""),
        resume_pdf=Path(resume_env) if resume_env else None,
        credentials_file=Path(os.environ.get("GMAIL_CREDENTIALS_FILE", "credentials.json")),
        token_file=Path(os.environ.get("GMAIL_TOKEN_FILE", "token.json")),
        digest_recipient=str(settings.get("digest_recipient") or os.environ.get("DIGEST_RECIPIENT_EMAIL", "")),
    )
