# Copyright © Devin B. Royal. All Rights Reserved.
# Stripe Test-Mode Verification — Business Launch (2026-10-27)
Connector: custom.stripe helper (test-mode key only). **Every object below returned livemode: false.** No live objects were created or modified. The VendorDelta product/price were NOT used.

| Step | Object | ID | Result |
|---|---|---|---|
| Create product | JAVA1KIND Business Launch — Starter | prod_VWHi4A1lDhxfVO | active, livemode:false |
| Create price | $49.00/month recurring (4900 USD, interval month) | price_1UVF9IK5IVFDNEg6Hj7zO2XF | active, livemode:false |
| Create customer | test@example.com "Business Launch Test Customer" | cus_VWHiaIS56TvcZc | livemode:false |
| Attach payment method | pm_card_visa → returned pm id | pm_1UVF9OK5IVFDNEg6PyZm75Es | visa, livemode:false |
| Create subscription | customer + new price, qty 1 | sub_1UVF9TK5IVFDNEg6ODuoC00f | status **active**, livemode:false |
| Cancel subscription | DELETE subscription | sub_1UVF9TK5IVFDNEg6ODuoC00f | status **canceled**, canceled_at present, livemode:false |

Defect found + handled during verification: passing the alias `pm_card_visa` as `default_payment_method` on subscription create returns HTTP 400 resource_missing; the correct value is the payment-method ID returned by the attach call (pm_1UVF9...). Recorded here so the production runbook uses the returned ID.

Webhook behavior (signature HMAC verify, invalid-signature rejection, duplicate-event idempotency, payment-gated activation) is proven locally by the unittest suite + live smoke test — see SECURITY_AND_TEST_REPORT.md. The connector cannot receive real webhooks (no public endpoint in this environment); production webhook registration is an owner action (OWNER_ACTIONS.md).
Copyright © Devin B. Royal. All Rights Reserved.
