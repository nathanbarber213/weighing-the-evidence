#!/usr/bin/env bash
# Energy policy dashboard: download EIA and Census series (raw/), then build the dashboard CSVs.
set -euo pipefail
export PYTHONUNBUFFERED=1
cd "$(dirname "$0")"
python fetch.py
python build.py
