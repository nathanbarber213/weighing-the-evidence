#!/usr/bin/env bash
# ETF pipeline: download prices (Yahoo Finance) and demand data (FRED, EIA), refit the models,
# and write the dashboard's CSVs to dashboards/etf/data/.
# Needs FRED_API_KEY and EIA_API_KEY in the environment. Takes about 2-3 minutes.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HERE/../../dashboards/etf/data"
cd "$HERE"
mkdir -p data out dash "$OUT"
python3 fetch.py
python3 pipeline.py data out
python3 demand.py
python3 fred_demand.py
python3 trade_guides.py
python3 build_dash.py
for f in vol_scores vol_live vol_hist drivers_latest drivers_hist demand_sens demand_lead demand_baskets \
         fred_summary trade_now trade_limits trade_stops; do
  cp "dash/$f.csv" "$OUT/$f.csv"
done
python3 - <<'PY'
import sys, pandas as pd
sys.path.insert(0, "..")
from common import record_refresh
n = pd.read_csv("dash/trade_now.csv")
record_refresh("etf", ["Yahoo Finance daily prices", "FRED (first-published values via ALFRED)", "EIA retail electricity sales"],
               latest_close=str(n.date.max()), tickers=len(n))
print("latest close date:", n.date.max(), "| tickers:", len(n))
PY
