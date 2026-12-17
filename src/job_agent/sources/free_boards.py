"""Zero-cost public ATS (Greenhouse, Lever, Ashby) and Remote API connectors."""

import html
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

import httpx
from bs4 import BeautifulSoup

from job_agent.models import JobPosting

logger = logging.getLogger(__name__)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    return BeautifulSoup(html.unescape(raw), "html.parser").get_text("\n", strip=True)


def _parse_dt(val: object) -> datetime | None:
    if isinstance(val, (int, float)):
        ts = val / 1000.0 if val > 10_000_000_000 else float(val)
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    if isinstance(val, str) and val.strip():
        try:
            dt = datetime.fromisoformat(val.strip().replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def fetch_greenhouse(board: str, http: httpx.Client) -> list[JobPosting]:
    resp = http.get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", params={"content": "true"})
    if resp.status_code != 200:
        return []
    out: list[JobPosting] = []
    for job in resp.json().get("jobs", []):
        desc = _strip_html(str(job.get("content") or ""))
        loc = job.get("location", {}).get("name", "") if isinstance(job.get("location"), dict) else ""
        url = str(job.get("absolute_url") or "")
        out.append(
            JobPosting(
                uid=f"gh_{board}_{job.get('id')}",
                source="ats_greenhouse",
                title=str(job.get("title") or ""),
                company=board,
                location=str(loc),
                url=url,
                apply_url=url,
                description=desc,
                posted_at=_parse_dt(job.get("updated_at") or job.get("first_published")),
                posted_text=str(job.get("updated_at") or ""),
                emails_in_text=sorted(set(EMAIL_RE.findall(desc))),
            )
        )
    return out


def fetch_lever(board: str, http: httpx.Client) -> list[JobPosting]:
    resp = http.get(f"https://api.lever.co/v0/postings/{board}", params={"mode": "json"})
    if resp.status_code != 200:
        return []
    out: list[JobPosting] = []
    for job in resp.json() if isinstance(resp.json(), list) else []:
        desc = _strip_html(str(job.get("description") or "")) + "\n" + str(job.get("descriptionPlain") or "")
        cats = job.get("categories") if isinstance(job.get("categories"), dict) else {}
        url = str(job.get("hostedUrl") or "")
        out.append(
            JobPosting(
                uid=f"lv_{board}_{job.get('id')}",
                source="ats_lever",
                title=str(job.get("text") or ""),
                company=board,
                location=str(cats.get("location") or ""),
                url=url,
                apply_url=str(job.get("applyUrl") or url),
                description=desc.strip(),
                posted_at=_parse_dt(job.get("createdAt")),
                posted_text=str(job.get("createdAt") or ""),
                emails_in_text=sorted(set(EMAIL_RE.findall(desc))),
            )
        )
    return out


def fetch_ashby(board: str, http: httpx.Client) -> list[JobPosting]:
    resp = http.get(f"https://api.ashbyhq.com/posting-api/job-board/{board}")
    if resp.status_code != 200:
        return []
    out: list[JobPosting] = []
    for job in resp.json().get("jobs", []):
        desc = _strip_html(str(job.get("descriptionHtml") or "")) or str(job.get("descriptionPlain") or "")
        url = str(job.get("jobUrl") or "")
        out.append(
            JobPosting(
                uid=f"ash_{board}_{job.get('id')}",
                source="ats_ashby",
                title=str(job.get("title") or ""),
                company=board,
                location=str(job.get("location") or ""),
                url=url,
                apply_url=str(job.get("applyUrl") or url),
                description=desc,
                posted_at=_parse_dt(job.get("publishedAt")),
                posted_text=str(job.get("publishedAt") or ""),
                emails_in_text=sorted(set(EMAIL_RE.findall(desc))),
            )
        )
    return out


def fetch_remotive(http: httpx.Client) -> list[JobPosting]:
    resp = http.get("https://remotive.com/api/remote-jobs", params={"category": "software-dev", "limit": 100})
    if resp.status_code != 200:
        return []
    out: list[JobPosting] = []
    for job in resp.json().get("jobs", []):
        desc = _strip_html(str(job.get("description") or ""))
        url = str(job.get("url") or "")
        out.append(
            JobPosting(
                uid=f"rem_{job.get('id')}",
                source="remotive",
                title=str(job.get("title") or ""),
                company=str(job.get("company_name") or ""),
                location=str(job.get("candidate_required_location") or "Remote"),
                url=url,
                apply_url=url,
                description=desc,
                posted_at=_parse_dt(job.get("publication_date")),
                posted_text=str(job.get("publication_date") or ""),
                emails_in_text=sorted(set(EMAIL_RE.findall(desc))),
            )
        )
    return out


def fetch_remoteok(http: httpx.Client) -> list[JobPosting]:
    resp = http.get("https://remoteok.com/api", headers={"User-Agent": "ai-job-apply-agent/0.1"})
    if resp.status_code != 200:
        return []
    out: list[JobPosting] = []
    for job in resp.json() if isinstance(resp.json(), list) else []:
        if not isinstance(job, dict) or not job.get("position"):
            continue
        desc = _strip_html(str(job.get("description") or ""))
        url = str(job.get("url") or "")
        out.append(
            JobPosting(
                uid=f"rok_{job.get('id')}",
                source="remoteok",
                title=str(job.get("position") or ""),
                company=str(job.get("company") or ""),
                location=str(job.get("location") or "Remote"),
                url=url,
                apply_url=str(job.get("apply_url") or url),
                description=desc,
                posted_at=_parse_dt(job.get("date") or job.get("epoch")),
                posted_text=str(job.get("date") or ""),
                emails_in_text=sorted(set(EMAIL_RE.findall(desc))),
            )
        )
    return out


def fetch_all_free_boards(
    greenhouse_boards: list[str],
    lever_boards: list[str],
    ashby_boards: list[str],
    include_remote_apis: bool = True,
    client: httpx.Client | None = None,
) -> list[JobPosting]:
    tasks: list[tuple[str, Any]] = []
    for b in greenhouse_boards:
        tasks.append((f"Greenhouse:{b}", lambda slug=b: _fetch_with_client(fetch_greenhouse, slug, client)))
    for b in lever_boards:
        tasks.append((f"Lever:{b}", lambda slug=b: _fetch_with_client(fetch_lever, slug, client)))
    for b in ashby_boards:
        tasks.append((f"Ashby:{b}", lambda slug=b: _fetch_with_client(fetch_ashby, slug, client)))
    if include_remote_apis:
        for fn in (fetch_remotive, fetch_remoteok):
            tasks.append((fn.__name__, lambda f=fn: _fetch_with_client(f, None, client)))

    if not tasks:
        return []

    def _run_task(item: tuple[str, Any]) -> list[JobPosting]:
        label, fn = item
        try:
            return list(fn())
        except Exception as exc:
            logger.warning("Free board %s skipped: %s", label, exc)
            return []

    results: list[JobPosting] = []
    if client is not None:
        for item in tasks:
            results.extend(_run_task(item))
        return results

    with ThreadPoolExecutor(max_workers=min(6, len(tasks))) as pool:
        for batch in pool.map(_run_task, tasks):
            results.extend(batch)
    return results


def _fetch_with_client(fn: Any, arg: str | None, shared_client: httpx.Client | None) -> list[JobPosting]:
    if shared_client is not None:
        return list(fn(arg, shared_client) if arg is not None else fn(shared_client))
    with httpx.Client(timeout=20.0) as http:
        return list(fn(arg, http) if arg is not None else fn(http))
