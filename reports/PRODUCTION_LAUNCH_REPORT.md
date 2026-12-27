# Copyright © Devin B. Royal. All Rights Reserved.
# JAVA1KIND™ Business Launch — PRODUCTION LAUNCH REPORT (2026-10-27)
Executed under Devin's explicit in-chat approval of OPTION 2 (deploy live + ops app
behind a new Cloudflare tunnel as the form endpoint). No live Stripe changes, no
Facebook actions, no external emails, $0 spent. Revenue Sentinel untouched
(verified healthy after launch).

## Live URLs (all verified with real fetches, 2026-10-27 ~19:10–19:16 UTC)
- https://java1kind.xyz/business-launch — 200, title "Business Launch — $0 Upfront
  Website Build, $49/Month | JAVA1KIND™" (title match is the real signal: the URL
  previously fell back to the homepage)
- https://www.java1kind.xyz/business-launch — 200, same title
- https://java1kind.xyz/legal/{terms,privacy,service-agreement,acceptable-use,
  cancellation}.html — 308 (Pages pretty-URL) → 200, DRAFT banners present
- https://apply.java1kind.xyz/health — 200 {"ok": true, "service": "business-launch"}
- Spot checks unchanged: / (API Factory title), /privacy, /projects — all 200

## Pages deployment
- Project java1kind-unified-site, NEW deployment id
  df34208d-a12c-4b7e-ae7e-06b6b476398a (production, 2026-10-27T19:10:40Z),
  https://df34208d.java1kind-unified-site.pages.dev
- Route: npx wrangler@3 pages deploy of deploy/staging-site/ (site-v2 copy, never
  edited in place; *.py/__pycache__ stripped) with CLOUDFLARE_ACCOUNT_ID +
  surrogate token per AGENTS.md. Hand-rolled Direct Upload API NOT used.
