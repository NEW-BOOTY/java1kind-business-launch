"""
Copyright © Devin B. Royal. All Rights Reserved.
File: app/core.py
Purpose: JAVA1KIND Business Launch — lead/ops core: SQLite storage, lifecycle,
PBKDF2 admin auth, tenant isolation, validation, audit log, Stripe webhook
verification (HMAC, idempotent), payment-gated activation, console email outbox.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time

COPYRIGHT = "Copyright © Devin B. Royal. All Rights Reserved."

LIFECYCLE = [
    "LEAD", "QUALIFIED", "APPROVED", "DEVELOPMENT", "CUSTOMER_REVIEW",
    "PAYMENT_AUTHORIZED", "ACTIVE", "RENEWAL", "CANCELLED",
]
# Allowed forward transitions; CANCELLED reachable from any non-terminal state.
TRANSITIONS = {
    "LEAD": ["QUALIFIED", "CANCELLED"],
    "QUALIFIED": ["APPROVED", "CANCELLED"],
    "APPROVED": ["DEVELOPMENT", "CANCELLED"],
    "DEVELOPMENT": ["CUSTOMER_REVIEW", "CANCELLED"],
    "CUSTOMER_REVIEW": ["PAYMENT_AUTHORIZED", "DEVELOPMENT", "CANCELLED"],
    "PAYMENT_AUTHORIZED": ["ACTIVE", "CANCELLED"],
    "ACTIVE": ["RENEWAL", "CANCELLED"],
    "RENEWAL": ["ACTIVE", "CANCELLED"],
    "CANCELLED": [],
}

PRICE_MONTHLY_USD = 49
TERM_MONTHS = 12
FIRST_YEAR_TOTAL_USD = 588

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+()\-\s.]{7,25}$")

REQUIRED_FIELDS = ["name", "business_name", "email", "business_category",
                   "business_description"]
OPTIONAL_FIELDS = ["phone", "existing_website", "desired_domain",
                   "required_pages", "features", "branding", "timeline", "source"]
ALL_FIELDS = REQUIRED_FIELDS + OPTIONAL_FIELDS


def _hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return salt.hex() + "$" + dk.hex()


def _check_password(password, stored):
    try:
        salt_hex, dk_hex = stored.split("$", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(),
                                 bytes.fromhex(salt_hex), 200_000)
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


class ValidationError(ValueError):
    pass


class TransitionError(ValueError):
    pass


class Store:
    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._init_schema()

    def _init_schema(self):
        c = self.conn
        c.executescript("""
        CREATE TABLE IF NOT EXISTS admins(
          id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
          password_hash TEXT NOT NULL, created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(
          token_hash TEXT PRIMARY KEY, admin_id INTEGER NOT NULL,
          created_at REAL NOT NULL, expires_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS leads(
          id INTEGER PRIMARY KEY, tenant_key TEXT NOT NULL,
          name TEXT NOT NULL, business_name TEXT NOT NULL, email TEXT NOT NULL,
          phone TEXT, business_category TEXT NOT NULL,
          business_description TEXT NOT NULL, existing_website TEXT,
          desired_domain TEXT, required_pages TEXT, features TEXT,
          branding TEXT, timeline TEXT, source TEXT DEFAULT 'website',
          consent_contact INTEGER NOT NULL DEFAULT 0,
          ack_pricing INTEGER NOT NULL DEFAULT 0,
          status TEXT NOT NULL DEFAULT 'LEAD',
          stripe_customer_id TEXT, stripe_subscription_id TEXT,
          first_payment_at REAL, created_at REAL NOT NULL,
          updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS audit_log(
          id INTEGER PRIMARY KEY, lead_id INTEGER, actor TEXT NOT NULL,
          action TEXT NOT NULL, detail TEXT, created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS webhook_events(
          event_id TEXT PRIMARY KEY, type TEXT NOT NULL,
          processed_at REAL NOT NULL, result TEXT);
        CREATE TABLE IF NOT EXISTS payments(
          id INTEGER PRIMARY KEY, lead_id INTEGER, event_id TEXT,
          kind TEXT NOT NULL, amount_cents INTEGER, currency TEXT,
          created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS tickets(
          id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL,
          subject TEXT NOT NULL, body TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'OPEN', created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS site_checks(
          id INTEGER PRIMARY KEY, lead_id INTEGER, url TEXT NOT NULL,
          up INTEGER, http_status INTEGER, cert_days_left INTEGER,
          checked_at REAL NOT NULL);
        """)
        c.commit()

    # ---------- audit ----------
    def audit(self, actor, action, lead_id=None, detail=None):
        self.conn.execute(
            "INSERT INTO audit_log(lead_id,actor,action,detail,created_at)"
            " VALUES(?,?,?,?,?)",
            (lead_id, actor, action, detail, time.time()))
        self.conn.commit()

    # ---------- admin auth ----------
    def create_admin(self, username, password):
        if len(password) < 10:
            raise ValidationError("admin password must be at least 10 characters")
        self.conn.execute(
            "INSERT INTO admins(username,password_hash,created_at) VALUES(?,?,?)",
            (username, _hash_password(password), time.time()))
        self.conn.commit()
        self.audit(username, "admin_created")
        return username

    def login(self, username, password):
        row = self.conn.execute("SELECT * FROM admins WHERE username=?",
                                (username,)).fetchone()
        if not row or not _check_password(password, row["password_hash"]):
            return None
        token = secrets.token_urlsafe(32)
        self.conn.execute(
            "INSERT INTO sessions(token_hash,admin_id,created_at,expires_at)"
            " VALUES(?,?,?,?)",
            (_token_hash(token), row["id"], time.time(), time.time() + 8 * 3600))
        self.conn.commit()
        self.audit(username, "admin_login")
        return token

    def auth_required(self, token):
        if not token:
            return None
        row = self.conn.execute(
            "SELECT a.username FROM sessions s JOIN admins a ON a.id=s.admin_id"
            " WHERE s.token_hash=? AND s.expires_at>?",
            (_token_hash(token), time.time())).fetchone()
        return row["username"] if row else None

    # ---------- applications / leads ----------
    def validate_application(self, data):
        if not isinstance(data, dict):
            raise ValidationError("application must be a JSON object")
        for f in REQUIRED_FIELDS:
            v = data.get(f)
            if not v or not str(v).strip():
                raise ValidationError(f"missing required field: {f}")
        if not EMAIL_RE.match(str(data["email"]).strip()):
            raise ValidationError("invalid email")
        phone = data.get("phone")
        if phone and not PHONE_RE.match(str(phone).strip()):
            raise ValidationError("invalid phone")
        if data.get("consent_contact") is not True:
            raise ValidationError("consent_contact must be accepted")
        if data.get("ack_pricing") is not True:
            raise ValidationError(
                "ack_pricing must be accepted ($49/month, 12-month, $588 first year)")
        clean = {}
        for f in ALL_FIELDS:
            v = data.get(f)
            clean[f] = str(v).strip()[:2000] if v is not None else None
        clean["email"] = clean["email"].lower()
        return clean

    def create_lead(self, data, actor="public_form"):
        clean = self.validate_application(data)
        tenant_key = hashlib.sha256(clean["email"].encode()).hexdigest()[:16]
        now = time.time()
        cur = self.conn.execute(
            "INSERT INTO leads(tenant_key,name,business_name,email,phone,"
            "business_category,business_description,existing_website,"
            "desired_domain,required_pages,features,branding,timeline,source,"
            "consent_contact,ack_pricing,status,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,1,'LEAD',?,?)",
            (tenant_key, clean["name"], clean["business_name"], clean["email"],
             clean.get("phone"), clean["business_category"],
             clean["business_description"], clean.get("existing_website"),
             clean.get("desired_domain"), clean.get("required_pages"),
             clean.get("features"), clean.get("branding"),
             clean.get("timeline"), clean.get("source") or "website", now, now))
        self.conn.commit()
        lead_id = cur.lastrowid
        self.audit(actor, "lead_created", lead_id, clean["business_name"])
        return lead_id

    def get_lead(self, lead_id, tenant_key=None):
        row = self.conn.execute("SELECT * FROM leads WHERE id=?",
                                (lead_id,)).fetchone()
        if row is None:
            return None
        if tenant_key is not None and row["tenant_key"] != tenant_key:
            return None  # tenant isolation: other tenants see nothing
        return dict(row)

    def list_leads(self, tenant_key=None):
        if tenant_key is not None:
            rows = self.conn.execute(
                "SELECT * FROM leads WHERE tenant_key=? ORDER BY id",
                (tenant_key,)).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM leads ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def tenant_key_for_email(self, email):
        return hashlib.sha256(email.strip().lower().encode()).hexdigest()[:16]

    def transition(self, lead_id, new_status, actor):
        if new_status not in LIFECYCLE:
            raise TransitionError(f"unknown status: {new_status}")
        lead = self.get_lead(lead_id)
        if lead is None:
            raise TransitionError("lead not found")
        cur = lead["status"]
        if new_status not in TRANSITIONS[cur]:
            raise TransitionError(f"invalid transition {cur} -> {new_status}")
        if new_status == "ACTIVE":
            # Activation is gated on a verified first payment.
            if not lead["first_payment_at"]:
                raise TransitionError(
                    "activation blocked: first payment has not succeeded")
            if cur != "PAYMENT_AUTHORIZED" and cur != "RENEWAL":
                raise TransitionError("activation requires PAYMENT_AUTHORIZED")
        self.conn.execute(
            "UPDATE leads SET status=?, updated_at=? WHERE id=?",
            (new_status, time.time(), lead_id))
        self.conn.commit()
        self.audit(actor, f"transition:{cur}->{new_status}", lead_id)
        return self.get_lead(lead_id)

    # ---------- tickets ----------
    def create_ticket(self, lead_id, subject, body):
        if not subject or not body:
            raise ValidationError("ticket subject and body are required")
        cur = self.conn.execute(
            "INSERT INTO tickets(lead_id,subject,body,created_at) VALUES(?,?,?,?)",
            (lead_id, str(subject)[:300], str(body)[:5000], time.time()))
        self.conn.commit()
        self.audit("customer", "ticket_created", lead_id, str(subject)[:120])
        return cur.lastrowid

    def list_tickets(self, lead_id=None):
        if lead_id is None:
            rows = self.conn.execute("SELECT * FROM tickets ORDER BY id").fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM tickets WHERE lead_id=? ORDER BY id",
                (lead_id,)).fetchall()
        return [dict(r) for r in rows]

    # ---------- site checks ----------
    def record_site_check(self, lead_id, url, up, http_status, cert_days_left):
        self.conn.execute(
            "INSERT INTO site_checks(lead_id,url,up,http_status,cert_days_left,"
            "checked_at) VALUES(?,?,?,?,?,?)",
            (lead_id, url, 1 if up else 0, http_status, cert_days_left,
             time.time()))
        self.conn.commit()

    # ---------- Stripe webhooks ----------
    @staticmethod
    def verify_signature(payload_bytes, sig_header, secret, tolerance=300,
                         now=None):
        """Verify a Stripe-Signature header: t=<ts>,v1=<hmac-sha256 hex>."""
        if not sig_header or not secret:
            return False
        parts = {}
        for chunk in sig_header.split(","):
            if "=" in chunk:
                k, v = chunk.split("=", 1)
                parts.setdefault(k.strip(), []).append(v.strip())
        try:
            ts = int(parts["t"][0])
        except Exception:
            return False
        now = now if now is not None else int(time.time())
        if abs(now - ts) > tolerance:
            return False
        signed = str(ts).encode() + b"." + payload_bytes
        expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
        return any(hmac.compare_digest(expected, v) for v in parts.get("v1", []))

    @staticmethod
    def sign_payload(payload_bytes, secret, ts=None):
        ts = ts if ts is not None else int(time.time())
        signed = str(ts).encode() + b"." + payload_bytes
        sig = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
        return f"t={ts},v1={sig}"

    def process_webhook(self, payload_bytes, sig_header, secret):
        """Returns (http_status, dict). Idempotent on event id."""
        if not self.verify_signature(payload_bytes, sig_header, secret):
            return 400, {"error": "invalid signature"}
        try:
            event = json.loads(payload_bytes.decode("utf-8"))
        except Exception:
            return 400, {"error": "invalid json"}
        event_id = event.get("id")
        etype = event.get("type", "")
        if not event_id:
            return 400, {"error": "missing event id"}
        seen = self.conn.execute(
            "SELECT event_id FROM webhook_events WHERE event_id=?",
            (event_id,)).fetchone()
        if seen:
            return 200, {"received": True, "duplicate": True}
        self.conn.execute(
            "INSERT INTO webhook_events(event_id,type,processed_at,result)"
            " VALUES(?,?,?,?)", (event_id, etype, time.time(), "processing"))
        self.conn.commit()
        obj = (event.get("data") or {}).get("object") or {}
        result = "ignored"
        lead_id = None
        # Resolve lead by stripe customer id when present.
        cust = obj.get("customer")
        if cust:
            row = self.conn.execute(
                "SELECT id FROM leads WHERE stripe_customer_id=?",
                (cust,)).fetchone()
            lead_id = row["id"] if row else None
        if etype in ("invoice.payment_succeeded", "invoice.paid",
                     "checkout.session.completed"):
            amount = obj.get("amount_paid") or obj.get("amount_total") or 0
            if lead_id is not None:
                self.conn.execute(
                    "UPDATE leads SET first_payment_at=COALESCE(first_payment_at,?),"
                    " updated_at=? WHERE id=?",
                    (time.time(), time.time(), lead_id))
                # PAYMENT_AUTHORIZED is the state from which payment success
                # is expected; record payment either way, never auto-activate.
                self.conn.commit()
            self.conn.execute(
                "INSERT INTO payments(lead_id,event_id,kind,amount_cents,"
                "currency,created_at) VALUES(?,?,?,?,?,?)",
                (lead_id, event_id, "payment_succeeded", amount,
                 obj.get("currency", "usd"), time.time()))
            result = "payment_recorded"
        elif etype == "invoice.payment_failed":
            self.conn.execute(
                "INSERT INTO payments(lead_id,event_id,kind,amount_cents,"
                "currency,created_at) VALUES(?,?,?,?,?,?)",
                (lead_id, event_id, "payment_failed",
                 obj.get("amount_due") or 0, obj.get("currency", "usd"),
                 time.time()))
            result = "failure_recorded"
        elif etype == "customer.subscription.deleted":
            if lead_id is not None:
                lead = self.get_lead(lead_id)
                if lead and lead["status"] not in ("CANCELLED",):
                    self.conn.execute(
                        "UPDATE leads SET status='CANCELLED', updated_at=?"
                        " WHERE id=?", (time.time(), lead_id))
            result = "subscription_cancelled"
        self.conn.execute(
            "UPDATE webhook_events SET result=? WHERE event_id=?",
            (result, event_id))
        self.conn.commit()
        self.audit("stripe_webhook", f"webhook:{etype}:{result}", lead_id,
                   event_id)
        return 200, {"received": True, "duplicate": False, "result": result}

    def attach_stripe_ids(self, lead_id, customer_id, subscription_id, actor):
        self.conn.execute(
            "UPDATE leads SET stripe_customer_id=?, stripe_subscription_id=?,"
            " updated_at=? WHERE id=?",
            (customer_id, subscription_id, time.time(), lead_id))
        self.conn.commit()
        self.audit(actor, "stripe_ids_attached", lead_id, customer_id)

    # ---------- dashboard ----------
    def dashboard(self):
        leads = self.list_leads()
        by_status = {s: 0 for s in LIFECYCLE}
        for lead in leads:
            by_status[lead["status"]] = by_status.get(lead["status"], 0) + 1
        active = by_status.get("ACTIVE", 0) + by_status.get("RENEWAL", 0)
        # MRR/ARR come only from recorded successful payments for ACTIVE leads:
        # contracted MRR = active subscriptions x $49 (agreement amount).
        mrr_contracted = active * PRICE_MONTHLY_USD
        collected = self.conn.execute(
            "SELECT COALESCE(SUM(amount_cents),0) AS s FROM payments"
            " WHERE kind='payment_succeeded'").fetchone()["s"] / 100.0
        failed = self.conn.execute(
            "SELECT COUNT(*) AS n FROM payments WHERE kind='payment_failed'"
        ).fetchone()["n"]
        total = len(leads)
        cancelled = by_status.get("CANCELLED", 0)
        sources = {}
        for lead in leads:
            sources[lead.get("source") or "website"] = \
                sources.get(lead.get("source") or "website", 0) + 1
        checks = self.conn.execute(
            "SELECT url, up, http_status, checked_at FROM site_checks"
            " ORDER BY checked_at DESC LIMIT 50").fetchall()
        return {
            "total_leads": total,
            "qualified": by_status.get("QUALIFIED", 0),
            "approved": by_status.get("APPROVED", 0),
            "active_subscriptions": active,
            "by_status": by_status,
            "mrr_contracted_usd": mrr_contracted,
            "arr_contracted_usd": mrr_contracted * 12,
            "collected_revenue_usd": collected,
            "failed_payments": failed,
            "open_tickets": len([t for t in self.list_tickets()
                                 if t["status"] == "OPEN"]),
            "cancellation_rate": (cancelled / total) if total else 0.0,
            "sources": sources,
            "recent_site_checks": [dict(r) for r in checks],
            "note": "MRR/ARR are contracted amounts for ACTIVE/RENEWAL leads; "
                    "collected revenue is summed only from verified "
                    "payment_succeeded webhook records.",
        }


# ---------- console email outbox (sends nothing) ----------
def render_email_to_outbox(outbox_dir, template_path, lead, extra=None):
    with open(template_path, encoding="utf-8") as fh:
        body = fh.read()
    values = {
        "{{name}}": lead.get("name", ""),
        "{{business_name}}": lead.get("business_name", ""),
        "{{email}}": lead.get("email", ""),
        "{{status}}": lead.get("status", ""),
    }
    if extra:
        values.update(extra)
    for k, v in values.items():
        body = body.replace(k, str(v))
    os.makedirs(outbox_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d%H%M%S", time.gmtime())
    name = f"{stamp}_{lead.get('id','x')}_{os.path.basename(template_path)}"
    path = os.path.join(outbox_dir, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return path

# Copyright © Devin B. Royal. All Rights Reserved.
