# Copyright © Devin B. Royal. All Rights Reserved.
# Owner Actions — Exact Production Launch Checklist
Nothing below was done by this build. In order:
1. **Legal review:** Have counsel review legal/*.md (Terms, Privacy, Service Agreement, AUP, Cancellation) — all are DRAFT. Confirm: 12-month term enforceability, cancellation/early-termination amounts, domain/migration terms, privacy retention/subprocessors.
2. **Live Stripe (Dashboard, manual):** In the LIVE Stripe account, create product "JAVA1KIND Business Launch — Starter" + $49/month recurring price (mirror of test prod_VWHi4A1lDhxfVO / price_1UVF9IK5IVFDNEg6Hj7zO2XF). Configure the Customer Billing Portal. Create a Checkout link/session flow that is only sent AFTER agreement acceptance. Register the production webhook endpoint and store its signing secret in the ops app env (BL_WEBHOOK_SECRET). Confirm statement descriptor.
3. **Form endpoint decision:** Approve where the production application form posts (ops app hosting/tunnel vs approved form service) before deploy — see DEPLOYMENT_AND_ROLLBACK.md step 5.
4. **Approve the production deploy** of business-launch.html + legal pages (exact wrangler route in DEPLOYMENT_AND_ROLLBACK.md).
5. **Facebook:** Connect Meta if Muse access is desired, and/or create the Page manually per facebook/PAGE_SETUP_CHECKLIST.md (name: JAVA1KIND™ Business Launch; CTA Learn More → https://java1kind.xyz/business-launch; upload cover/profile assets). Return the Page URL for verification.
6. **Approve publishing:** Approve LAUNCH_POST.md and the 30-day calendar before any post is published; approve the group candidate list (after rules checks) before any group activity.
7. **Email:** Select/approve an email provider before any customer email is sent (templates are console-mode drafts).
8. **Admin account:** Set BL_ADMIN_USER / BL_ADMIN_PASSWORD (10+ chars) in the ops environment before first real use; the smoke-test credentials were throwaway and exist only in a deleted temp DB.
Copyright © Devin B. Royal. All Rights Reserved.
