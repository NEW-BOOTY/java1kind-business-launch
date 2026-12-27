"""
Copyright © Devin B. Royal. All Rights Reserved.
File: tests/smoke_test.py — live local smoke test against app/server.py.
Starts the server on 127.0.0.1:8899 with a throwaway DB, then exercises:
landing GET, health, application submit, admin login, lead review/approve,
activation blocked pre-payment, signed webhook, activation, dashboard.
Prints PASS/FAIL lines; exits non-zero on any failure.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "http://127.0.0.1:8899"
SECRET = "whsec_smoke_secret"
sys.path.insert(0, os.path.join(ROOT, "app"))
import core  # noqa: E402

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f" {extra}" if extra else ""))
    if not cond:
        fails.append(name)


def req(method, path, body=None, headers=None, raw=None):
    data = raw if raw is not None else (
        json.dumps(body).encode() if body is not None else None)
    r = urllib.request.Request(BASE + path, data=data, method=method,
                               headers=headers or {})
    if data and raw is None:
        r.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode() or "{}")
        except Exception:
            return exc.code, {}


def main():
    env = dict(os.environ)
    env.update({"BL_PORT": "8899", "BL_DB": "/tmp/bl_smoke.db",
                "BL_WEBHOOK_SECRET": SECRET,
                "BL_ADMIN_USER": "admin",
                "BL_ADMIN_PASSWORD": "smoke-admin-password"})
    if os.path.exists("/tmp/bl_smoke.db"):
        os.remove("/tmp/bl_smoke.db")
    proc = subprocess.Popen(
        ["python3", os.path.join(ROOT, "app", "server.py")],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for _ in range(50):
            try:
                code, _ = req("GET", "/api/health")
                if code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.2)
        code, body = req("GET", "/api/health")
        check("health endpoint", code == 200 and body.get("ok") is True)

        # Landing page HTML
        r = urllib.request.Request(BASE + "/")
        with urllib.request.urlopen(r, timeout=10) as resp:
            html = resp.read().decode()
        check("landing page served", "START YOUR BUSINESS ONLINE" in html)

        # Unauthorized admin access
        code, _ = req("GET", "/api/admin/leads")
        check("admin leads requires auth (401)", code == 401)

        # Submit application
        app = {"name": "Smoke Tester", "business_name": "Smoke Biz",
               "email": "smoke@example.com", "business_category": "Cleaning",
               "business_description": "Smoke test business",
               "consent_contact": True, "ack_pricing": True,
               "source": "smoke"}
        code, body = req("POST", "/api/applications", app)
        check("application creates lead (201)", code == 201, str(body))
        lead_id = body.get("lead_id")

        # Bad application rejected
        code, _ = req("POST", "/api/applications", {"name": "x"})
        check("invalid application rejected (422)", code == 422)

        # Admin login
        code, body = req("POST", "/api/admin/login",
                         {"username": "admin",
                          "password": "smoke-admin-password"})
        check("admin login", code == 200 and bool(body.get("token")))
        auth = {"Authorization": "Bearer " + body.get("token", "")}

        code, body = req("GET", "/api/admin/leads", headers=auth)
        check("admin lists leads", code == 200 and len(body["leads"]) == 1)

        # Walk lifecycle to PAYMENT_AUTHORIZED
        for status in ("QUALIFIED", "APPROVED", "DEVELOPMENT",
                       "CUSTOMER_REVIEW", "PAYMENT_AUTHORIZED"):
            code, body = req("POST", "/api/admin/transition",
                             {"lead_id": lead_id, "status": status},
                             headers=auth)
            check(f"transition -> {status}", code == 200)

        # Activation blocked before payment
        code, _ = req("POST", "/api/admin/transition",
                      {"lead_id": lead_id, "status": "ACTIVE"}, headers=auth)
        check("activation blocked before payment (422)", code == 422)

        # Attach test Stripe ids directly in DB (test-mode objects verified
        # separately in reports/STRIPE_TEST_VERIFICATION.md)
        store = core.Store("/tmp/bl_smoke.db")
        store.attach_stripe_ids(lead_id, "cus_VWHiaIS56TvcZc",
                                "sub_test_smoke", "smoke")
        store.conn.close()

        # Signed webhook: payment succeeded
        event = {"id": "evt_smoke_1", "type": "invoice.payment_succeeded",
                 "data": {"object": {"customer": "cus_VWHiaIS56TvcZc",
                                     "amount_paid": 4900,
                                     "currency": "usd"}}}
        payload = json.dumps(event).encode()
        sig = core.Store.sign_payload(payload, SECRET)
        code, body = req("POST", "/api/webhooks/stripe", raw=payload,
                         headers={"Stripe-Signature": sig})
        check("signed webhook accepted", code == 200
              and body.get("result") == "payment_recorded", str(body))

        # Duplicate webhook idempotent
        code, body = req("POST", "/api/webhooks/stripe", raw=payload,
                         headers={"Stripe-Signature": sig})
        check("duplicate webhook idempotent", code == 200
              and body.get("duplicate") is True)

        # Invalid signature rejected
        code, _ = req("POST", "/api/webhooks/stripe", raw=payload,
                      headers={"Stripe-Signature": "t=1,v1=bad"})
        check("invalid webhook signature rejected (400)", code == 400)

        # Activation now allowed
        code, body = req("POST", "/api/admin/transition",
                         {"lead_id": lead_id, "status": "ACTIVE"},
                         headers=auth)
        check("activation after payment", code == 200
              and body["lead"]["status"] == "ACTIVE")

        # Dashboard figures
        code, body = req("GET", "/api/admin/dashboard", headers=auth)
        check("dashboard MRR $49 / collected $49",
              code == 200 and body.get("mrr_contracted_usd") == 49
              and body.get("collected_revenue_usd") == 49.0, str(body)[:200])

        # Monitor smoke (local health URL)
        sys.path.insert(0, os.path.join(ROOT, "monitoring"))
        import monitor
        res = monitor.check_url(BASE + "/api/health", timeout=5)
        check("monitor parses local site as up", res["up"] is True
              and res["http_status"] == 200)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
    print(f"\nSMOKE RESULT: {'ALL PASS' if not fails else 'FAILURES: ' + str(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

# Copyright © Devin B. Royal. All Rights Reserved.
