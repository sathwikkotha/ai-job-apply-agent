"""Unified data models for scraped job postings, fit decisions, and email drafts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SourceKind = Literal[
    "linkedin_post",
    "linkedin_job",
    "ats_greenhouse",
    "ats_lever",
    "ats_ashby",
    "remotive",
    "remoteok",
]


class JobPosting(BaseModel):
    uid: str
    source: SourceKind
    title: str
    company: str = ""
    location: str = ""
    url: str
    apply_url: str = ""
    description: str
    posted_at: datetime | None = None
    posted_text: str = ""
    emails_in_text: list[str] = Field(default_factory=list)


class FitAssessment(BaseModel):
    is_ai_engineer_role: bool
    max_years_required: int | None = None
    location_eligible: bool
    fit_score: int = Field(ge=0, le=10)
    target_email: str = ""
    reason: str
    draft_subject: str = ""
    draft_body: str = ""
    career_form_blurb: str = ""
