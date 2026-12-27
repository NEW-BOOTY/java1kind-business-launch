#!/bin/sh
# Copyright © Devin B. Royal. All Rights Reserved.
# JAVA1KIND Business Launch — native local start (no Docker required).
set -e
cd "$(dirname "$0")"
mkdir -p data outbox
BL_PORT="${BL_PORT:-8787}" exec python3 app/server.py
# Copyright © Devin B. Royal. All Rights Reserved.
