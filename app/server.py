"""
Copyright © Devin B. Royal. All Rights Reserved.
File: app/server.py
Purpose: Local HTTP server for JAVA1KIND Business Launch (stdlib only).
Endpoints:
  GET  /                     -> staged landing page
  POST /api/applications     -> create lead (rate-limited, validated)
  POST /api/admin/login      -> admin session token
  GET  /api/admin/leads      -> admin only
  POST /api/admin/transition -> admin only {lead_id, status}
  GET  /api/admin/dashboard  -> admin only (JSON ops dashboard)
  GET  /admin                -> admin dashboard HTML
  POST /api/webhooks/stripe  -> signed Stripe webhook (idempotent)
  GET  /api/health           -> {ok:true}
  GET  /health               -> {ok:true} (public tunnel health check)
  OPTIONS /api/applications  -> CORS preflight (java1kind.xyz origins only)
Production CORS: only POST /api/applications is CORS-open, and only to
https://java1kind.xyz and https://www.java1kind.xyz. Admin routes are
never CORS-open and remain auth-gated. Errors return generic JSON —
no stack traces are sent to clients.
Run: python3 app/server.py  (env: BL_PORT=8787 BL_DB=... BL_WEBHOOK_SECRET=...
      BL_ADMIN_USER / BL_ADMIN_PASSWORD create the first admin if set)
"""
import json
import os
import threading
import sys
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import Store, ValidationError, TransitionError  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("BL_DB", os.path.join(ROOT, "data", "business_launch.db"))
PORT = int(os.environ.get("BL_PORT", "8787"))
WEBHOOK_SECRET = os.environ.get("BL_WEBHOOK_SECRET", "whsec_local_test_secret")
STAGING = os.path.join(ROOT, "site-staging")

os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
STORE = Store(DB_PATH)
STORE_LOCK = threading.RLock()

# Simple in-memory sliding-window rate limiter for the public form.
_HITS = defaultdict(deque)
RATE_LIMIT = 10          # requests
RATE_WINDOW = 60.0       # seconds

# CORS: the public application form is called cross-origin from the
# marketing site. Only these origins, only for /api/applications.
ALLOWED_ORIGINS = ("https://java1kind.xyz", "https://www.java1kind.xyz")
CORS_PATH = "/api/applications"


def rate_ok(ip):
    now = time.time()
    q = _HITS[ip]
    while q and now - q[0] > RATE_WINDOW:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        return False
    q.append(now)
    return True


def bootstrap_admin():
    user = os.environ.get("BL_ADMIN_USER")
    pw = os.environ.get("BL_ADMIN_PASSWORD")
    if user and pw:
        try:
            STORE.create_admin(user, pw)
        except Exception:
            pass  # already exists


