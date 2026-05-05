# RAMANI

Landing page + waitlist backend for RAMANI.

## Deploy on Render (recommended)

This repo is configured to run on Render with:
- `server.py` serving `index.html`, `logo.png`, `/api/waitlist`, and `/waitlist`
- **Render Postgres** via `DATABASE_URL` (see `render.yaml`)

### 1) Deploy using Blueprint

1. Push this repo to GitHub.
2. In Render: **New +** -> **Blueprint**.
3. Select this repo and deploy.
4. Render will create:
   - Web service `ramani`
   - Postgres database `ramani-db`
   - `DATABASE_URL` wired automatically

After deploy:
- App: `https://<your-service>.onrender.com/`
- Waitlist dashboard: `https://<your-service>.onrender.com/waitlist`
- Waitlist API:
  - `GET /api/waitlist` (list)
  - `POST /api/waitlist` (`{ "firstName": "...", "email": "...", "source": "..." }`)

### 2) Local development

Install dependencies:
```bash
pip install -r requirements.txt
```

Either run with SQLite (no env vars):
```bash
python server.py
```

Or run with Postgres by setting `DATABASE_URL` to your Render/Supabase/Neon connection string.

## Optional: Vercel + Supabase (serverless)

If you prefer Vercel, this repo also includes:
- `api/waitlist.js` (Vercel serverless)
- `waitlist.html` + `vercel.json`

Follow Supabase setup in `supabase/schema.sql` and configure `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` in Vercel.
