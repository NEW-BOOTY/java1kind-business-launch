# Business Launch

Created by Devin B. Royal

Copyright © 2026 Devin B. Royal. All Rights Reserved.

## Proprietary source snapshot

This repository contains proprietary JAVA1KIND™ source code created by Devin B. Royal. Publication of this source does not grant a licence to use, copy, modify, distribute, or create derivative works, except where a separate licence file in this repository expressly grants those rights.

Repository visibility at publication: **public**.

### Included source components

- `.` — source component `business-launch` (109 files)

Runtime state, credentials, private keys, environment files, dependency directories, databases, logs, backups, and generated build caches were excluded from this snapshot.

---

## Project README

# Copyright © Devin B. Royal. All Rights Reserved.
# JAVA1KIND™ Business Launch Program — Local Build
$0 upfront website development • $49/month managed hosting, maintenance & monitoring • 12-month initial agreement ($588 first-year total) • Target: first 5 customers / $245 MRR.
**Status: LOCAL ONLY.** Not deployed. No live Stripe. No Facebook Page created. No emails sent. $0 spent.

## Run it (native — Docker NOT required)
```bash
cd ~/workspace/business-launch
./start.sh            # http://127.0.0.1:8787  (landing at /, admin info at /admin)
```
Or manually: `BL_ADMIN_USER=admin BL_ADMIN_PASSWORD='<10+ chars>' python3 app/server.py`
Tests: `python3 -m unittest discover -s tests -v` and `python3 tests/smoke_test.py`
Factory: `python3 factory/generate.py --template lawn-care --config templates/lawn-care/config.example.json --out /tmp/site --base-url https://example.com`
Monitor: `python3 monitoring/monitor.py https://java1kind.xyz`
Docker is optional and not needed; no Dockerfile is required to run any component (Python 3.12 stdlib only, zero external dependencies).

## Tree
- `site-staging/` — business-launch.html (full §4 page), staged legal pages (noindex DRAFTs), sitemap/robots additions, logo + site.css reference copies. A staged copy — ~/workspace/java1kind-site-v2/ was NOT modified.
- `app/` — core.py (SQLite leads, lifecycle, PBKDF2 auth, tenant isolation, signed/idempotent webhooks, payment-gated activation, dashboard, console email outbox), server.py (stdlib HTTP, rate-limited form endpoint), billing.py (Stripe test-mode wrapper; test product prod_VWHi4A1lDhxfVO / price price_1UVF9IK5IVFDNEg6Hj7zO2XF).
- `templates/` — 10 customer website templates, each with index.html, styles.css, config.example.json.
- `factory/` — generate.py + verified fictional sample output.
- `monitoring/` — monitor.py + status.json from the verified live run.
- `legal/` — 5 DRAFT agreements/policies for owner/legal review.
- `facebook/` — Page setup checklist, launch post (exact directive text), 10+5+5+3+3 posts, 3 video concepts, 30-day calendar (MD+CSV), group research framework, assets/ (cover 1640x924, profile 720x720, 5 promos, SVG cover).
- `emails/` — 12 customer email templates (console mode, merge fields).
- `tests/` — unittest suite (17) + live smoke test (19 checks).
- `reports/` — readiness, security/test, Stripe verification, cost analysis, first-five plan, deployment/rollback, owner actions, raw test outputs.

## Commercial rules baked in
Development fee waived ≠ free service; 12-month term disclosed everywhere the price appears; first payment at launch, only after agreement acceptance; activation impossible before a verified first payment; MRR in the dashboard counts ACTIVE agreements only and collected revenue counts verified webhook payments only.
Copyright © Devin B. Royal. All Rights Reserved.

---

Created by Devin B. Royal

Copyright © 2026 Devin B. Royal. All Rights Reserved.
