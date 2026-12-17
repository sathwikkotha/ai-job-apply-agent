"""Stage 1 deterministic pre-filter: strict IST today, AI Engineer role, <=3 YOE, India/Remote."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from job_agent.models import JobPosting

IST = timezone(timedelta(hours=5, minutes=30), name="IST")

RE_AI_ROLE = re.compile(
    r"\b("
    r"ai\s+engineer|ai\/ml\s+engineer|ml\/ai\s+engineer|genai\s+engineer|generative\s+ai|"
    r"llm\s+engineer|rag\s+engineer|applied\s+ai|ai\s+systems\s+engineer|agentic\s+ai|"
    r"ai\s+developer|machine\s+learning\s+engineer|ml\s+engineer|nlp\s+engineer|ai\s+architect"
    r")\b",
    re.IGNORECASE,
)
RE_INTERN_ROLE = re.compile(
    r"\b(ai|ml|genai|llm|software|data)?\s*(intern|internship|internships|apprentice)\b",
    re.IGNORECASE,
)
RE_SEEKER = re.compile(
    r"(open\s*to\s*work|#opentowork|please\s+refer\s+me|looking\s+for\s+(a\s+)?(job|role|opportunity)|"
    r"actively\s+seeking|my\s+resume\s+is\s+attached)",
    re.IGNORECASE,
)
RE_CSUITE = re.compile(
    r"\b(cto|ceo|cfo|coo|vice\s+president|vp\s+of\s+\w+|head\s+of\s+(ai|engineering|technology)|"
    r"director\s+of\s+(ai|engineering|technology)|principal|(?<!technical\s)staff|senior|sr\.?|lead|manager)\b",
    re.IGNORECASE,
)
RE_ENG_TITLE = re.compile(
    r"\b(member\s+of\s+technical\s+staff|mts|software\s+engineer|backend\s+engineer|platform\s+engineer|"
    r"systems\s+engineer|full[\s-]*stack\s+engineer|forward\s+deployed\s+engineer|solutions\s+engineer)\b",
    re.IGNORECASE,
)
RE_CORE_AI_TECH = re.compile(
    r"\b(rag|retrieval[\s-]+augmented|llms?|ai\s+agents?|agentic|tool[\s-]+calling|vector\s+(?:db|database|search)|"
    r"qdrant|langgraph|langchain|fine[\s-]*tun(?:e|ing)|embeddings?|generative\s+ai|genai)\b",
    re.IGNORECASE,
)
RE_INDIA_OR_REMOTE = re.compile(
    r"\b(india|bengaluru|bangalore|hyderabad|pune|mumbai|delhi|ncr|gurgaon|gurugram|noida|chennai|remote|anywhere|global)\b",
    re.IGNORECASE,
)
RE_UNPAID = re.compile(
    r"\b(unpaid|no\s+salary|commission[\s-]*(only|based)|equity[\s-]*only|"
    r"(?:unpaid\s+)?volunteer\s+(?:role|position|opportunity|only))\b",
    re.IGNORECASE,
)
RE_FOREIGN_LOCK = re.compile(
    r"\b(us\s+citizen(s)?\s+only|usa[\s-]+based|us[\s-]+only|security\s+clearance|ts/sci|green\s+card\s+only|"
    r"f1[\s/,-]*(opt|cpt)|opt[\s/,-]*cpt|w2\s+only|c2c|corp[\s-]to[\s-]corp|"
    r"must\s+be\s+authorized\s+to\s+work\s+in\s+the\s+(us|united\s+states|uk|eu)\s+without\s+sponsorship|"
    r"onsite\s+in\s+(san\s+francisco|new\s+york|nyc|seattle|austin|boston|london|berlin))\b",
    re.IGNORECASE,
)
RE_URL = re.compile(r"https?://[^\s<>)\"']+", re.IGNORECASE)
RE_JOB_LINK_HINT = re.compile(
    r"\b(apply|careers?|jobs\.|greenhouse\.io|lever\.co|ashbyhq\.com|workday|wellfound|naukri|instahyre|forms\.gle|lnkd\.in)\b",
    re.IGNORECASE,
)
RE_ELITE_COLLEGE_ONLY = re.compile(
    r"\b(iit\s+(?:only|background\s+only|graduates?\s+only)|only\s+for\s+iit)\b",
    re.IGNORECASE,
)
RE_YEARS = re.compile(
    r"(\d{1,2})\s*(\+)?\s*(?:-|–|—|to)?\s*(\d{1,2})?\s*(\+)?\s*(?:year|yr)s?\s*(?:of\s+)?(?:exp|experience)?",
    re.IGNORECASE,
)
WORD_NUMBERS = {"four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
RE_WORD_YEARS = re.compile(
    r"\b(four|five|six|seven|eight|nine|ten)\s*(?:\+|plus)?\s*(?:year|yr)s?\s*(?:of\s+)?(?:exp|experience)\b",
    re.IGNORECASE,
)
RE_MULTI_ROLE = re.compile(
    r"\b(?:two|three|multiple|several)\s+(?:open\s+)?(?:roles|positions|openings)\b|"
    r"(?:^|\n)\s*(?:\[2\]|2[\.\)]|2\ufe0f?\u20e3)\s+\S",
    re.IGNORECASE | re.MULTILINE,
)
RE_ROLE2_SPLIT = re.compile(r"\n\s*(?:\[2\]|2[\.\)]|2\ufe0f?\u20e3)\s+")
RE_COMPANY_AGE = re.compile(r"\b\d{1,2}[\s-]*(?:year|yr)s?\s*(?:old|ago|in\s+business)\b", re.IGNORECASE)
JUNK_EMAIL_PREFIXES = (
    "noreply",
    "no-reply",
    "donotreply",
    "do-not-reply",
    "mailer-daemon",
    "postmaster",
    "accommodations",
    "accommodation",
    "accessibility",
    "privacy",
    "legal",
    "security",
    "compliance",
    "support",
    "info",
    "press",
)
JUNK_EMAIL_DOMAINS = ("example.com", "sentry.io", "domain.com", "email.com")


@dataclass(frozen=True)
class FilterDecision:
    kept: bool
    reason: str
    clean_emails: list[str]
    min_years_found: int | None = None


def is_posted_today(
    posting: JobPosting,
    now_utc: datetime | None = None,
    mode: str = "ist_day",
) -> bool:
    """Return True if posting matches today's IST calendar day (or rolling 24h window)."""
    now = now_utc or datetime.now(timezone.utc)
    if posting.posted_at is not None:
        dt = posting.posted_at if posting.posted_at.tzinfo else posting.posted_at.replace(tzinfo=timezone.utc)
        if mode == "24h":
            return (now - dt) <= timedelta(hours=24)
        return dt.astimezone(IST).date() == now.astimezone(IST).date()

    # Some LinkedIn HTML cards only emit relative text like "3 hours ago" or "Today".
    txt = posting.posted_text.lower()
    return any(tok in txt for tok in ("just now", "minute", "hour", "today"))


