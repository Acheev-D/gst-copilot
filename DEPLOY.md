# Deployment Guide: GST ITC Audit Copilot

Zero-cost deployment using **Render** (free web service for FastAPI backend) and **Vercel** (free hobby tier for Vite + React frontend), with **Hugging Face Spaces** documented as a fallback.

## Live URLs
- **Frontend (Vercel):** https://gst-copilot-pearl.vercel.app
- **Backend (Render):** https://gst-copilot-t254.onrender.com
- **GitHub Repo (`Acheev-D`):** https://github.com/Acheev-D/gst-copilot

---

## 1. Push to GitHub (`Acheev-D`)

1. Create a new repository on GitHub under `Acheev-D` (e.g. `gst-copilot`), **without** initializing a README/license.
2. Push your local `main` branch:
   ```bash
   git remote add origin https://github.com/Acheev-D/gst-copilot.git
   git push -u origin main
   ```
   *(Verify `.env`, `.venv/`, `node_modules/`, `dist/`, and `*.db` are not tracked via `git status`.)*

---

## 2. Deploy Backend to Render (Free Web Service)

The repository includes [render.yaml](file:///home/acheev/gst-copilot/render.yaml) at the root.

1. In the Render Dashboard, click **New + -> Blueprint** (or **New + -> Web Service**).
2. Connect your GitHub repository (`Acheev-D/gst-copilot`).
3. Render reads `render.yaml` (`rootDir: backend`, build `pip install -r requirements.txt`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`, health check `/api/health`).
4. Set the prompted secret/environment variables in Render:
   - `GEMINI_API_KEY`: your Google AI Studio key
   - `GROQ_API_KEY`: your Groq Console key
   - `CORS_ORIGINS`: initially `*` (update to your exact Vercel URL once deployed, e.g. `https://gst-copilot.vercel.app`)
   - `DB_PATH`: `/tmp/gst_copilot.db` (already set in `render.yaml`)
   - `GEMINI_MODEL`: `gemini-2.5-flash` (already set in `render.yaml`)
   - `GROQ_MODEL`: `openai/gpt-oss-20b` (already set in `render.yaml`)
5. Wait for the service to go live and verify `<RENDER_URL>/api/health` returns `{"status":"ok","providers_configured":{"gemini":true,"groq":true}}`.

> **Ephemeral Disk Note (Render Free Tier):** Render's free tier uses an ephemeral filesystem, so SQLite data at `/tmp/gst_copilot.db` (past runs and LLM cache) is cleared on redeploy or spin-down restart. This is acceptable because all demo scenarios live as static files in `backend/data/scenarios/`, and any new run recreates tables automatically on startup.

---

## 3. Deploy Frontend to Vercel

1. In Vercel, click **Add New... -> Project** and import `Acheev-D/gst-copilot`.
2. Configure Project Settings:
   - **Root Directory:** `frontend`
   - **Framework Preset:** `Vite`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
3. Add Environment Variable:
   - `VITE_API_URL` = `<RENDER_URL>` (e.g. `https://gst-copilot-api.onrender.com`, **no trailing slash**)
4. Click **Deploy**.
5. Copy the resulting Vercel URL (e.g. `https://gst-copilot.vercel.app`), return to Render **Environment**, and update `CORS_ORIGINS` to that exact Vercel URL (without trailing slash).

---

## 4. Verify Deployed Backend (`e2e_remote.py`)

Run from `backend/`:
```bash
python scripts/e2e_remote.py <RENDER_URL>
```
This checks `/api/health`, runs all 4 scenarios (`smoke`, `clean`, `violations`, `complex`), verifies every flag and ITC total against `expected_results.json`, approves all flags, and downloads/validates the `.xlsx` export.

To test failover & degraded mode on Render:
1. Temporarily set `GEMINI_API_KEY=invalid` in Render → re-run `e2e_remote.py <RENDER_URL> --scenarios smoke` → verify Groq answers.
2. Temporarily set both keys to `invalid` → re-run `e2e_remote.py <RENDER_URL> --scenarios smoke` → verify `explanation_source: template`.
3. Restore valid keys afterwards.

---

## 5. Uptime Monitor (Keep Backend Warm for Judging)

Render free-tier instances spin down after ~15 minutes of inactivity (causing a ~30–60s cold start; the UI shows a "starting the server" screen during wake-up).
To keep the backend warm during judging (1–2 Dec 2026):
1. Create a free monitor on **UptimeRobot** (`uptimerobot.com`) or **cron-job.org**.
2. Monitor type: **HTTP(S)** GET to `<RENDER_URL>/api/health`.
3. Interval: every **10 minutes** (or 14 minutes).

---

## 6. Fallback: Hugging Face Spaces (Docker)

If Render free tier is unavailable:
1. Create a new Hugging Face Space with SDK **Docker** (CPU basic, free).
2. Add a `Dockerfile` in `backend/` exposing port `7860`:
   ```dockerfile
   FROM python:3.12-slim
   WORKDIR /app
   COPY requirements.txt .
   RUN pip install --no-cache-dir -r requirements.txt
   COPY . .
   CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]
   ```
3. Set `GEMINI_API_KEY`, `GROQ_API_KEY`, `CORS_ORIGINS`, `DB_PATH=/tmp/gst_copilot.db` in Space **Settings -> Variables and secrets**.
4. Point Vercel's `VITE_API_URL` to `https://<username>-<space-name>.hf.space`.

---

## Troubleshooting & Free-Tier Limits
- **Stuck on "Waiting for the server…" (404 on `/api/health`):** Ensure `VITE_API_URL` in Vercel is set to the plain URL `https://gst-copilot-t254.onrender.com` (not a Markdown `[url](url)` link, and no trailing slash). `frontend/src/lib/api.ts` also normalizes accidental Markdown links as a safeguard.
- **CORS error in browser:** Ensure `CORS_ORIGINS` on Render matches the exact `https://...` Vercel origin with no trailing slash.
- **Cold start timeout:** First request after idle takes 30–60s on Render free tier; the frontend retries `/api/health` automatically.
- **Rate limits:** Gemini Flash free tier & Groq free tier (30 RPM / 8K TPM on `openai/gpt-oss-20b`); SQLite LLM cache prevents repeat calls for identical prompts while the instance is warm.
