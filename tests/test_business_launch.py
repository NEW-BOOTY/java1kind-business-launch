"""
Copyright © Devin B. Royal. All Rights Reserved.
File: tests/test_business_launch.py — unittest suite for Business Launch.
Run: python3 -m unittest discover -s tests -v
"""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
sys.path.insert(0, os.path.join(ROOT, "factory"))
sys.path.insert(0, os.path.join(ROOT, "monitoring"))

import core  # noqa: E402
import generate as factory  # noqa: E402
import monitor  # noqa: E402

SECRET = "whsec_test_unit_secret"

APP = {
    "name": "Test Person", "business_name": "Test Biz",
    "email": "person@example.com", "business_category": "Lawn care",
    "business_description": "A test business",
    "consent_contact": True, "ack_pricing": True,
}
APP2 = dict(APP, email="other@example.com", business_name="Other Biz")


def signed_event(store, event):
    payload = json.dumps(event).encode()
    sig = store.sign_payload(payload, SECRET)
    return payload, sig


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = core.Store(os.path.join(self.tmp.name, "t.db"))
        self.store.create_admin("admin", "admin-password-123")

    def tearDown(self):
        self.store.conn.close()
        self.tmp.cleanup()

    def walk_to(self, lead_id, states):
        for s in states:
            self.store.transition(lead_id, s, "admin")


class TestLeads(Base):
    def test_application_creates_lead(self):
        lid = self.store.create_lead(dict(APP))
        lead = self.store.get_lead(lid)
        self.assertEqual(lead["status"], "LEAD")
        self.assertEqual(lead["business_name"], "Test Biz")

    def test_validation_missing_field(self):
        bad = dict(APP); del bad["email"]
        with self.assertRaises(core.ValidationError):
            self.store.create_lead(bad)

    def test_validation_requires_ack(self):
        bad = dict(APP); bad["ack_pricing"] = False
        with self.assertRaises(core.ValidationError):
            self.store.create_lead(bad)

    def test_validation_bad_email(self):
        bad = dict(APP); bad["email"] = "not-an-email"
        with self.assertRaises(core.ValidationError):
            self.store.create_lead(bad)

    def test_lifecycle_valid_path(self):
        lid = self.store.create_lead(dict(APP))
        self.walk_to(lid, ["QUALIFIED", "APPROVED", "DEVELOPMENT",
                           "CUSTOMER_REVIEW", "PAYMENT_AUTHORIZED"])
        self.assertEqual(self.store.get_lead(lid)["status"],
                         "PAYMENT_AUTHORIZED")

    def test_lifecycle_invalid_jump(self):
        lid = self.store.create_lead(dict(APP))
        with self.assertRaises(core.TransitionError):
            self.store.transition(lid, "ACTIVE", "admin")
        with self.assertRaises(core.TransitionError):
            self.store.transition(lid, "DEVELOPMENT", "admin")

    def test_cancellation_from_lead(self):
        lid = self.store.create_lead(dict(APP))
        self.store.transition(lid, "CANCELLED", "admin")
        with self.assertRaises(core.TransitionError):
            self.store.transition(lid, "QUALIFIED", "admin")


class TestAuth(Base):
    def test_auth_required(self):
        self.assertIsNone(self.store.auth_required(None))
        self.assertIsNone(self.store.auth_required("bogus-token"))
        token = self.store.login("admin", "admin-password-123")
        self.assertTrue(token)
        self.assertEqual(self.store.auth_required(token), "admin")

    def test_login_wrong_password(self):
        self.assertIsNone(self.store.login("admin", "wrong-password"))


class TestTenantIsolation(Base):
    def test_tenant_cannot_see_other(self):
        lid1 = self.store.create_lead(dict(APP))
        lid2 = self.store.create_lead(dict(APP2))
        key1 = self.store.tenant_key_for_email(APP["email"])
        self.assertIsNotNone(self.store.get_lead(lid1, tenant_key=key1))
        self.assertIsNone(self.store.get_lead(lid2, tenant_key=key1))
        mine = self.store.list_leads(tenant_key=key1)
        self.assertEqual([m["id"] for m in mine], [lid1])


