#!/usr/bin/env python3
"""Text Page server: static writing page plus optional private, per-account notes.

Signed-out visitors keep their note in browser localStorage only. Signed-in
visitors (via Authentik forward auth in front of /login and /api) get a note
stored on the server, keyed by their Authentik user id.

Identity comes from the X-authentik-* headers that the Authentik outpost adds.
Traefik only routes /api, /login and /outpost.goauthentik.io through the
Authentik middleware, and strips client-sent X-authentik-* headers on the
public router, so these headers cannot be forged by visitors.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("DATA_DIR", ROOT / "data")).expanduser().resolve()
NOTES_DIR = DATA_DIR / "notes"
MAX_NOTE_BYTES = 1024 * 1024  # 1 MB of text per account

STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/favicon.svg": ("favicon.svg", "image/svg+xml"),
    "/favicon-32.png": ("favicon-32.png", "image/png"),
    "/favicon.ico": ("favicon-32.png", "image/png"),
    "/apple-touch-icon.png": ("apple-touch-icon.png", "image/png"),
    "/plain-text/": ("plain-text/index.html", "text/html; charset=utf-8"),
    "/plain-text/index.html": ("plain-text/index.html", "text/html; charset=utf-8"),
}


def note_path(uid: str) -> Path:
    digest = hashlib.sha256(uid.encode("utf-8")).hexdigest()
    return NOTES_DIR / f"{digest}.json"


def atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_name = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as temporary:
            temporary_name = temporary.name
            temporary.write(content)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_name, path)
    finally:
        if temporary_name and os.path.exists(temporary_name):
            os.unlink(temporary_name)


class Handler(BaseHTTPRequestHandler):
    server_version = "TextPage/1.0"

    def log_message(self, *args) -> None:  # keep note contents and users out of logs
        pass

    # -- helpers -------------------------------------------------------------
    def send_bytes(self, status: int, body: bytes, content_type: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, status: int, payload: dict) -> None:
        self.send_bytes(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def redirect(self, location: str) -> None:
        self.send_bytes(302, b"", "text/plain; charset=utf-8", {"Location": location})

    def user(self) -> dict | None:
        uid = (self.headers.get("X-authentik-uid") or "").strip()
        username = (self.headers.get("X-authentik-username") or "").strip()
        if not uid and not username:
            return None
        return {
            "uid": uid or username,
            "username": username,
            "name": (self.headers.get("X-authentik-name") or "").strip() or username,
        }

    def require_same_origin(self) -> None:
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        if not origin or not host or urlsplit(origin).netloc.lower() != host.lower():
            raise PermissionError("This request must come from the same site as the page.")

    # -- routes --------------------------------------------------------------
    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_GET(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path
        try:
            if path == "/login":
                # Only reachable through Authentik; arriving here means sign-in worked.
                return self.redirect("/")
            if path == "/api/me":
                user = self.user()
                if not user:
                    return self.send_json(401, {"error": "Not signed in."})
                return self.send_json(200, {"username": user["username"], "name": user["name"]})
            if path == "/api/note":
                user = self.user()
                if not user:
                    return self.send_json(401, {"error": "Not signed in."})
                file = note_path(user["uid"])
                if not file.is_file():
                    return self.send_json(200, {"content": "", "updatedAt": None})
                data = json.loads(file.read_text(encoding="utf-8"))
                return self.send_json(200, {"content": data.get("content", ""), "updatedAt": data.get("updatedAt")})
            if path == "/plain-text":
                return self.redirect("/plain-text/")
            if path in STATIC_FILES:
                name, content_type = STATIC_FILES[path]
                return self.send_bytes(200, (ROOT / name).read_bytes(), content_type)
            self.send_json(404, {"error": "Not found."})
        except (OSError, ValueError) as error:
            self.send_json(500, {"error": f"Could not read data: {error.__class__.__name__}"})

    def do_PUT(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path
        try:
            if path != "/api/note":
                return self.send_json(404, {"error": "Not found."})
            user = self.user()
            if not user:
                return self.send_json(401, {"error": "Not signed in."})
            self.require_same_origin()
            if not self.headers.get("Content-Type", "").lower().startswith("application/json"):
                return self.send_json(400, {"error": "Requests must use application/json."})
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_NOTE_BYTES * 2:
                return self.send_json(413, {"error": "The note is too large."})
            payload = json.loads(self.rfile.read(length))
            content = payload.get("content") if isinstance(payload, dict) else None
            if not isinstance(content, str) or len(content.encode("utf-8")) > MAX_NOTE_BYTES:
                return self.send_json(400, {"error": "The note must be text smaller than 1 MB."})
            updated = datetime.now(timezone.utc).isoformat(timespec="seconds")
            record = {"content": content, "updatedAt": updated}
            atomic_write(note_path(user["uid"]), json.dumps(record, ensure_ascii=False).encode("utf-8"))
            self.send_json(200, {"updatedAt": updated})
        except PermissionError as error:
            self.send_json(403, {"error": str(error)})
        except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
            self.send_json(400, {"error": "Request must contain valid JSON."})
        except OSError:
            self.send_json(500, {"error": "Could not save the note."})


def main() -> None:
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Text Page is listening on http://{host}:{port}")
    print(f"Account notes directory: {NOTES_DIR}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Text Page.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
