"""Apify LinkedIn Post Search connector (free-tier capped, fails soft on 402/missing token)."""

import hashlib
import logging
import re
from datetime import datetime, timezone

import httpx

from job_agent.models import JobPosting

logger = logging.getLogger(__name__)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
URL_RE = re.compile(r"https?://[^\s<>)\"']+", re.IGNORECASE)
PREFERRED_APPLY_DOMAINS = (
    "forms.gle",
    "docs.google.com/forms",
    "typeform.com",
    "airtable.com",
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "workday",
    "wellfound.com",
)
ACTOR_ID = "buIWk2uOUzTmcLsuB"  # harvestapi/linkedin-post-search (no cookies)


def _pick_apply_url(content: str, fallback_url: str) -> str:
    ext_urls = [u.rstrip(".,;:!?") for u in URL_RE.findall(content) if "linkedin.com" not in u.lower()]
    for u in ext_urls:
        low = u.lower()
        if any(dom in low for dom in PREFERRED_APPLY_DOMAINS):
            return u
    return ext_urls[0] if ext_urls else fallback_url


def _parse_iso(value: object) -> datetime | None:
    if isinstance(value, dict):
        if isinstance(value.get("date"), str):
            value = value["date"]
        elif isinstance(value.get("timestamp"), (int, float)):
            ts = float(value["timestamp"]) / 1000.0
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        else:
            return None
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def fetch_linkedin_posts(
    apify_token: str,
    queries: list[str],
    max_posts_per_query: int = 10,
    client: httpx.Client | None = None,
) -> list[JobPosting]:
    if not apify_token.strip() or not queries:
        return []

    own_client = client is None
    http = client or httpx.Client(timeout=120.0)
    postings: list[JobPosting] = []
    try:
        resp = http.post(
            f"https://api.apify.com/v2/acts/{ACTOR_ID}/run-sync-get-dataset-items",
            headers={"Authorization": f"Bearer {apify_token.strip()}"},
            json={
                "contentType": "all",
                "maxPosts": max_posts_per_query,
                "maxReactions": 0,
                "postNestedComments": False,
                "postNestedReactions": False,
                "postedLimit": "24h",
                "scrapeComments": False,
                "scrapeReactions": False,
                "searchQueries": queries,
            },
        )
        if resp.status_code == 402:
            logger.warning("Apify free credit exhausted (HTTP 402); skipping LinkedIn feed posts.")
            return []
        resp.raise_for_status()
        items = resp.json()
        seen_uids: set[str] = set()
        for item in items if isinstance(items, list) else []:
            content = str(item.get("content") or item.get("text") or "").strip()
            if not content:
                continue
            url = str(item.get("linkedinUrl") or item.get("url") or "")
            uid = "lip_" + hashlib.sha256((url or content[:200]).encode("utf-8")).hexdigest()[:16]
            if uid in seen_uids:
                continue
            seen_uids.add(uid)
            raw_posted = item.get("postedAt") or item.get("postedDate")
            posted_at = _parse_iso(raw_posted)
            author = item.get("author") if isinstance(item.get("author"), dict) else {}
            emails = sorted(set(EMAIL_RE.findall(content)))
            first_line = content.splitlines()[0].strip()[:90]
            posted_label = (
                str(raw_posted.get("postedAgoText") or raw_posted.get("date") or "")
                if isinstance(raw_posted, dict)
                else str(raw_posted or "")
            )
            post_url = url or f"https://www.linkedin.com/feed/update/{uid}"
            postings.append(
                JobPosting(
                    uid=uid,
                    source="linkedin_post",
                    title=first_line,
                    company=str(author.get("name") or ""),
                    location="",
                    url=post_url,
                    apply_url=_pick_apply_url(content, post_url),
                    description=content,
                    posted_at=posted_at,
                    posted_text=posted_label,
                    emails_in_text=emails,
                )
            )
    except Exception as exc:
        logger.warning("Apify LinkedIn post fetch skipped due to error: %s", exc)
    finally:
        if own_client:
            http.close()
    return postings