class Handler(BaseHTTPRequestHandler):
    server_version = "BusinessLaunch/1.0"

    def log_message(self, fmt, *args):  # quieter logs
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # ---------- helpers ----------
    def _cors_origin(self):
        """Return the request Origin iff CORS is allowed for this path."""
        path = self.path.split("?")[0]
        origin = self.headers.get("Origin", "")
        if path == CORS_PATH and origin in ALLOWED_ORIGINS:
            return origin
        return None

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        origin = self._cors_origin()
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        # CORS preflight: only the public form path, only allowed origins.
        path = self.path.split("?")[0]
        origin = self.headers.get("Origin", "")
        if path == CORS_PATH and origin in ALLOWED_ORIGINS:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Max-Age", "86400")
            self.send_header("Vary", "Origin")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        return self._json(404, {"error": "not found"})

    def _html(self, code, text):
        body = text.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length else b""

    def _admin_user(self):
        auth = self.headers.get("Authorization", "")
        token = auth[7:] if auth.startswith("Bearer ") else None
        return STORE.auth_required(token)

    # ---------- routes ----------
    def do_GET(self):
        try:
            with STORE_LOCK:
                return self._do_GET()
        except Exception:  # never leak a stack trace to clients
            sys.stderr.write("GET %s failed\n" % self.path)
            import traceback
            traceback.print_exc()
            try:
                return self._json(500, {"error": "internal error"})
            except Exception:
                pass

    def _do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/api/health", "/health"):
            return self._json(200, {"ok": True, "service": "business-launch"})
        if path in ("/", "/business-launch"):
            p = os.path.join(STAGING, "business-launch.html")
            if os.path.exists(p):
                with open(p, encoding="utf-8") as fh:
                    return self._html(200, fh.read())
            return self._html(404, "landing page not staged")
        if path == "/admin":
            return self._html(200, ADMIN_HTML)
        if path == "/api/admin/leads":
            if not self._admin_user():
                return self._json(401, {"error": "admin authentication required"})
            return self._json(200, {"leads": STORE.list_leads()})
        if path == "/api/admin/dashboard":
            if not self._admin_user():
                return self._json(401, {"error": "admin authentication required"})
            return self._json(200, STORE.dashboard())
        return self._json(404, {"error": "not found"})

    def do_POST(self):
        try:
            with STORE_LOCK:
                return self._do_POST()
        except Exception:  # never leak a stack trace to clients
            sys.stderr.write("POST %s failed\n" % self.path)
            import traceback
            traceback.print_exc()
            try:
                return self._json(500, {"error": "internal error"})
            except Exception:
                pass

    def _do_POST(self):
        path = self.path.split("?")[0]
        if path == "/api/applications":
            # Behind cloudflared every TCP peer is 127.0.0.1; the real
            # client IP is in CF-Connecting-IP (set by Cloudflare, and the
            # app binds localhost so the tunnel is the only ingress).
            ip = (self.headers.get("CF-Connecting-IP")
                  or self.client_address[0])
            if not rate_ok(ip):
                return self._json(429, {"error": "rate limit exceeded"})
            try:
                data = json.loads(self._body().decode("utf-8") or "{}")
            except Exception:
                return self._json(400, {"error": "invalid json"})
            try:
                lead_id = STORE.create_lead(data)
            except ValidationError as exc:
                return self._json(422, {"error": str(exc)})
            # Console-mode confirmation email (renders to outbox, sends nothing)
            try:
                import core as core_mod
                tpl = os.path.join(ROOT, "emails", "01_application_received.txt")
                if os.path.exists(tpl):
                    lead = STORE.get_lead(lead_id)
                    core_mod.render_email_to_outbox(
                        os.path.join(ROOT, "outbox"), tpl, lead)
            except Exception:
                pass
            return self._json(201, {"ok": True, "lead_id": lead_id,
                                    "status": "LEAD"})
        if path == "/api/admin/login":
            try:
                data = json.loads(self._body().decode("utf-8") or "{}")
            except Exception:
                return self._json(400, {"error": "invalid json"})
            token = STORE.login(str(data.get("username", "")),
                                str(data.get("password", "")))
            if not token:
                return self._json(401, {"error": "invalid credentials"})
            return self._json(200, {"token": token})
        if path == "/api/admin/transition":
            user = self._admin_user()
            if not user:
                return self._json(401, {"error": "admin authentication required"})
            try:
                data = json.loads(self._body().decode("utf-8") or "{}")
                lead = STORE.transition(int(data["lead_id"]),
                                        str(data["status"]), user)
            except (ValidationError, TransitionError, KeyError, ValueError) as exc:
                return self._json(422, {"error": str(exc)})
            return self._json(200, {"ok": True, "lead": lead})
        if path == "/api/webhooks/stripe":
            payload = self._body()
            sig = self.headers.get("Stripe-Signature", "")
            code, result = STORE.process_webhook(payload, sig, WEBHOOK_SECRET)
            return self._json(code, result)
        return self._json(404, {"error": "not found"})


ADMIN_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Business Launch — Admin Dashboard (local)</title>
<meta name="robots" content="noindex,nofollow">
<style>body{font-family:system-ui,sans-serif;margin:2rem;max-width:60rem}
table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:.3rem .6rem}
</style></head><body>
<h1>JAVA1KIND™ Business Launch — Admin (local only)</h1>
<p>Log in via <code>POST /api/admin/login</code>, then load
<code>/api/admin/dashboard</code> and <code>/api/admin/leads</code> with the
Bearer token. Financial figures come only from verified webhook payment
records and ACTIVE agreements — never projections.</p>
<p id="out">Not loaded. Use the JSON endpoints with your token.</p>
</body></html>
<!-- Copyright © Devin B. Royal. All Rights Reserved. -->"""


def main():
    bootstrap_admin()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Business Launch local server on http://127.0.0.1:{PORT} "
          f"(db={DB_PATH})")
    srv.serve_forever()


if __name__ == "__main__":
    main()

# Copyright © Devin B. Royal. All Rights Reserved.