def clean_emails(raw_emails: list[str]) -> list[str]:
    out: list[str] = []
    for email in raw_emails:
        e = email.strip().lower()
        if "@" not in e or e.endswith((".png", ".jpg", ".jpeg", ".svg", ".webp")):
            continue
        local, domain = e.split("@", 1)
        if local in JUNK_EMAIL_PREFIXES or domain in JUNK_EMAIL_DOMAINS:
            continue
        out.append(e)
    return sorted(set(out))


def extract_min_years_required(text: str) -> int | None:
    scrubbed = RE_COMPANY_AGE.sub(" ", text)
    mins: list[int] = []
    for m in RE_YEARS.finditer(scrubbed):
        lo = int(m.group(1))
        if 0 <= lo <= 25:
            mins.append(lo)
    for m in RE_WORD_YEARS.finditer(scrubbed):
        mins.append(WORD_NUMBERS[m.group(1).lower()])
    return min(mins) if mins else None


def evaluate_prefilter(
    posting: JobPosting,
    max_required_years: int = 3,
    now_utc: datetime | None = None,
    today_mode: str = "ist_day",
) -> FilterDecision:
    if not is_posted_today(posting, now_utc=now_utc, mode=today_mode):
        return FilterDecision(False, "not_posted_today", [])

    header_zone = f"{posting.title}\n{posting.description[:500]}"
    full_text = f"{posting.title}\n{posting.location}\n{posting.description}"

    min_desc_len = 25 if posting.source == "linkedin_job" else 60
    if len(posting.description.strip()) < min_desc_len:
        return FilterDecision(False, "empty_or_too_short", [])
    if RE_SEEKER.search(header_zone):
        return FilterDecision(False, "job_seeker_post", [])
    if RE_UNPAID.search(full_text):
        return FilterDecision(False, "unpaid_or_commission", [])
    if RE_INTERN_ROLE.search(posting.title) or (
        posting.source == "linkedin_post" and RE_INTERN_ROLE.search(posting.description[:250])
    ):
        return FilterDecision(False, "internship", [])

    # Structured job boards have a real title field — require AI role or Core-AI-backed engineering title.
    role_text = header_zone if posting.source == "linkedin_post" else posting.title
    if max_required_years <= 3 and RE_CSUITE.search(role_text):
        return FilterDecision(False, "senior_exec_role", [])
    is_core_ai_eng = bool(RE_ENG_TITLE.search(role_text) and RE_CORE_AI_TECH.search(full_text))
    if not (RE_AI_ROLE.search(role_text) or is_core_ai_eng):
        return FilterDecision(False, "not_ai_engineer_role", [])

    if posting.location.strip() and not RE_INDIA_OR_REMOTE.search(posting.location):
        return FilterDecision(False, "location_or_auth_ineligible", [])
    if RE_FOREIGN_LOCK.search(full_text) and "india" not in posting.location.lower():
        return FilterDecision(False, "location_or_auth_ineligible", [])
    if RE_ELITE_COLLEGE_ONLY.search(full_text):
        return FilterDecision(False, "college_restriction", [])

    if RE_MULTI_ROLE.search(posting.description) and posting.source == "linkedin_post":
        role1_body = RE_ROLE2_SPLIT.split(posting.description, maxsplit=1)[0]
        years_scope = f"{posting.title}\n{role1_body}"
    else:
        years_scope = full_text
    min_yrs = extract_min_years_required(years_scope)
    if min_yrs is not None and min_yrs > max_required_years:
        return FilterDecision(False, f"experience_too_high_{min_yrs}y", [], min_years_found=min_yrs)

    valid_emails = clean_emails(posting.emails_in_text)
    if posting.source == "linkedin_post" and not valid_emails:
        has_apply_link = bool(RE_URL.search(posting.description)) or bool(RE_JOB_LINK_HINT.search(posting.description))
        if not has_apply_link:
            return FilterDecision(False, "linkedin_post_missing_email_or_link", [])

    return FilterDecision(True, "passed", valid_emails, min_years_found=min_yrs)
