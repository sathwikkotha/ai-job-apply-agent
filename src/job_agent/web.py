"""Password-protected FastAPI web dashboard and cron heartbeat endpoint for Render hosting."""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from job_agent.dashboard_ui import DASHBOARD_HTML, render_login_html
from job_agent.gmail_client import GmailClient
from job_agent.pipeline import run_pipeline
from job_agent.settings_service import (
    IST,
    UiSettingsPayload,
    build_run_config,
    load_effective_settings,
    save_ui_settings,
    should_run_scheduled_tick,
)
from job_agent.store import SeenJobStore

load_dotenv()
logger = logging.getLogger(__name__)
_RUN_LOCK = threading.Lock()
_LAST_RUN_ERROR = ""
COOKIE_NAME = "job_agent_session"

app = FastAPI(title="AI Engineer Job Agent")


class RunNowPayload(BaseModel):
    today_mode: str = "24h"
    dry_run: bool = False


class ResendPayload(BaseModel):
    run_id: str | None = None


class ResumeUploadPayload(BaseModel):
    filename: str = "Sathwik_Kotha_Resume.pdf"
    content_b64: str


def _open_store() -> SeenJobStore:
    return SeenJobStore(
        db_path=Path(os.environ.get("SQLITE_DB_PATH", "data/seen_jobs.db")),
        database_url=os.environ.get("DATABASE_URL", ""),
    )


def _session_token() -> str:
    pwd = os.environ.get("DASHBOARD_PASSWORD", "").strip()
    secret = os.environ.get("SESSION_SECRET", "").strip() or pwd or "local-dev-secret"
    return hmac.new(secret.encode("utf-8"), b"ai-job-agent-session", hashlib.sha256).hexdigest()


def _is_authenticated(request: Request) -> bool:
    pwd = os.environ.get("DASHBOARD_PASSWORD", "").strip()
    if not pwd:
        return True
    cookie = request.cookies.get(COOKIE_NAME, "")
    return bool(cookie) and hmac.compare_digest(cookie, _session_token())


def _require_auth(request: Request) -> None:
    if not _is_authenticated(request):
        raise HTTPException(status_code=401, detail="Authentication required")


def _integration_flags(store: SeenJobStore) -> dict[str, bool]:
    resume_path = Path(os.environ.get("RESUME_PDF_PATH", "resume/Sathwik_Kotha_Resume.pdf"))
    oauth_envs = ("GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET", "GMAIL_REFRESH_TOKEN")
    has_gmail = any(
        [
            bool(os.environ.get("GMAIL_TOKEN_JSON", "").strip()),
            bool(store.get_setting("gmail_token_json", "")),
            all(os.environ.get(k, "").strip() for k in oauth_envs),
            Path(os.environ.get("GMAIL_TOKEN_FILE", "token.json")).is_file(),
        ]
    )
    has_resume = (
        resume_path.is_file()
        or bool(store.get_setting("resume_pdf_base64", ""))
        or bool(os.environ.get("RESUME_PDF_BASE64", "").strip())
    )
    return {
        "postgres": store.is_postgres,
        "gmail": has_gmail,
        "groq": bool(os.environ.get("GROQ_API_KEY", "").strip()),
        "apify": bool(os.environ.get("APIFY_TOKEN", "").strip()),
        "resume": has_resume,
    }


@app.get("/healthz")
def healthz() -> dict[str, bool]:
    return {"ok": True}


@app.get("/login", response_class=HTMLResponse)
def login_page() -> str:
    return render_login_html()


@app.post("/login")
async def login_submit(request: Request):
    raw_body = (await request.body()).decode("utf-8", errors="ignore")
    password = (parse_qs(raw_body).get("password") or [""])[0]
    expected = os.environ.get("DASHBOARD_PASSWORD", "").strip()
    if expected and not hmac.compare_digest(password.strip(), expected):
        return HTMLResponse(render_login_html("Invalid password."), status_code=401)
    resp = RedirectResponse(url="/", status_code=303)
    resp.set_cookie(COOKIE_NAME, _session_token(), httponly=True, samesite="lax", max_age=60 * 60 * 24 * 14)
    return resp


@app.post("/logout")
def logout() -> RedirectResponse:
    resp = RedirectResponse(url="/login", status_code=303)
    resp.delete_cookie(COOKIE_NAME)
    return resp


@app.get("/", response_class=HTMLResponse)
def dashboard_page(request: Request):
    if not _is_authenticated(request):
        return RedirectResponse(url="/login", status_code=303)
    return HTMLResponse(DASHBOARD_HTML)


@app.get("/api/dashboard")
def get_dashboard(request: Request, run_id: str | None = None) -> dict[str, Any]:
    _require_auth(request)
    store = _open_store()
    try:
        settings = load_effective_settings(store)
        runs = store.list_runs(limit=20)
        current_run = store.get_run(run_id) if run_id else store.get_latest_run()
        items = store.list_run_items(current_run["run_id"]) if current_run else []
        now_ist = datetime.now(timezone.utc).astimezone(IST).strftime("%Y-%m-%d %H:%M IST")
        return {
            "now_ist": now_ist,
            "settings": settings,
            "runs": runs,
            "current_run": current_run,
            "items": items,
            "integrations": _integration_flags(store),
        }
    finally:
        store.close()


@app.post("/api/settings")
def update_settings(request: Request, payload: UiSettingsPayload) -> dict[str, Any]:
    _require_auth(request)
    store = _open_store()
    try:
        saved = save_ui_settings(store, payload)
        return {"ok": True, "settings": saved}
    finally:
        store.close()


