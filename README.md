# ai-job-apply-agent (₹0 Cost)

Daily **AI Engineer** job discovery, strict **IST today + fit** filtering, **Gmail Drafts** (with resume PDF attached), and **career-page / ATS digest** pipeline — built to run at **₹0 / $0/month**.

## Architecture

1. **Three Job Sources (₹0):**
   - **LinkedIn Feed Posts (Apify free `$5/mo` credit, no card):** `harvestapi/linkedin-post-search` capped at `10` posts × `5` AI queries (~`$3/mo`, stays inside free tier) to capture hiring-manager emails.
   - **LinkedIn Public Jobs (`linkedin.com/jobs-guest`, ₹0):** Searches `"AI Engineer"` / `"GenAI"` / `"LLM"` (`f_TPR=r86400`), extracting external career-page URLs where available.
   - **Free Startup & ATS Boards (₹0):** Public JSON feeds for **Greenhouse**, **Lever**, **Ashby**, **Remotive**, and **RemoteOK** (`config/ats_boards.json`).
2. **Two-Stage Precision Filter:**
   - **Stage 1 (Deterministic):** Strict **Asia/Kolkata (IST) today** check, AI/LLM/RAG role validation, `<= 3` years experience cap, foreign-auth exclusion, and `noreply`/junk email removal.
   - **Stage 2 (Groq Free Tier LLM):** Scores `0–10`, enforces `config/candidate_profile.json` truthfulness rules, writes tailored Gmail Drafts, and generates copy-pasteable career-form blurbs.
3. **Human-Safe Output:**
   - **Recruiter-email posts** → saved in **Gmail → Drafts** with your resume PDF attached (never blind-sent).
   - **Career-page / ATS openings** → delivered in one **Morning Digest Email** with direct apply links and tailored answers.
   - **SQLite Deduplication (`data/seen_jobs.db`):** Never drafts or digests the same job twice (`--dry-run` skips marking seen).

## Quickstart

```powershell
cd E:\ai-job-apply-agent
python -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
copy .env.example .env
```

### 1. Test Immediately (₹0 Dry Run — No Keys Required)
```powershell
job-agent --dry-run
```
Check `output/digest_YYYY-MM-DD.md` and `output/drafts_YYYY-MM-DD.json`.

### 2. Add Free Keys in `.env`
- **Groq Free API Key:** [console.groq.com](https://console.groq.com) (free, no card) → `GROQ_API_KEY`
- **Apify Free Account (optional for LinkedIn feed posts):** [apify.com](https://apify.com) (`$5/mo` free credit, no card) → `APIFY_TOKEN`
- **Gmail OAuth2 (for Drafts + Digest Email):**
  1. In [Google Cloud Console](https://console.cloud.google.com/), create a project → enable **Gmail API**.
  2. Configure OAuth Consent Screen (External → add `sathwikkotha2003@gmail.com` as Test User).
  3. Create **OAuth Client ID → Desktop App**, download JSON as `E:\ai-job-apply-agent\credentials.json`.
  4. Put your resume at `E:\ai-job-apply-agent\resume\Sathwik_Kotha_Resume.pdf`.
  5. Run `job-agent` once locally to authorize in your browser (creates `token.json`), then schedule daily at 8:00 AM IST via Windows Task Scheduler.

## Tests

```powershell
ruff check src tests
mypy src
pytest -q
```
