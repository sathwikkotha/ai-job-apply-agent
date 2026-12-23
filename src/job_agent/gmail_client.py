"""Gmail OAuth2 client supporting both local desktop files and headless cloud env vars."""

from __future__ import annotations

import base64
import json
import os
from collections.abc import Callable
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]


def _build_mime_message(
    to_email: str,
    subject: str,
    body_text: str,
    attachment_path: Path | None = None,
    html_body: str | None = None,
    attachment_bytes: tuple[str, bytes] | None = None,
) -> dict[str, str]:
    if html_body:
        msg: MIMEMultipart = MIMEMultipart("mixed")
        msg["To"] = to_email
        msg["Subject"] = subject
        alt = MIMEMultipart("alternative")
        alt.attach(MIMEText(body_text, "plain", "utf-8"))
        alt.attach(MIMEText(html_body, "html", "utf-8"))
        msg.attach(alt)
    else:
        msg = MIMEMultipart()
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.attach(MIMEText(body_text, "plain", "utf-8"))

    if attachment_bytes is not None:
        fname, raw_bytes = attachment_bytes
        part = MIMEApplication(raw_bytes, _subtype="pdf")
        part.add_header("Content-Disposition", "attachment", filename=fname)
        msg.attach(part)
    elif attachment_path is not None and attachment_path.is_file():
        part = MIMEApplication(attachment_path.read_bytes(), _subtype="pdf")
        part.add_header("Content-Disposition", "attachment", filename=attachment_path.name)
        msg.attach(part)

    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    return {"raw": raw}


def resolve_resume_attachment(
    resume_pdf: Path | None,
    stored_b64: str = "",
    stored_name: str = "",
) -> tuple[str, bytes] | None:
    """Load resume PDF bytes from local path, Postgres DB setting, or RESUME_PDF_BASE64 env var."""
    if resume_pdf is not None and resume_pdf.is_file():
        return (resume_pdf.name, resume_pdf.read_bytes())
    b64 = stored_b64.strip() or os.environ.get("RESUME_PDF_BASE64", "").strip()
    if b64:
        fname = (
            stored_name.strip()
            or os.environ.get("RESUME_PDF_NAME", "Sathwik_Kotha_Resume.pdf").strip()
            or "Sathwik_Kotha_Resume.pdf"
        )
        return (fname, base64.b64decode(b64))
    return None


class GmailClient:
    def __init__(
        self,
        credentials_file: Path = Path("credentials.json"),
        token_file: Path = Path("token.json"),
        token_json: str = "",
        allow_interactive: bool = True,
        on_token_refresh: Callable[[str], None] | None = None,
    ):
        creds: Credentials | None = None
        if token_json.strip():
            creds = Credentials.from_authorized_user_info(json.loads(token_json), SCOPES)
        elif token_file.is_file():
            creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                cid = os.environ.get("GMAIL_CLIENT_ID", "").strip()
                csec = os.environ.get("GMAIL_CLIENT_SECRET", "").strip()
                rtok = os.environ.get("GMAIL_REFRESH_TOKEN", "").strip()
                if cid and csec and rtok:
                    creds = Credentials(
                        token=None,
                        refresh_token=rtok,
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=cid,
                        client_secret=csec,
                        scopes=SCOPES,
                    )
                    creds.refresh(Request())
                elif allow_interactive and credentials_file.is_file():
                    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_file), SCOPES)
                    creds = flow.run_local_server(port=0)
                else:
                    raise RuntimeError(
                        "Gmail OAuth credentials unavailable for headless run. "
                        "Set GMAIL_TOKEN_JSON or GMAIL_CLIENT_ID/GMAIL_CLIENT_SECRET/GMAIL_REFRESH_TOKEN."
                    )
            refreshed = creds.to_json()
            if token_file.parent.exists() and (token_file.is_file() or not token_json.strip()):
                try:
                    token_file.write_text(refreshed, encoding="utf-8")
                except OSError:
                    pass
            if on_token_refresh is not None:
                on_token_refresh(refreshed)

        self._service = build("gmail", "v1", credentials=creds)

    @classmethod
    def from_env(
        cls,
        credentials_file: Path = Path("credentials.json"),
        token_file: Path = Path("token.json"),
        stored_token_json: str = "",
        allow_interactive: bool = True,
        on_token_refresh: Callable[[str], None] | None = None,
    ) -> GmailClient | None:
        env_token = os.environ.get("GMAIL_TOKEN_JSON", "").strip()
        has_env_oauth = all(
            os.environ.get(k, "").strip() for k in ("GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET", "GMAIL_REFRESH_TOKEN")
        )
        token_payload = stored_token_json.strip() or env_token
        has_local = token_file.is_file() or (allow_interactive and credentials_file.is_file())
        if not (token_payload or has_env_oauth or has_local):
            return None
        return cls(
            credentials_file=credentials_file,
            token_file=token_file,
            token_json=token_payload,
            allow_interactive=allow_interactive,
            on_token_refresh=on_token_refresh,
        )

    def create_draft(
        self,
        to_email: str,
        subject: str,
        body_text: str,
        resume_pdf: Path | None,
        resume_bytes: tuple[str, bytes] | None = None,
    ) -> str:
        raw_msg = _build_mime_message(
            to_email,
            subject,
            body_text,
            attachment_path=resume_pdf,
            attachment_bytes=resume_bytes,
        )
        res = self._service.users().drafts().create(userId="me", body={"message": raw_msg}).execute()
        return str(res.get("id", ""))

    def send_digest(self, to_email: str, subject: str, body_text: str, html_body: str | None = None) -> str:
        raw_msg = _build_mime_message(to_email, subject, body_text, html_body=html_body)
        res = self._service.users().messages().send(userId="me", body=raw_msg).execute()
        return str(res.get("id", ""))
