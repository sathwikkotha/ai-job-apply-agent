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

## Step 3: Export Your Gmail Token Locally
Run this PowerShell command in `E:\ai-job-apply-agent` (never commit the output!):

1. Open `token.json` to copy `GMAIL_TOKEN_JSON`:
   ```powershell
   notepad token.json
   ```
*(Do **not** put the PDF in Render Environment Variables — Linux env vars fail above ~128 KB with `argument list too long`. Upload your PDF directly inside the Web UI under **Customize & Schedule -> Upload Resume PDF**, where it is saved safely in Neon Postgres!)*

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

## Step 5: Automated Daily Wake + Tick via GitHub Actions (₹0, Timeout-Proof)
Render Free sleeps after 15 minutes of inactivity and takes ~50s to cold-boot (which causes external 30s-timeout services like `cron-job.org` to abort before `/api/tick` runs). Instead, [daily.yml](.github/workflows/daily.yml) wakes `/healthz` with a **120s timeout** before calling `/api/tick`:
1. In your private GitHub repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**, add:
   - `RENDER_URL` = `https://<your-app>.onrender.com`
   - `CRON_SECRET` = the same `CRON_SECRET` value set in Render Environment
2. The workflow wakes Render hourly (`08:15`–`21:15 IST`), checks your **IST time saved in the Web UI** (`12:15 IST` default), runs **1x for that IST day** once past your chosen time, creates Gmail Drafts, emails your HTML Digest, and ignores extra ticks until tomorrow.
3. Whenever you change the time in **Customize & Schedule** inside the Web UI, it takes effect automatically without editing any secrets or workflows.
4. You can also test it anytime under GitHub **Actions** → **Daily AI Engineer Job Digest** → **Run workflow**.

## Running the Web Dashboard Locally First
```powershell
Set-Location E:\ai-job-apply-agent
.\.venv\Scripts\job-agent-web.exe
```
Then open `http://127.0.0.1:8000`.
