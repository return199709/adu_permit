# Intake API

A FastAPI service that receives the "Check my lot" form from both sites.

Run locally: `pip install -r requirements.txt && uvicorn main:app --reload --port 8010`
Then set `api_url` in `web/src/<site>/site.json` to `http://localhost:8010` and rebuild.

On Render it is the `lot-check-api` web service in `render.yaml`. Set these in its Environment tab:

- `ALLOWED_ORIGINS` — the two site URLs, comma-separated (the `*.onrender.com` ones until domains are set).
- `ADMIN_TOKEN` — any long random string; then `https://<api>/submissions?token=...` lists submissions as JSON.
- `RESEND_API_KEY` and `NOTIFY_EMAIL` — optional; a free resend.com account emails you each submission.

Storage is SQLite. Render's free tier has no persistent disk, so attach one (Settings → Disks, mount
`/var/data`, and set `DB_PATH=/var/data/submissions.db`) or rely on the email copy.
