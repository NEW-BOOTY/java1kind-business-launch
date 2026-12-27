# Copyright © Devin B. Royal. All Rights Reserved.
# Deployment & Rollback Plan — STAGED ONLY, NOT EXECUTED
Production deploy requires explicit owner approval (OWNER_ACTIONS.md). Nothing in this document has been run against production.

## Deploy route (proven 2026-10-24/27 for java1kind.xyz)
1. Assemble a deploy staging dir: copy of ~/workspace/java1kind-site-v2/ **plus** site-staging/business-launch.html at the site root as business-launch.html (path /business-launch) and legal/*.html under legal/ — strip any *.py/__pycache__ from the staging copy.
2. Add the sitemap entry from site-staging/SITEMAP_ROBOTS_ADDITIONS.md.
3. Deploy with wrangler (NOT the hand-rolled Direct Upload API — it returns success but serves 500):
   `CLOUDFLARE_ACCOUNT_ID=6fc16864377491da6e248d6c19c681ff npx wrangler@3 pages deploy <staging-dir> --project-name java1kind-unified-site`
   with CLOUDFLARE_API_TOKEN set to the custom.cloudflare surrogate (account ID env var is required or wrangler fails with API 9106 on /memberships).
4. Post-deploy verification: GET https://java1kind.xyz/business-launch returns the Business Launch page (title check — today it falls back to the homepage, so a title match is the real signal), legal pages 200, HTTPS valid, existing homepage/projects/privacy unchanged (spot-check 3 URLs).
5. The application form's production endpoint is a separate owner decision: the local app binds localhost; production options are (a) run the ops app on an approved host/tunnel, or (b) form posts collected via an approved form endpoint. Do not deploy the form pointing at a non-existent endpoint.

## Rollback
Redeploy the previous known-good production deployment: deployment id **8e53e647** (2026-10-27, java1kind-unified-site) — i.e., re-run the wrangler deploy from the unmodified site-v2 copy, or use the Cloudflare Pages dashboard rollback to that deployment. Rollback restores the current site exactly (no business-launch page). No DNS changes are involved in either direction.
Copyright © Devin B. Royal. All Rights Reserved.
