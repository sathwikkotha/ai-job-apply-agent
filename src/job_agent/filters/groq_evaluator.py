"""Stage 2 Groq Free-Tier LLM scorer and grounded email/career-form writer."""

import json
import logging
import re
import time

import httpx

from job_agent.models import FitAssessment, JobPosting

logger = logging.getLogger(__name__)
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"

SYSTEM_PROMPT = """Strict technical screener & application writer for Sathwik Kotha (1.2 YOE, B.Tech MGIT Hyderabad).
Return ONLY valid JSON matching OUTPUT_JSON_SCHEMA.

SCORING:
- is_ai_engineer_role=true ONLY if >=30% of the job builds core AI systems (RAG pipelines, AI agents/tool-calling,
  LLM orchestration, evals, vector search/reranking, fine-tuning, NLP/ML models) alongside SDE/backend work.
- Set is_ai_engineer_role=false and fit_score<=4 for pure backend/full-stack/DevOps CRUD jobs that only ask you to
  "use AI tools/Copilot/Cursor" to code faster without building core AI systems.
- MULTI-ROLE POSTS: If a post lists 2+ roles (e.g. Role 1 AI Engineer + Role 2 Java Developer 5+ yrs), evaluate ONLY
  the AI/GenAI/LLM role's fit and years.
- location_eligible=true for India (onsite/hybrid/remote) or global remote (false for US/EU-only or unknown US city).
- If post requires IIT-only background, set fit_score <= 2.
- Extract max_years_required (int or null). If min years > 3, fit_score <= 4.
- If 0-3 yrs (or unstated) and >=30% core AI/RAG/Agent/LLM engineering fit, score 7-9.

TRUTHFULNESS:
- Cite ONLY skills/frameworks/projects in CANDIDATE (never claim LangChain/LangGraph/other unlisted tools or >1.5 YOE).
- Never claim "sub-second" latency (exact TrueCore AI Assist TTFT is "<1.5s").
- draft_body: 110-140 words plain text, first person, no emojis, end with "Best regards,\nSathwik Kotha".
- career_form_blurb: 2 sentences written in FIRST PERSON ("I ..."), never third person."""


RE_SUBSECOND = re.compile(r"\bsub[\s-]+second\b", re.IGNORECASE)


def _sanitize_copy(text: str) -> str:
    return RE_SUBSECOND.sub("<1.5s", text)


class GroqEvaluator:
    def __init__(
        self,
        api_key: str,
        candidate_profile: dict,
        model: str = "openai/gpt-oss-120b",
        fallback_model: str = "openai/gpt-oss-20b",
        min_interval_s: float = 1.0,
        client: httpx.Client | None = None,
    ):
        self.api_key = api_key.strip()
        self.candidate_profile = candidate_profile
        self.model = model
        self.fallback_model = fallback_model
        self.min_interval_s = min_interval_s
        self._client = client or httpx.Client(timeout=45.0)
        self._owns_client = client is None
        self._last_call_ts = 0.0
        self._compact_profile = {
            "name": candidate_profile.get("name", "Sathwik Kotha"),
            "yoe": candidate_profile.get("years_experience", 1.2),
            "education": candidate_profile.get("education", ""),
            "skills": candidate_profile.get("verified_skills", []),
            "projects": candidate_profile.get("flagship_highlights", []),
        }

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def assess(self, posting: JobPosting, candidate_emails: list[str]) -> FitAssessment:
        user_payload = {
            "CANDIDATE": self._compact_profile,
            "JOB": {
                "source": posting.source,
                "title": posting.title,
                "company": posting.company,
                "location": posting.location,
                "emails": candidate_emails,
                "description": posting.description[:1600],
            },
            "OUTPUT_JSON_SCHEMA": {
                "is_ai_engineer_role": "bool",
                "max_years_required": "int|null",
                "location_eligible": "bool",
                "fit_score": "int 0..10",
                "target_email": "str",
                "reason": "short str",
                "draft_subject": "str",
                "draft_body": "str",
                "career_form_blurb": "str",
            },
        }

        for attempt in range(5):
            elapsed = time.monotonic() - self._last_call_ts
            if elapsed < self.min_interval_s:
                time.sleep(self.min_interval_s - elapsed)
            self._last_call_ts = time.monotonic()

            active_model = self.fallback_model if (attempt >= 2 and self.fallback_model) else self.model
            try:
                resp = self._client.post(
                    GROQ_CHAT_URL,
                    headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                    json={
                        "model": active_model,
                        "temperature": 0.1,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": SYSTEM_PROMPT},
                            {"role": "user", "content": json.dumps(user_payload)},
                        ],
                    },
                )
            except httpx.HTTPError as exc:
                if attempt < 4:
                    logger.warning("Groq transport error (%s): %s; retrying.", active_model, exc)
                    time.sleep(2.0)
                    continue
                raise
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < 4:
                retry_after = float(resp.headers.get("retry-after", "4"))
                logger.info("Groq HTTP %s (%s); sleeping %.1fs.", resp.status_code, active_model, retry_after)
                time.sleep(min(retry_after, 25.0))
                continue
            if resp.is_error:
                logger.error("Groq API error %s (%s): %s", resp.status_code, active_model, resp.text[:400])
            resp.raise_for_status()
            content = str(resp.json()["choices"][0]["message"]["content"]).strip()
            if content.startswith("```"):
                content = content.strip("`").removeprefix("json").strip()
            assessment = FitAssessment.model_validate_json(content)
            body = _sanitize_copy(assessment.draft_body)
            blurb = _sanitize_copy(assessment.career_form_blurb)
            if body and "sathwik" not in body.lower():
                body = body.rstrip() + "\n\nBest regards,\nSathwik Kotha"
            if body != assessment.draft_body or blurb != assessment.career_form_blurb:
                assessment = assessment.model_copy(update={"draft_body": body, "career_form_blurb": blurb})
            return assessment

        raise RuntimeError("Groq evaluation failed after retries")