@app.post("/api/upload-resume")
def upload_resume(request: Request, payload: ResumeUploadPayload) -> dict[str, Any]:
    _require_auth(request)
    import base64
    import binascii

    try:
        raw = base64.b64decode(payload.content_b64.strip(), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Invalid base64 PDF payload.") from exc
    if not raw.startswith(b"%PDF-") or len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File must be a valid PDF under 5 MB.")
    fname = Path(payload.filename).name or "Sathwik_Kotha_Resume.pdf"
    store = _open_store()
    try:
        store.set_setting("resume_pdf_base64", payload.content_b64.strip())
        store.set_setting("resume_pdf_name", fname)
        return {"ok": True, "filename": fname, "size_bytes": len(raw)}
    finally:
        store.close()


@app.get("/api/run-status")
def api_run_status(request: Request) -> dict[str, Any]:
    _require_auth(request)
    store = _open_store()
    try:
        latest = store.get_latest_run()
        return {
            "running": _RUN_LOCK.locked(),
            "last_error": _LAST_RUN_ERROR,
            "latest_run": latest,
        }
    finally:
        store.close()


@app.post("/api/run-now")
def api_run_now(request: Request, payload: RunNowPayload) -> JSONResponse:
    global _LAST_RUN_ERROR
    _require_auth(request)
    if not _RUN_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A pipeline run is already in progress.")
    handed_to_thread = False
    try:
        store = _open_store()
        try:
            settings = load_effective_settings(store)
        finally:
            store.close()
        settings["today_mode"] = payload.today_mode if payload.today_mode in ("24h", "ist_day") else "24h"
        cfg = build_run_config(settings, dry_run=payload.dry_run, trigger_kind="manual", allow_interactive_oauth=False)
        _LAST_RUN_ERROR = ""

        def _manual_worker() -> None:
            global _LAST_RUN_ERROR
            try:
                run_pipeline(cfg)
            except Exception as exc:
                _LAST_RUN_ERROR = str(exc)
                logger.exception("Manual pipeline run failed")
            finally:
                _RUN_LOCK.release()

        threading.Thread(target=_manual_worker, daemon=True).start()
        handed_to_thread = True
        return JSONResponse({"started": True})
    except Exception as exc:
        logger.exception("Manual pipeline launch failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        if not handed_to_thread:
            _RUN_LOCK.release()


@app.post("/api/resend-digest")
def api_resend_digest(request: Request, payload: ResendPayload) -> dict[str, Any]:
    _require_auth(request)
    store = _open_store()
    try:
        run = store.get_run(payload.run_id) if payload.run_id else store.get_latest_run()
        if not run or not run.get("digest_md"):
            raise HTTPException(status_code=404, detail="No digest found for this run.")
        settings = load_effective_settings(store)
        recipient = str(settings.get("digest_recipient") or "").strip()
        if not recipient:
            raise HTTPException(status_code=400, detail="Digest recipient email is empty.")
        stored_tok = str(store.get_setting("gmail_token_json", "") or "")
        gmail = GmailClient.from_env(
            stored_token_json=stored_tok,
            allow_interactive=False,
            on_token_refresh=lambda tok: store.set_setting("gmail_token_json", tok),
        )
        if gmail is None:
            raise HTTPException(status_code=400, detail="Gmail OAuth credentials are not configured.")
        st = run.get("stats") or {}
        subj = (
            f"AI Engineer Digest ({run['date_ist']}): {st.get('drafts', 0)} drafts, "
            f"{st.get('post_links', 0)} forms, {st.get('ats_links', 0)} ATS"
        )
        gmail.send_digest(recipient, subj, run["digest_md"], html_body=run.get("digest_html") or None)
        return {"ok": True, "recipient": recipient, "run_id": run["run_id"]}
    finally:
        store.close()


def _handle_tick(secret_param: str, header_secret: str | None) -> dict[str, Any]:
    expected = os.environ.get("CRON_SECRET", "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="CRON_SECRET is not configured on server.")
    provided = (header_secret or secret_param).strip()
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Invalid cron secret.")

    if not _RUN_LOCK.acquire(blocking=False):
        return {"ran": False, "reason": "run_in_progress"}

    handed_to_thread = False
    try:
        now = datetime.now(timezone.utc)
        today_ist = now.astimezone(IST).strftime("%Y-%m-%d")
        store = _open_store()
        try:
            settings = load_effective_settings(store)
            already = store.has_scheduled_run_for_date(today_ist)
            due = should_run_scheduled_tick(
                now_utc=now,
                schedule_time_ist=str(settings["schedule_time_ist"]),
                schedule_enabled=bool(settings["schedule_enabled"]),
                already_ran_today=already,
            )
            if not due:
                return {
                    "ran": False,
                    "date_ist": today_ist,
                    "schedule_time_ist": settings["schedule_time_ist"],
                    "already_ran_today": already,
                    "schedule_enabled": settings["schedule_enabled"],
                }
        finally:
            store.close()

        cfg = build_run_config(settings, dry_run=False, trigger_kind="scheduled", allow_interactive_oauth=False)

        def _bg_worker() -> None:
            try:
                run_pipeline(cfg, now_utc=now)
            except Exception:
                logger.exception("Scheduled background pipeline run failed")
            finally:
                _RUN_LOCK.release()

        threading.Thread(target=_bg_worker, daemon=True).start()
        handed_to_thread = True
        return {"ran": True, "started": True, "date_ist": today_ist}
    finally:
        if not handed_to_thread:
            _RUN_LOCK.release()


@app.post("/api/tick")
def post_tick(secret: str = Query(default=""), x_cron_secret: str | None = Header(default=None)) -> dict[str, Any]:
    return _handle_tick(secret, x_cron_secret)


@app.get("/api/tick")
def get_tick(secret: str = Query(default=""), x_cron_secret: str | None = Header(default=None)) -> dict[str, Any]:
    return _handle_tick(secret, x_cron_secret)


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("job_agent.web:app", host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
