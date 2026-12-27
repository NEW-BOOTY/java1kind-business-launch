"""
Copyright © Devin B. Royal. All Rights Reserved.
File: app/billing.py
Purpose: Stripe TEST-MODE integration for JAVA1KIND Business Launch.
Wraps the custom.stripe connector helper. Never used for live charges.
Product: JAVA1KIND Business Launch — Starter
Test product: prod_VWHi4A1lDhxfVO  Test price: price_1UVF9IK5IVFDNEg6Hj7zO2XF
($49.00/month recurring, livemode: false — verified 2026-10-27.)
"""
import json
import os
import subprocess

HELPER = os.path.expanduser(
    "~/workspace/custom-connectors/custom.stripe/bin/stripe_api.py")
TEST_PRODUCT_ID = "prod_VWHi4A1lDhxfVO"
TEST_PRICE_ID = "price_1UVF9IK5IVFDNEg6Hj7zO2XF"
PRICE_USD = 49


def stripe_api(method, path, **params):
    args = ["python3", HELPER, method, path]
    for k, v in params.items():
        args.append(f"{k}={v}")
    out = subprocess.run(args, capture_output=True, text=True, timeout=60)
    text = out.stdout.strip()
    try:
        data = json.loads(text)
    except Exception:
        raise RuntimeError(f"stripe helper non-JSON response: {text[:300]}")
    if isinstance(data, dict) and data.get("livemode") is True:
        raise RuntimeError("STOP: livemode object returned by test connector")
    return data


def verify_test_price():
    data = stripe_api("GET", "/v1/prices", limit="50", active="true")
    for item in data.get("data", []):
        if item.get("id") == TEST_PRICE_ID:
            assert item.get("livemode") is False
            assert item.get("unit_amount") == 4900
            assert (item.get("recurring") or {}).get("interval") == "month"
            return item
    raise RuntimeError("Business Launch test price not found")


def checkout_summary():
    """What a Stripe-hosted Checkout session will be configured with in
    production (owner creates the live equivalent in the Dashboard)."""
    return {
        "mode": "subscription",
        "product_test": TEST_PRODUCT_ID,
        "price_test": TEST_PRICE_ID,
        "unit_amount_cents": 4900,
        "currency": "usd",
        "interval": "month",
        "note": "The 12-month minimum term is enforced by the Managed Website "
                "Service Agreement, not by Stripe. Do not charge before the "
                "agreement is accepted. First payment is due at launch.",
    }

# Copyright © Devin B. Royal. All Rights Reserved.
