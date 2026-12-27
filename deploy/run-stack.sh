#!/usr/bin/env bash
# Restore/start the full Business Launch production stack on this VM.
# Idempotent. Use after a runtime restart if the systemd units are gone:
# this reinstalls them from deploy/systemd/ and starts both services.
#   App:    systemd business-launch-app.service    (127.0.0.1:8787)
#   Tunnel: systemd business-launch-tunnel.service (apply.java1kind.xyz)
# Verify: curl -s https://apply.java1kind.xyz/health
# Copyright © Devin B. Royal. All Rights Reserved.
set -eu
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
chmod +x deploy/run-tunnel.sh deploy/ensure-helpers.sh
cp deploy/systemd/business-launch-app.service /etc/systemd/system/
cp deploy/systemd/business-launch-tunnel.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now business-launch-app.service
systemctl enable --now business-launch-tunnel.service
for i in 1 2 3 4 5 6; do
  sleep 5
  if curl -sf --max-time 15 https://apply.java1kind.xyz/health > /dev/null 2>&1; then
    curl -s --max-time 15 https://apply.java1kind.xyz/health
    echo " <- https://apply.java1kind.xyz is LIVE"
    exit 0
  fi
done
echo "public check failed; inspect: systemctl status business-launch-app business-launch-tunnel"
exit 1
# Copyright © Devin B. Royal. All Rights Reserved.
