"""
Copyright © Devin B. Royal. All Rights Reserved.
File: monitoring/monitor.py
Purpose: Check customer sites: HTTP availability, HTTPS certificate expiry.
Stdlib only (urllib). Honors HTTPS_PROXY/http_proxy env automatically via
urllib's ProxyHandler; TLS verification uses the default SSL context, which
picks up SSL_CERT_FILE (the egress CA bundle on this VM — see ~/TOOLS.md).
Note: through the TLS-intercepting egress proxy, the certificate observed may
be the proxy's; cert results from this VM are therefore indicative only and
are labelled as such. No uptime percentage is promised or claimed.
Usage: python3 monitoring/monitor.py https://example.com [more urls]
       writes monitoring/status.json (or $BL_STATUS_PATH)
"""
import json
import os
import socket
import ssl
import sys
import time
import urllib.request
import urllib.error
from urllib.parse import urlparse


def check_url(url, timeout=15):
    result = {"url": url, "up": False, "http_status": None,
              "cert_days_left": None, "cert_note": None,
              "error": None, "checked_at": time.time()}
    req = urllib.request.Request(url, headers={"User-Agent": "BLMonitor/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            result["http_status"] = resp.status
            result["up"] = 200 <= resp.status < 400
    except urllib.error.HTTPError as exc:
        result["http_status"] = exc.code
        result["up"] = False
        result["error"] = f"HTTP {exc.code}"
    except Exception as exc:
        result["error"] = str(exc)[:200]
    # Certificate expiry: direct socket where possible (may be proxied).
    host = urlparse(url).hostname
    if url.startswith("https://") and host:
        try:
            ctx = ssl.create_default_context()
            with socket.create_connection((host, 443), timeout=8) as sock:
                with ctx.wrap_socket(sock, server_hostname=host) as tls:
                    cert = tls.getpeercert()
                    import datetime as _dt
                    exp = _dt.datetime.strptime(
                        cert["notAfter"], "%b %d %H:%M:%S %Y %Z")
                    exp = exp.replace(tzinfo=_dt.timezone.utc)
                    days = (exp - _dt.datetime.now(_dt.timezone.utc)).days
                    result["cert_days_left"] = days
                    result["cert_note"] = (
                        "Observed via current network path; if traffic is "
                        "proxied the proxy certificate may be what was seen.")
        except Exception as exc:
            result["cert_note"] = f"cert check unavailable: {str(exc)[:120]}"
    return result


def main(argv):
    urls = argv[1:]
    if not urls:
        print("usage: monitor.py <url> [url...]")
        return 2
    results = [check_url(u) for u in urls]
    out_path = os.environ.get(
        "BL_STATUS_PATH",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "status.json"))
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"generated_at": time.time(), "checks": results}, fh, indent=2)
    for r in results:
        print(f"{r['url']}: up={r['up']} http={r['http_status']} "
              f"cert_days={r['cert_days_left']} err={r['error']}")
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

# Copyright © Devin B. Royal. All Rights Reserved.