- Staging changes vs the local build: form action + fetch point at
  https://apply.java1kind.xyz/api/applications; submit handler gains try/catch
  with the fallback message ("could not be sent right now… try again shortly, or
  reach us through the contact section at java1kind.xyz/#contact"); sitemap entry
  added. All $49 / $588 / 12-month disclosures unchanged (grep-verified).

## Tunnel + form endpoint
- NEW tunnel "business-launch", id 87f92036-46ba-4ea3-a75f-6cd76093d19d
  (revenue-sentinel tunnel 982c5d41… was NOT reused or modified)
- Ingress: apply.java1kind.xyz → http://127.0.0.1:8787, catch-all 404
- DNS: CNAME apply → 87f92036-46ba-4ea3-a75f-6cd76093d19d.cfargotunnel.com,
  proxied, ttl=1 (record ac0e3b17e3117c461293b6dac5fd7cf4)
- cloudflared binary: ~/workspace/bin/cloudflared (persists across restarts);
  runs in a mount namespace with the local DNS forwarder + TCP relay (Revenue
  Sentinel pattern), token read from deploy/tunnel-token (mode 600, gitignored)
- Cloudflare API reports the tunnel as "degraded" — the same long-standing state
  as revenue-sentinel on this VM (one edge connection TLS-resets via the relay);
  traffic flows and every public verification below passed.
- Public checks: GET /health 200 JSON; OPTIONS preflight from
  https://java1kind.xyz → 204 with access-control-allow-origin:
  https://java1kind.xyz; preflight from an unlisted origin → 404, no CORS
  headers; unauthenticated GET /api/admin/leads → 401.

## Services (systemd, system bus, Restart=on-failure, enabled)
- business-launch-app.service — ACTIVE. python3 app/server.py on 127.0.0.1:8787,
  EnvironmentFile ~/workspace/business-launch/.env.production (mode 600;
  BL_ADMIN_USER=admin; password generated at launch and stored ONLY there;
  BL_WEBHOOK_SECRET=PENDING_LIVE_STRIPE placeholder).
- business-launch-tunnel.service — ACTIVE (ExecStartPre ensures the shared DNS
  forwarder / TCP relay helpers are running; never restarts them if up).
- Recovery: deploy/run-stack.sh reinstalls the units from deploy/systemd/ and
  starts both services idempotently (use after a runtime restart).
- Limitation: the DNS forwarder / TCP relay helper processes are shared with the
  Revenue Sentinel stack and are supervised by that stack's scripts, not systemd;
  ensure-helpers.sh revives them if absent.

## App changes for production (app/server.py)
- CORS: only /api/applications, only origins https://java1kind.xyz and
  https://www.java1kind.xyz (preflight 204; ACAO echoed on responses). Admin
  routes are never CORS-open and remain Bearer-auth gated.
- GET /health added (alias of /api/health).
- Handlers wrapped: unexpected errors return generic {"error":"internal error"}
  JSON; stack traces go to the service log only.
- Defect found + fixed: rate limiter keyed on TCP peer — behind cloudflared that
  is always 127.0.0.1, so ALL visitors would have shared one 10/min bucket. Now
  keyed on CF-Connecting-IP (app binds localhost; the tunnel is the only
  ingress). Regression-tested.
- Tests: 24/24 PASS (17 original + 7 production HTTP tests in
  tests/test_production_http.py: health, preflight allowed/rejected, POST CORS,
  evil-origin no-grant, per-connecting-IP rate limit 429 on 11th, admin not
  CORS-open + 401). Output in reports/UNITTEST_OUTPUT.txt.
- Defect found + fixed during service setup: systemd runs without $HOME, which
  broke deploy scripts under `set -u`; both scripts now default HOME.

## End-to-end test (live)
- POST https://apply.java1kind.xyz/api/applications (Origin
  https://java1kind.xyz) with a fictional TEST application → 201, lead_id 1,
  ACAO header correct.
- Admin API (login with the production credentials) showed the lead in
  /api/admin/leads (status LEAD) and dashboard total_leads=1, collected $0.00.
- Cleanup: lead row + its audit row deleted directly from the production DB
  (the app has no delete endpoint), its console-mode outbox file removed, and
  removal re-verified via the admin API (0 leads).
- Rate limiting live check: 12 rapid POSTs from this VM all returned 422
  (validation) with no 429 — this VM egresses through a rotating proxy pool, so
  CF-Connecting-IP varied and no single bucket filled; the limiter itself is
  proven by the per-IP unit test (10 accepted, 11th = 429). Single-vantage
  caveat, stated honestly.
- urllib-from-this-VM intermittently gets RemoteDisconnected via the egress
  proxy on isolated attempts (observed in monitor + one E2E script attempt);
  curl and repeat runs succeed consistently. Environment artifact, not an app
  or tunnel failure. Cert expiry remains unverifiable from this VM (proxy TLS
  interception) — cert_days=None in monitor output.

## Rollback
Redeploy the previous known-good content: deployment 8e53e647-afdb-4f55-91d3-
43e654bfba73 — re-run `npx wrangler@3 pages deploy` from an UNMODIFIED copy of
~/workspace/java1kind-site-v2/ (same env route as the launch), or roll back to
that deployment in the Cloudflare Pages dashboard. To retire the form endpoint:
`systemctl disable --now business-launch-app business-launch-tunnel`, delete the
apply CNAME, and delete tunnel 87f92036-46ba-4ea3-a75f-6cd76093d19d.

## Remaining gates (NOT covered by this launch's approval — unchanged)
1. Legal review — the five legal pages are live but marked DRAFT — PENDING
   LEGAL REVIEW — NOT YET IN EFFECT; counsel sign-off still required before
   they are represented as in force.
2. Live Stripe — Dashboard work only (create the live product/price mirroring
   test prod_VWHi4A1lDhxfVO / price_1UVF9IK5IVFDNEg6Hj7zO2XF, configure the
   billing portal, register the production webhook and replace
   BL_WEBHOOK_SECRET=PENDING_LIVE_STRIPE in .env.production, then restart
   business-launch-app.service). Until then no customer can be charged and no
   activation can occur — by design.
3. Facebook — Page creation is manual (connector not connected, creation
   unsupported); use facebook/PAGE_SETUP_CHECKLIST.md. Publishing the launch
   post/calendar still needs separate owner approval.
4. Email provider — templates remain console-mode (outbox files); no email is
   sent until a provider is approved and wired.

Collected revenue: $0. Real customers: 0 (the single E2E lead was a marked
test and was removed). Git: all launch files staged (109), no commit (no git
identity configured, none invented); .env.production, tunnel token, and the
deploy staging copy are gitignored — zero secret leaks in the staged tree.
Copyright © Devin B. Royal. All Rights Reserved.
