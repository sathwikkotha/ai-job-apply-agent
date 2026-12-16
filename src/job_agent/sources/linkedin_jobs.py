"""Free LinkedIn public guest jobs connector (last 24h filter, no login cookies).

Fails gracefully if LinkedIn rate-limits or serves an anti-bot challenge — never attempts
to bypass CAPTCHAs or login walls.
"""

import hashlib
import logging
import re
import time
from datetime import datetime, timezone

import httpx
from bs4 import BeautifulSoup

from job_agent.models import JobPosting

logger = logging.getLogger(__name__)
SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
DETAIL_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
JOB_ID_RE = re.compile(r"(\d{7,12})")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def parse_linkedin_search_cards(html: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    cards: list[dict[str, str]] = []
    for li in soup.select("li"):
        title_el = li.select_one(".base-search-card__title")
        company_el = li.select_one(".base-search-card__subtitle")
        loc_el = li.select_one(".job-search-card__location")
        link_el = li.select_one("a.base-card__full-link")
        time_el = li.select_one("time")
        if not title_el or not link_el:
            continue
        href = str(link_el.get("href") or "").split("?")[0]
        match = JOB_ID_RE.search(href)
        if not match:
            continue
        cards.append(
            {
                "job_id": match.group(1),
                "title": title_el.get_text(" ", strip=True),
                "company": company_el.get_text(" ", strip=True) if company_el else "",
                "location": loc_el.get_text(" ", strip=True) if loc_el else "",
                "url": href,
                "datetime": str(time_el.get("datetime") or "") if time_el else "",
                "posted_text": time_el.get_text(" ", strip=True) if time_el else "",
            }
        )
    return cards


def parse_linkedin_detail(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    desc_el = soup.select_one(".show-more-less-html__markup") or soup.select_one(".description__text")
    desc = desc_el.get_text("\n", strip=True) if desc_el else ""
    apply_el = soup.select_one("a.apply-button") or soup.select_one("code#applyUrl")
    apply_url = ""
    if apply_el:
        raw = str(apply_el.get("href") or apply_el.get_text(strip=True) or "").strip('"')
        if raw.startswith("http"):
            apply_url = raw
    return desc, apply_url


def _parse_dt(raw: str) -> datetime | None:
    if not raw.strip():
        return None
    try:
        if len(raw.strip()) == 10:
            return datetime.fromisoformat(raw.strip()).replace(tzinfo=timezone.utc)
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def fetch_linkedin_public_jobs(
    queries: list[dict[str, str]],
    max_per_query: int = 10,
    fetch_details: bool = True,
    max_detail_fetches: int = 8,
    delay_s: float = 2.0,
    client: httpx.Client | None = None,
) -> list[JobPosting]:
    if not queries:
        return []
    own_client = client is None
    http = client or httpx.Client(timeout=20.0, headers=HEADERS, follow_redirects=True)
    seen_ids: set[str] = set()
    postings: list[JobPosting] = []
    detail_calls = 0
    try:
        for idx, q in enumerate(queries):
            if idx > 0 and delay_s > 0:
                time.sleep(delay_s)
            try:
                resp = http.get(
                    SEARCH_URL,
                    params={
                        "keywords": q["keywords"],
                        "location": q.get("location", "India"),
                        "f_TPR": "r86400",
                        "start": 0,
                    },
                )
                if resp.status_code in (429, 999, 403):
                    logger.warning("LinkedIn public jobs returned %s; stopping LinkedIn job fetch.", resp.status_code)
                    break
                resp.raise_for_status()
                cards = parse_linkedin_search_cards(resp.text)[:max_per_query]
                for card in cards:
                    jid = card["job_id"]
                    if jid in seen_ids:
                        continue
                    seen_ids.add(jid)
                    desc = f"{card['title']} at {card['company']} ({card['location']})"
                    apply_url = card["url"]
                    if fetch_details and detail_calls < max_detail_fetches:
                        if delay_s > 0:
                            time.sleep(delay_s)
                        detail_calls += 1
                        d_resp = http.get(DETAIL_URL.format(job_id=jid))
                        if d_resp.status_code == 200:
                            parsed_desc, ext_url = parse_linkedin_detail(d_resp.text)
                            if parsed_desc:
                                desc = parsed_desc
                            if ext_url:
                                apply_url = ext_url
                        elif d_resp.status_code in (429, 999):
                            fetch_details = False
                    postings.append(
                        JobPosting(
                            uid="lij_" + hashlib.sha256(jid.encode("utf-8")).hexdigest()[:16],
                            source="linkedin_job",
                            title=card["title"],
                            company=card["company"],
                            location=card["location"],
                            url=card["url"],
                            apply_url=apply_url,
                            description=desc,
                            posted_at=_parse_dt(card["datetime"]),
                            posted_text=card["posted_text"] or card["datetime"],
                            emails_in_text=sorted(set(EMAIL_RE.findall(desc))),
                        )
                    )
            except Exception as exc:
                logger.warning("LinkedIn public jobs query %s skipped: %s", q, exc)
    finally:
        if own_client:
            http.close()
    return postings
