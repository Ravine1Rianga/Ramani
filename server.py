import json
import os
import sqlite3
import html
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.getenv("DATA_DIR", BASE_DIR)
DB_PATH = os.path.join(DATA_DIR, "ramani_waitlist.db")
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
HOST = "0.0.0.0"
PORT = int(os.getenv("PORT", "8080"))

_PG = None


def _load_pg():
    global _PG
    if _PG is not None:
        return _PG
    try:
        import psycopg2
        import psycopg2.extras
        from psycopg2 import errors as pg_errors

        _PG = {
            "psycopg2": psycopg2,
            "extras": psycopg2.extras,
            "errors": pg_errors,
        }
    except ImportError as error:
        raise RuntimeError(
            "DATABASE_URL is set but psycopg2 is not installed. "
            "Install dependencies with: pip install -r requirements.txt"
        ) from error
    return _PG


def use_postgres():
    return bool(DATABASE_URL)


def pg_conn():
    if not use_postgres():
        raise RuntimeError("PostgreSQL not configured.")
    pg = _load_pg()
    return pg["psycopg2"].connect(DATABASE_URL)


def init_db():
    if use_postgres():
        conn = pg_conn()
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS waitlist (
                id BIGSERIAL PRIMARY KEY,
                first_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL DEFAULT 'website',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS contact_messages (
                id BIGSERIAL PRIMARY KEY,
                first_name TEXT NOT NULL,
                last_name TEXT NOT NULL,
                email TEXT NOT NULL,
                role TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        conn.commit()
        conn.close()
        return

    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS waitlist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            first_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            source TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS contact_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            email TEXT NOT NULL,
            role TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def json_response(handler, payload, status=200):
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def html_response(handler, html, status=200):
    body = html.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


class RamaniHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/":
            return self.serve_file("index.html", "text/html; charset=utf-8")
        if path == "/logo.png":
            return self.serve_file("logo.png", "image/png")
        if path == "/waitlist":
            return self.serve_waitlist_page()
        if path == "/api/waitlist":
            return self.serve_waitlist_json()
        if path == "/api/waitlist/count":
            return self.serve_waitlist_count()

        self.send_error(404, "Not Found")

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/contact":
            return self.handle_contact_post()
        if parsed.path != "/api/waitlist":
            return self.send_error(404, "Not Found")

        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            return json_response(self, {"error": "Invalid JSON body."}, 400)

        first_name = (data.get("firstName") or "").strip()
        email = (data.get("email") or "").strip().lower()
        source = (data.get("source") or "website").strip()

        if not first_name:
            first_name = "Waitlist"
        if not email:
            return json_response(self, {"error": "Email is required."}, 400)
        if "@" not in email or "." not in email:
            return json_response(self, {"error": "Please enter a valid email address."}, 400)

        if use_postgres():
            created_at = datetime.now(timezone.utc)
            conn = pg_conn()
            cur = conn.cursor()
            try:
                cur.execute(
                    """
                    INSERT INTO waitlist (first_name, email, source, created_at)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (first_name, email, source, created_at),
                )
                conn.commit()
            except Exception as error:
                conn.rollback()
                pg = _load_pg()
                if isinstance(error, pg["errors"].UniqueViolation):
                    conn.close()
                    return json_response(self, {"error": "This email is already on the waitlist."}, 409)
                conn.close()
                raise
            conn.close()
            return json_response(self, {"message": "Successfully added to waitlist."}, 201)

        created_at = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()

        try:
            cur.execute(
                "INSERT INTO waitlist(first_name, email, source, created_at) VALUES(?, ?, ?, ?)",
                (first_name, email, source, created_at),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.close()
            return json_response(self, {"error": "This email is already on the waitlist."}, 409)

        conn.close()
        return json_response(self, {"message": "Successfully added to waitlist."}, 201)

    def serve_file(self, filename, content_type):
        file_path = os.path.join(BASE_DIR, filename)
        if not os.path.exists(file_path):
            self.send_error(404, "File not found")
            return
        with open(file_path, "rb") as f:
            content = f.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        if content_type.startswith("text/html"):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
        self.end_headers()
        self.wfile.write(content)

    def serve_waitlist_json(self):
        if use_postgres():
            pg = _load_pg()
            conn = pg_conn()
            cur = conn.cursor(cursor_factory=pg["extras"].RealDictCursor)
            cur.execute(
                "SELECT id, first_name AS \"firstName\", email, source, created_at AS \"createdAt\" "
                "FROM waitlist ORDER BY id DESC"
            )
            rows = cur.fetchall()
            conn.close()
            return json_response(self, rows)

        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute(
            "SELECT id, first_name, email, source, created_at FROM waitlist ORDER BY id DESC"
        )
        rows = cur.fetchall()
        conn.close()
        result = [
            {
                "id": row[0],
                "firstName": row[1],
                "email": row[2],
                "source": row[3],
                "createdAt": row[4],
            }
            for row in rows
        ]
        return json_response(self, result)

    def serve_waitlist_count(self):
        if use_postgres():
            conn = pg_conn()
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM waitlist")
            count = int(cur.fetchone()[0])
            conn.close()
            return json_response(self, {"count": count})

        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM waitlist")
        count = int(cur.fetchone()[0])
        conn.close()
        return json_response(self, {"count": count})

    def handle_contact_post(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            return json_response(self, {"error": "Invalid JSON body."}, 400)

        first_name = (data.get("firstName") or "").strip()
        last_name = (data.get("lastName") or "").strip()
        email = (data.get("email") or "").strip().lower()
        role = (data.get("role") or "").strip()
        message = (data.get("message") or "").strip()

        if not first_name or not last_name or not email or not role or not message:
            return json_response(self, {"error": "All fields are required."}, 400)
        if "@" not in email or "." not in email:
            return json_response(self, {"error": "Please enter a valid email address."}, 400)
        if len(message) < 20:
            return json_response(self, {"error": "Message must be at least 20 characters."}, 400)

        created_at = datetime.now(timezone.utc)
        if use_postgres():
            conn = pg_conn()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO contact_messages (first_name, last_name, email, role, message, created_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (first_name, last_name, email, role, message, created_at),
            )
            conn.commit()
            conn.close()
            return json_response(self, {"message": "Thank you — we received your message."}, 201)

        created_at_iso = created_at.isoformat()
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO contact_messages(first_name, last_name, email, role, message, created_at)
            VALUES(?, ?, ?, ?, ?, ?)
            """,
            (first_name, last_name, email, role, message, created_at_iso),
        )
        conn.commit()
        conn.close()
        return json_response(self, {"message": "Thank you — we received your message."}, 201)

    def serve_waitlist_page(self):
        if use_postgres():
            conn = pg_conn()
            cur = conn.cursor()
            cur.execute(
                "SELECT first_name, email, source, created_at "
                "FROM waitlist ORDER BY id DESC"
            )
            rows = cur.fetchall()
            conn.close()
        else:
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            cur.execute(
                "SELECT first_name, email, source, created_at FROM waitlist ORDER BY id DESC"
            )
            rows = cur.fetchall()
            conn.close()

        row_html = "".join(
            f"<tr>"
            f"<td>{html.escape(str(r[0]))}</td>"
            f"<td>{html.escape(str(r[1]))}</td>"
            f"<td>{html.escape(str(r[2]))}</td>"
            f"<td>{html.escape(str(r[3]))}</td>"
            f"</tr>" for r in rows
        )
        html = f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>RAMANI Waitlist</title>
  <style>
    body {{ font-family: Inter, Arial, sans-serif; margin: 24px; background: #fff8ed; color: #3a2418; }}
    .wrap {{ max-width: 1100px; margin: 0 auto; }}
    h1 {{ margin-bottom: 8px; }}
    p {{ color: #6a4531; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 18px; background: white; border-radius: 10px; overflow: hidden; }}
    th, td {{ text-align: left; padding: 12px; border-bottom: 1px solid #f0dfcc; }}
    th {{ background: #c4450e; color: #fff; }}
    .count {{ font-weight: 700; color: #8f2f08; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>RAMANI Waitlist</h1>
    <p>Total signups: <span class="count">{len(rows)}</span></p>
    <table>
      <thead><tr><th>First Name</th><th>Email</th><th>Source</th><th>Signed Up At (UTC)</th></tr></thead>
      <tbody>{row_html or "<tr><td colspan='4'>No signups yet.</td></tr>"}</tbody>
    </table>
  </div>
</body>
</html>"""
        return html_response(self, html)

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    init_db()
    server = HTTPServer((HOST, PORT), RamaniHandler)
    # 0.0.0.0 is bind-only; browsers need localhost or 127.0.0.1
    browse = f"http://127.0.0.1:{PORT}"
    print(f"RAMANI listening on {HOST}:{PORT} (all interfaces)")
    print(f"Open in your browser: {browse}/")
    print(f"Waitlist table view: {browse}/waitlist")
    server.serve_forever()
