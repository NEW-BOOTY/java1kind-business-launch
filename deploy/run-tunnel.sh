#!/usr/bin/env bash
# Business Launch cloudflared runner (Revenue Sentinel pattern):
# cloudflared cannot use the egress proxy directly, so it runs in a mount
# namespace whose resolv.conf points at the local DNS forwarder
# (127.0.0.1:53), and the TCP relay pipes edge :7844 through the proxy.
# Token is read from a 600-perm file and never printed.
# Copyright © Devin B. Royal. All Rights Reserved.
set -euo pipefail
HOME="${HOME:-/home/hatch}"  # systemd services run without HOME
TOKEN_FILE="$HOME/workspace/business-launch/deploy/tunnel-token"
CF_BIN="$HOME/workspace/bin/cloudflared"
[ -s "$TOKEN_FILE" ] || { echo "tunnel token file missing: $TOKEN_FILE"; exit 1; }
[ -x "$CF_BIN" ] || { echo "cloudflared missing: $CF_BIN"; exit 1; }
printf 'nameserver 127.0.0.1\n' > /tmp/resolv-fwd.conf
exec unshare --mount bash -c \
  'mount --bind /tmp/resolv-fwd.conf /etc/resolv.conf && exec "$0" tunnel --no-autoupdate --protocol http2 run --token "$(cat "$1")"' \
  "$CF_BIN" "$TOKEN_FILE"
# Copyright © Devin B. Royal. All Rights Reserved.
