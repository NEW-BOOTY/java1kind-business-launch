"""
Copyright © Devin B. Royal. All Rights Reserved.
File: tests/test_production_http.py — HTTP-level tests for the production
form service: public health endpoint, CORS locked to the java1kind.xyz
origins on /api/applications only, admin routes never CORS-open.
Run: python3 -m unittest discover -s tests -v
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOOD_ORIGIN = "https://java1kind.xyz"
GOOD_ORIGIN_WWW = "https://www.java1kind.xyz"
EVIL_ORIGIN = "https://evil.example.com"

APP = {
    "name": "HTTP Test", "business_name": "HTTP Test Biz",
    "email": "http@example.com", "business_category": "Consulting",
    "business_description": "http-level test",
    "consent_contact": True, "ack_pricing": True,
}


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def req(port, method, path, body=None, headers=None):
    url = "http://127.0.0.1:%d%s" % (port, path)
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        r.add_header(k, v)
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, dict(resp.headers), resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode()


class TestProductionHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.port = free_port()
        env = dict(os.environ)
        env["BL_PORT"] = str(cls.port)
        env["BL_DB"] = os.path.join(cls.tmp.name, "prod.db")
        env["BL_ADMIN_USER"] = "admin"
        env["BL_ADMIN_PASSWORD"] = "test-admin-password-123"
        cls.proc = subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "app", "server.py")],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                code, _, _ = req(cls.port, "GET", "/health")
                if code == 200:
                    return
            except Exception:
                pass
            time.sleep(0.3)
        raise RuntimeError("server did not start")

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        try:
            cls.proc.wait(timeout=5)
        except Exception:
            cls.proc.kill()
        cls.tmp.cleanup()

    def test_health_public(self):
        for path in ("/health", "/api/health"):
            code, headers, body = req(self.port, "GET", path)
            self.assertEqual(code, 200, path)
            self.assertTrue(json.loads(body)["ok"], path)

    def test_preflight_allowed_origins(self):
        for origin in (GOOD_ORIGIN, GOOD_ORIGIN_WWW):
            code, headers, _ = req(
                self.port, "OPTIONS", "/api/applications",
                headers={"Origin": origin,
                         "Access-Control-Request-Method": "POST",
                         "Access-Control-Request-Headers": "Content-Type"})
            self.assertEqual(code, 204, origin)
            self.assertEqual(headers.get("Access-Control-Allow-Origin"),
                             origin)

    def test_preflight_rejected_origin(self):
        code, headers, _ = req(
            self.port, "OPTIONS", "/api/applications",
            headers={"Origin": EVIL_ORIGIN,
                     "Access-Control-Request-Method": "POST"})
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_post_application_cors_header(self):
        code, headers, body = req(self.port, "POST", "/api/applications",
                                  body=APP, headers={"Origin": GOOD_ORIGIN})
        self.assertEqual(code, 201)
        self.assertTrue(json.loads(body)["ok"])
        self.assertEqual(headers.get("Access-Control-Allow-Origin"),
                         GOOD_ORIGIN)

    def test_post_application_evil_origin_no_cors(self):
        code, headers, _ = req(self.port, "POST", "/api/applications",
                               body=dict(APP, email="evil@example.com"),
                               headers={"Origin": EVIL_ORIGIN})
        # Request itself is server-side accepted, but no CORS grant.
        self.assertEqual(code, 201)
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_rate_limit_per_connecting_ip(self):
        # 11 posts from one CF-Connecting-IP: 10 accepted, 11th limited.
        codes = []
        for i in range(11):
            code, _, _ = req(
                self.port, "POST", "/api/applications",
                body=dict(APP, email="rl%d@example.com" % i),
                headers={"CF-Connecting-IP": "203.0.113.7"})
            codes.append(code)
        self.assertEqual(codes[:10], [201] * 10)
        self.assertEqual(codes[10], 429)
        # A different connecting IP has its own bucket.
        code, _, _ = req(self.port, "POST", "/api/applications",
                         body=dict(APP, email="rl-other@example.com"),
                         headers={"CF-Connecting-IP": "203.0.113.8"})
        self.assertEqual(code, 201)

    def test_admin_not_cors_open_and_auth_gated(self):
        code, headers, _ = req(self.port, "GET", "/api/admin/leads",
                               headers={"Origin": GOOD_ORIGIN})
        self.assertEqual(code, 401)
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        code, headers, _ = req(
            self.port, "OPTIONS", "/api/admin/leads",
            headers={"Origin": GOOD_ORIGIN,
                     "Access-Control-Request-Method": "GET"})
        self.assertNotIn("Access-Control-Allow-Origin", headers)


if __name__ == "__main__":
    unittest.main()

# Copyright © Devin B. Royal. All Rights Reserved.
