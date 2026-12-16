# Zero-Cost Cloud Hosting Guide (Render + Neon Postgres + cron-job.org)

This setup runs your AI Engineer Job Agent **24/7 for ₹0 (no credit card)** with:
- A password-protected Web UI to browse daily Drafts, Google Forms, ATS links, Skipped roles, and change settings anytime.
- Persistent PostgreSQL storage (`Neon.tech`) so Render restarts never wipe your job history or schedule settings.
- A free external scheduler (`cron-job.org`) that wakes Render reliably for your **1x daily run** (default `12:15 IST`).

---

## Step 1: Create Free Neon Postgres Database (₹0, no card)
1. Sign up at [neon.tech](https://neon.tech) and create a project (free tier).
2. Copy your **Connection String** (starts with `postgresql://...`). Keep it handy as `DATABASE_URL`.

## Step 2: Push Code to a **Private** GitHub Repo
1. Initialize git inside `E:\ai-job-apply-agent` and push to a **Private** GitHub repository (`.env`, `credentials.json`, `token.json`, `resume/*.pdf`, and `data/` stay excluded via `.gitignore`).

## Step 3: Export Your Headless Cloud Env Values Locally
Run these two PowerShell commands in `E:\ai-job-apply-agent` (never commit the outputs!):

1. Copy your Gmail OAuth token JSON in one line (`GMAIL_TOKEN_JSON`):
   ```powershell
   Get-Content -Raw token.json
   ```
2. Convert your resume PDF to Base64 (`RESUME_PDF_BASE64`):
   ```powershell
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("resume\Sathwik_Kotha_Resume.pdf")) | Set-Clipboard
   ```
   *(That copies the Base64 string straight to your clipboard so you can paste it into Render!)*

## Step 4: Deploy on Render Free
1. Go to [dashboard.render.com](https://dashboard.render.com) → **New +** → **Blueprint** (or **Web Service**) → select your private repo.
   - Build Command: `pip install .`
   - Start Command: `uvicorn job_agent.web:app --host 0.0.0.0 --port $PORT`
   - Health Check Path: `/healthz`
2. Under **Environment**, add these variables:
   - `DATABASE_URL` = your Neon `postgresql://...` string
   - `GROQ_API_KEY` = from `.env`
   - `APIFY_TOKEN` = from `.env`
   - `DASHBOARD_PASSWORD` = any strong password for opening the UI
   - `CRON_SECRET` = random long string (or auto-generated from Blueprint)
   - `SESSION_SECRET` = random long string (or auto-generated from Blueprint)
   - `GMAIL_TOKEN_JSON` = pasted contents of `token.json`
   - `RESUME_PDF_BASE64` = pasted Base64 string from Step 3
   - `DIGEST_RECIPIENT_EMAIL` = `sathwikkotha2003@gmail.com`
   - `DEFAULT_SCHEDULE_TIME_IST` = `12:15`
3. Deploy and open `https://<your-app>.onrender.com` to test login!

## Step 5: Set Up Free Daily Heartbeat on cron-job.org (₹0)
1. Sign up free at [cron-job.org](https://cron-job.org) → **Create cronjob**.
2. **URL:** `https://<your-app>.onrender.com/api/tick?secret=<YOUR_CRON_SECRET>`
3. **Schedule:** Every **30 minutes** (or every **1 hour**).
   - Every ping wakes Render and checks your **IST time saved in the Web UI** (`12:15 IST` default).
   - Once the clock passes your chosen time, it runs **1x for that IST day**, creates Gmail Drafts, emails your HTML Digest, and ignores extra ticks until tomorrow!
4. Whenever you change the time in **Customize & Schedule** inside the Web UI, it takes effect automatically without editing `cron-job.org`.

## Running the Web Dashboard Locally First
```powershell
Set-Location E:\ai-job-apply-agent
.\.venv\Scripts\job-agent-web.exe
```
Then open `http://127.0.0.1:8000`.
