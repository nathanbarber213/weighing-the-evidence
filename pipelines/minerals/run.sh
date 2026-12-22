#!/usr/bin/env bash
# Raw Materials of New Energy: download the raw files, then build the dashboard's CSVs.
set -euo pipefail
export PYTHONUNBUFFERED=1
HERE="$(cd "$(dirname "$0")" && pwd)"
python "$HERE/fetch.py"
python "$HERE/fetch_images.py" || echo "image download failed; keeping existing images"
if [ -f "$HERE/pipeline.py" ]; then python "$HERE/pipeline.py"; else mkdir -p "$HERE/../../dashboards/minerals/data"; date -u > "$HERE/../../dashboards/minerals/data/.fetched"; fi
