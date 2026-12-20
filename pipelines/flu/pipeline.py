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
from datetime import date, timedelta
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


def mmwr_week_start(year: int, week: int) -> date:
    """Sunday that starts MMWR week `week` of `year` (week 1 is the week containing January 4)."""
    jan4 = date(year, 1, 4)
    week1 = jan4 - timedelta(days=(jan4.weekday() + 1) % 7)
    return week1 + timedelta(weeks=week - 1)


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
    # CDC epiweeks are MMWR weeks (Sunday start; some years have a week 53), not ISO weeks
    df["date"] = [mmwr_week_start(y, w) for y, w in zip(df.year, df.week)]
    # flu seasons run from MMWR week 40 to week 39 of the next year
    start = np.where(df.week >= 40, df.year, df.year - 1)
    df["season"] = [f"{a}–{str(a + 1)[2:]}" for a in start]
    df["season_week"] = [(d - mmwr_week_start(a, 40)).days // 7 + 1 for d, a in zip(df.date, start)]
    return df[["season", "season_week", "epiweek", "date", "wili"]]


def main():
    write_csv(seasons(), NAME, "seasons.csv")
    write_csv(pd.read_csv(source_dir("flu") / "evidence.csv"), NAME, "evidence.csv")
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
