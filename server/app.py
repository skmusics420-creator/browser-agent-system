#!/usr/bin/env python3
"""Control panel + API for the browser-agent system.

Standard-library only (no web framework needed). Run:
  python3 server/app.py            # http://localhost:8000

API:
  POST /api/run     {name?, url, goal?}  -> starts a run, returns run_id
  GET  /api/runs                          -> list of past runs
  GET  /api/runs/<id>                     -> one run's log.json
  GET  /runs/<id>/<file>                  -> screenshots / files of a run
  GET  /api/status                        -> planner on/off, engine ok

Login: set PANEL_PASSWORD in .env (PANEL_USER, default "admin") and
every page/API call asks for that username + password (HTTP Basic
Auth). With no PANEL_PASSWORD set the panel is open — fine on your
own machine, never expose it like that. See README.md / DEPLOY.md.

A run uses the AI planner when MODEL_API_KEY is set; otherwise it uses
the built-in visit-and-read plan (goto, extract, screenshot).
"""
import base64
import hmac
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "engine"))

import planner  # noqa: E402
from agent import run_task, RUNS  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"
_lock = threading.Lock()
_running = set()

PANEL_USER = os.environ.get("PANEL_USER", "admin")
PANEL_PASSWORD = os.environ.get("PANEL_PASSWORD", "")


def _auth_ok(handler):
    """True when no password is configured, or the request carries the
    matching Basic-Auth credentials. Constant-time comparison."""
    if not PANEL_PASSWORD:
        return True
    header = handler.headers.get("Authorization", "")
    if not header.startswith("Basic "):
        return False
    try:
        decoded = base64.b64decode(header[6:]).decode("utf-8")
    except Exception:
        return False
    user, _, password = decoded.partition(":")
    return hmac.compare_digest(user, PANEL_USER) and hmac.compare_digest(
        password, PANEL_PASSWORD
    )


def _require_auth(handler):
    """Send a 401 login prompt and return False when auth fails."""
    if _auth_ok(handler):
        return True
    body = b"Login required"
    handler.send_response(401)
    handler.send_header("WWW-Authenticate", 'Basic realm="Browser Agent"')
    handler.send_header("Content-Type", "text/plain")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)
    return False


def start_run(payload):
    url = (payload.get("url") or "").strip()
    goal = (payload.get("goal") or "").strip()
    name = (payload.get("name") or "").strip() or (goal[:40] if goal else url)
    steps = None
    if goal:
        steps = planner.plan(goal, url)
    if not steps:
        if not url:
            return None, "url is required when no planner goal is given"
        steps = planner.fallback_plan(url)
    task = {"name": name, "goal": goal, "steps": steps}

    def _run():
        try:
            run_task(task)
        finally:
            with _lock:
                _running.discard(name)

    with _lock:
        _running.add(name)
    threading.Thread(target=_run, daemon=True).start()
    return {"started": True, "name": name, "planner_used": bool(goal and planner.planner_enabled())}, None


class Handler(BaseHTTPRequestHandler):
    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path, ctype):
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not _require_auth(self):
            return
        u = urlparse(self.path)
        if u.path == "/" or u.path == "/index.html":
            return self._file(STATIC / "index.html", "text/html; charset=utf-8")
        if u.path == "/api/status":
            return self._json(
                {
                    "engine": "chrome-cdp (installed Chrome)",
                    "planner": planner.planner_enabled(),
                    "running": sorted(_running),
                }
            )
        if u.path == "/api/runs":
            runs = []
            if RUNS.exists():
                for d in sorted(RUNS.iterdir(), reverse=True):
                    log = d / "log.json"
                    if log.exists():
                        try:
                            r = json.loads(log.read_text())
                            runs.append(
                                {
                                    "run_id": r["run_id"],
                                    "name": r["name"],
                                    "status": r["status"],
                                    "started_at": r.get("started_at"),
                                }
                            )
                        except Exception:
                            pass
            return self._json(runs)
        if u.path.startswith("/api/runs/"):
            run_id = u.path.split("/")[3]
            log = RUNS / run_id / "log.json"
            if log.exists():
                return self._json(json.loads(log.read_text()))
            return self._json({"error": "run not found"}, 404)
        if u.path.startswith("/runs/"):
            parts = u.path.strip("/").split("/")
            if len(parts) == 3:
                f = RUNS / parts[1] / parts[2]
                ctypes = {
                    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                    ".gif": "image/gif", ".webp": "image/webp", ".svg": "image/svg+xml",
                    ".pdf": "application/pdf", ".txt": "text/plain; charset=utf-8",
                    ".json": "application/json", ".mp4": "video/mp4",
                    ".zip": "application/zip",
                }
                if f.exists() and f.suffix.lower() in ctypes:
                    return self._file(f, ctypes[f.suffix.lower()])
            return self._json({"error": "not found"}, 404)
        return self._json({"error": "not found"}, 404)

    def do_POST(self):
        if not _require_auth(self):
            return
        u = urlparse(self.path)
        if u.path == "/api/run":
            length = int(self.headers.get("Content-Length", 0))
            try:
                payload = json.loads(self.rfile.read(length) or b"{}")
            except Exception:
                return self._json({"error": "bad json"}, 400)
            result, err = start_run(payload)
            if err:
                return self._json({"error": err}, 400)
            return self._json(result)
        return self._json({"error": "not found"}, 404)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    print(f"Browser-agent panel on http://localhost:{port}")
    if PANEL_PASSWORD:
        print(f"Panel login on: username '{PANEL_USER}' (password from .env)")
    else:
        print("WARNING: no PANEL_PASSWORD set — panel is open. "
              "Set PANEL_PASSWORD in .env before exposing it anywhere.")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