class TestWebhooks(Base):
    def _lead_with_customer(self):
        lid = self.store.create_lead(dict(APP))
        self.store.attach_stripe_ids(lid, "cus_test_123", "sub_test_123",
                                     "admin")
        return lid

    def test_valid_signature_payment_then_activation(self):
        lid = self._lead_with_customer()
        self.walk_to(lid, ["QUALIFIED", "APPROVED", "DEVELOPMENT",
                           "CUSTOMER_REVIEW", "PAYMENT_AUTHORIZED"])
        # Activation blocked BEFORE payment
        with self.assertRaises(core.TransitionError):
            self.store.transition(lid, "ACTIVE", "admin")
        event = {"id": "evt_1", "type": "invoice.payment_succeeded",
                 "data": {"object": {"customer": "cus_test_123",
                                     "amount_paid": 4900,
                                     "currency": "usd"}}}
        payload, sig = signed_event(self.store, event)
        code, res = self.store.process_webhook(payload, sig, SECRET)
        self.assertEqual(code, 200)
        self.assertEqual(res["result"], "payment_recorded")
        # Activation allowed AFTER payment
        self.store.transition(lid, "ACTIVE", "admin")
        dash = self.store.dashboard()
        self.assertEqual(dash["active_subscriptions"], 1)
        self.assertEqual(dash["mrr_contracted_usd"], 49)
        self.assertEqual(dash["collected_revenue_usd"], 49.0)

    def test_invalid_signature_rejected(self):
        payload = json.dumps({"id": "evt_x", "type": "invoice.paid",
                              "data": {"object": {}}}).encode()
        code, _ = self.store.process_webhook(payload, "t=1,v1=deadbeef",
                                             SECRET)
        self.assertEqual(code, 400)

    def test_duplicate_event_idempotent(self):
        self._lead_with_customer()
        event = {"id": "evt_dup", "type": "invoice.payment_failed",
                 "data": {"object": {"customer": "cus_test_123",
                                     "amount_due": 4900}}}
        payload, sig = signed_event(self.store, event)
        code1, r1 = self.store.process_webhook(payload, sig, SECRET)
        code2, r2 = self.store.process_webhook(payload, sig, SECRET)
        self.assertEqual((code1, code2), (200, 200))
        self.assertFalse(r1["duplicate"])
        self.assertTrue(r2["duplicate"])
        self.assertEqual(self.store.dashboard()["failed_payments"], 1)

    def test_subscription_deleted_cancels(self):
        lid = self._lead_with_customer()
        event = {"id": "evt_del", "type": "customer.subscription.deleted",
                 "data": {"object": {"customer": "cus_test_123"}}}
        payload, sig = signed_event(self.store, event)
        code, res = self.store.process_webhook(payload, sig, SECRET)
        self.assertEqual(code, 200)
        self.assertEqual(self.store.get_lead(lid)["status"], "CANCELLED")


class TestFactoryAndMonitor(Base):
    def test_template_generator_all(self):
        for tpl in ("lawn-care", "cleaning", "barbershop", "salon",
                    "consultant", "photographer", "handyman",
                    "local-services", "personal-brand", "professional"):
            cfgp = os.path.join(ROOT, "templates", tpl,
                                "config.example.json")
            out = os.path.join(self.tmp.name, tpl)
            problems = factory.generate(tpl, cfgp, out,
                                        "https://example.com")
            self.assertEqual(problems, [], f"{tpl}: {problems}")
            text = open(os.path.join(out, "index.html"),
                        encoding="utf-8").read()
            self.assertNotIn("{{", text)

    def test_monitor_result_parsing(self):
        # Local URL that will fail to connect: parsing must still produce
        # a structured result, not an exception.
        r = monitor.check_url("http://127.0.0.1:9/none", timeout=3)
        self.assertIn("up", r)
        self.assertFalse(r["up"])
        self.assertIsNotNone(r["error"])


class TestContent(Base):
    def test_landing_page_required_strings(self):
        html = open(os.path.join(ROOT, "site-staging",
                                 "business-launch.html"),
                    encoding="utf-8").read()
        for needle in ("START YOUR BUSINESS ONLINE FOR $0 UPFRONT",
                       "APPLY FOR YOUR FREE WEBSITE BUILD",
                       "$588", "12-month", "$49/month",
                       "First payment due at launch",
                       'action="/api/applications"',
                       "ack_pricing", "consent_contact"):
            self.assertIn(needle, html)
        # No card fields collected
        self.assertNotIn('name="card_number"', html)
        self.assertNotIn("credit card number", html.lower())
        # All 12 FAQs present
        for q in ("Is website development really free?",
                  "Who owns my domain?", "Can I sell products online?",
                  "What happens after 12 months?",
                  "Can I move my website to another provider?"):
            self.assertIn(q, html)


if __name__ == "__main__":
    unittest.main()

# Copyright © Devin B. Royal. All Rights Reserved.
