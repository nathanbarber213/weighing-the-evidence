"""Flu vaccine effectiveness pipeline.

Two inputs:
1. sources/seasons.csv: VE estimates by season, kept by hand. Add the CDC's interim estimate
   (usually Feb–Mar) and end-of-season estimate when they come out; set verified=yes once checked.
2. Weekly influenza-like illness (ILI) from CDC FluView, via the Delphi Epidata API (no key needed).
   Gives the current season's activity alongside past seasons.

Outputs (dashboards/flu-vaccine/data/): seasons.csv (with the baseline forecast and its miss)
and ili_weekly.csv.
"""
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import data_dir, record_refresh, source_dir, write_csv  # noqa: E402

NAME = "flu-vaccine"
SEEDS = 4  # the first four rows seed the four-season moving-average forecast


def seasons():
    s = pd.read_csv(source_dir("flu") / "seasons.csv")
    s["partial"] = s.partial.eq("yes")
    s["forecast"] = s.forecast.eq("yes")
    mid = (s.ve_lo + s.ve_hi) / 2
    s["actual"] = np.where(s.forecast, np.nan, s.ve.fillna(mid))
    hist, fc = [], []
    for i, r in s.iterrows():
        if i >= SEEDS and (not np.isnan(r.actual) or r.forecast) and len(hist) >= 4:
            fc.append(round(np.mean(hist[-4:]), 1))
        else:
            fc.append(np.nan)
        if not np.isnan(r.actual):
            hist.append(r.actual)
    s["baseline_forecast"] = fc
    s["miss"] = (s.actual - s.baseline_forecast).round(1)
    return s.iloc[SEEDS:].reset_index(drop=True)


def epiweek_range(start_year: int):
    today = date.today()
    y, w, _ = today.isocalendar()
    return f"{start_year}40-{y}{w:02d}"


def ili():
    url = ("https://api.delphi.cmu.edu/epidata/fluview/?regions=nat&epiweeks="
           + epiweek_range(date.today().year - 6))
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "weighing-the-evidence"}),
                                timeout=60) as r:
        d = json.load(r)
    if d.get("result") != 1:
        raise RuntimeError(f"FluView API: {d.get('message')}")
    df = pd.DataFrame(d["epidata"])[["epiweek", "wili", "num_patients"]]
    df["year"], df["week"] = df.epiweek // 100, df.epiweek % 100
    # flu seasons run from week 40 to week 39 of the next year
    start = np.where(df.week >= 40, df.year, df.year - 1)
    df["season"] = [f"{a}–{str(a + 1)[2:]}" for a in start]
    df["season_week"] = np.where(df.week >= 40, df.week - 39, df.week + 13)
    df["date"] = pd.to_datetime(df.epiweek.astype(str) + "0", format="%G%V%w").dt.date
    return df[["season", "season_week", "epiweek", "date", "wili"]]


def main():
    write_csv(seasons(), NAME, "seasons.csv")
    note = ""
    try:
        write_csv(ili(), NAME, "ili_weekly.csv")
    except Exception as e:  # keep the last good file rather than failing the whole refresh
        note = "Weekly flu activity couldn't be downloaded on this run; showing the last saved data."
        print(f"  ILI fetch failed ({e}); kept previous data")
    record_refresh(NAME, ["CDC US Flu VE Network and published interim estimates (sources/seasons.csv)",
                          "CDC FluView weighted ILI via Delphi Epidata API"], note=note)


if __name__ == "__main__":
    main()
