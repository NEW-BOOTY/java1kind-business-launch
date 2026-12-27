# Copyright © Devin B. Royal. All Rights Reserved.
# Security & Test Report — Business Launch local build (2026-10-27)

## Tests actually run
- **unittest: 17 tests, 17 PASS, 0 FAIL** (`python3 -m unittest discover -s tests -v`; full output: reports/UNITTEST_OUTPUT.txt). Covers: application creates lead; validation (missing field, bad email, missing pricing acknowledgment); lifecycle valid path + invalid jumps; cancellation terminality; admin auth required + wrong password; tenant isolation (cross-tenant lead invisible); webhook valid signature → payment recorded → activation allowed; activation blocked before payment; invalid signature rejected (400); duplicate event idempotent (single failed-payment record); subscription-deleted → lead CANCELLED; all 10 template generations pass factory checks with no unreplaced placeholders; monitor failure parsing; landing-page required strings, no card fields, FAQ presence.
- **Live local smoke test: 19/19 PASS** (reports/SMOKE_TEST_OUTPUT.txt): real HTTP server on 127.0.0.1:8899, application submit → admin login → lifecycle walk → activation blocked (422) → signed webhook → duplicate webhook → bad signature (400) → activation → dashboard MRR $49 / collected $49.00 → monitor parses local site as up.
- **Stripe test-mode lifecycle: PASS** (STRIPE_TEST_VERIFICATION.md) — product/price/customer/PM/subscription active→canceled, livemode:false throughout.
- **Monitor live run:** java1kind.xyz + www both HTTP 200 / up=true. Certificate expiry could NOT be verified from this VM (egress proxy intercepts raw TLS — `WRONG_VERSION_NUMBER`); reported honestly as unavailable, consistent with prior Revenue Sentinel findings. No uptime percentage is claimed anywhere.

## Defect found and fixed during this build
Shared SQLite connection crashed the threaded HTTP server on first POST (sqlite same-thread error → connection closed without response). Fixed: `check_same_thread=False` + a server-level RLock serializing store access. Full suite + smoke re-run green after the fix.

## Security controls implemented
PBKDF2-HMAC-SHA256 password hashing (200k iterations, per-admin salt); session tokens stored only as SHA-256 hashes with 8-hour expiry; admin endpoints return 401 without a valid token; input validation on all application fields incl. mandatory consent + pricing acknowledgment; per-IP sliding-window rate limit (10/min) on the public application endpoint; tenant isolation by hashed tenant key; Stripe webhook HMAC signature verification with timestamp tolerance + event-id dedupe (idempotency); activation hard-gated on a verified first-payment record; audit log for admin creation/login, lead creation, transitions, webhook processing, tickets; no raw card data anywhere (form has no card fields; production payments are Stripe-hosted); no secrets in the tree (grep-audited); legal pages staged `noindex` + marked DRAFT; security headers (X-Content-Type-Options) on responses.

## Known limitations (not hidden)
Local server binds 127.0.0.1 only and is a launch-operations tool, not a hardened public deployment; production form handling needs a reviewed hosting decision (OWNER_ACTIONS.md). Email is console-mode (outbox files) — nothing is sent. Rate limiter is in-memory/single-process.
Copyright © Devin B. Royal. All Rights Reserved.
