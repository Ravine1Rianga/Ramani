# RAMANI

Landing page + waitlist backend for RAMANI.

## Local run

1. Start the server:

   ```bash
   python server.py
   ```

2. Open:
   - App: `http://127.0.0.1:8080/`
   - Waitlist dashboard: `http://127.0.0.1:8080/waitlist`

## Deploy on Render

This repo includes `render.yaml` for quick deploy.

1. Push this project to GitHub.
2. In Render, click **New +** -> **Blueprint**.
3. Select your GitHub repo and deploy.
4. Render will:
   - Run `python server.py`
   - Mount persistent storage at `/var/data`
   - Save waitlist records in SQLite at `/var/data/ramani_waitlist.db`

After deploy:
- Main app: `https://<your-service>.onrender.com/`
- Waitlist viewer: `https://<your-service>.onrender.com/waitlist`
