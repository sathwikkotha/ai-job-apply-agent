"""CLI entrypoint for running the daily zero-cost AI Engineer job pipeline."""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from job_agent.pipeline import RunConfig, run_pipeline


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    parser = argparse.ArgumentParser(prog="job-agent")
    parser.add_argument("--dry-run", action="store_true", help="Do not touch Gmail or mark jobs as seen")
    parser.add_argument("--today-mode", choices=["ist_day", "24h"], default="ist_day")
    parser.add_argument("--profile", type=Path, default=Path("config/candidate_profile.json"))
    parser.add_argument("--boards", type=Path, default=Path("config/ats_boards.json"))
    args = parser.parse_args(argv)

    profile = json.loads(args.profile.read_text(encoding="utf-8"))
    boards = json.loads(args.boards.read_text(encoding="utf-8"))

    resume_env = os.environ.get("RESUME_PDF_PATH", "resume/Sathwik_Kotha_Resume.pdf")
    cfg = RunConfig(
        candidate_profile=profile,
        boards_config=boards,
        groq_api_key=os.environ.get("GROQ_API_KEY", ""),
        groq_model=os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"),
        apify_token=os.environ.get("APIFY_TOKEN", ""),
        apify_max_posts=int(os.environ.get("APIFY_MAX_POSTS_PER_QUERY", "10")),
        enable_linkedin_public_jobs=os.environ.get("ENABLE_LINKEDIN_PUBLIC_JOBS", "true").lower() == "true",
        enable_free_ats_boards=os.environ.get("ENABLE_FREE_ATS_BOARDS", "true").lower() == "true",
        enable_remote_apis=os.environ.get("ENABLE_REMOTE_APIS", "true").lower() == "true",
        max_required_years=int(os.environ.get("MAX_REQUIRED_YEARS", "3")),
        min_fit_score=int(os.environ.get("MIN_FIT_SCORE", "7")),
        max_drafts_per_run=int(os.environ.get("MAX_DRAFTS_PER_RUN", "25")),
        today_mode=args.today_mode,
        dry_run=args.dry_run,
        database_url=os.environ.get("DATABASE_URL", ""),
        resume_pdf=Path(resume_env) if resume_env else None,
        credentials_file=Path(os.environ.get("GMAIL_CREDENTIALS_FILE", "credentials.json")),
        token_file=Path(os.environ.get("GMAIL_TOKEN_FILE", "token.json")),
        digest_recipient=os.environ.get("DIGEST_RECIPIENT_EMAIL", ""),
    )

    stats = run_pipeline(cfg)
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
