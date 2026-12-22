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
    # Estimate for the upcoming season, reproducible from the rows above: the central value is the
    # four-season average (the rule with the smallest past error in a backtest of simple rules), and
    # the range is that average plus the 10th and 90th percentiles of its own past misses.
    misses = s.miss.dropna()
    lo_q, hi_q = misses.quantile([0.1, 0.9])
    up = s.forecast
    s.loc[up, "ve"] = s.loc[up, "baseline_forecast"]
    s.loc[up, "ve_lo"] = (s.loc[up, "baseline_forecast"] + lo_q).round(0)
    s.loc[up, "ve_hi"] = (s.loc[up, "baseline_forecast"] + hi_q).round(0)
    s.attrs["estimate"] = {"n_misses": int(len(misses)), "mae": round(float(misses.abs().mean()), 1),
                           "q10": round(float(lo_q), 1), "q90": round(float(hi_q), 1)}
    return s.iloc[SEEDS:].reset_index(drop=True)


def backtest():
    """Compare simple pre-season rules on every past season, using only earlier seasons.
    The rule used for the estimate (four-season average) is the one with the smallest mean absolute error."""
    s = pd.read_csv(source_dir("flu") / "seasons.csv")
    s = s[s.forecast.ne("yes")]
    actual = s.ve.fillna((s.ve_lo + s.ve_hi) / 2).tolist()
    rules = {"Four-season average": lambda h: np.mean(h[-4:]),
             "Mean of all earlier seasons": np.mean,
             "Eight-season average": lambda h: np.mean(h[-8:]),
             "Eight-season median": lambda h: np.median(h[-8:]),
             "Exponentially weighted (alpha 0.3)": lambda h: pd.Series(h).ewm(alpha=0.3).mean().iloc[-1],
             "Exponentially weighted (alpha 0.15)": lambda h: pd.Series(h).ewm(alpha=0.15).mean().iloc[-1]}
    hist, err = [], {k: [] for k in rules}
    for i, a in enumerate(actual):
        if np.isnan(a):
            continue
        if i >= SEEDS:
            for k, f in rules.items():
                err[k].append(a - f(hist))
        hist.append(a)
    out = pd.DataFrame([{"rule": k, "seasons": len(e), "mean_abs_error": round(float(np.mean(np.abs(e))), 1),
                         "mean_error": round(float(np.mean(e)), 1)} for k, e in err.items()])
    return out.sort_values("mean_abs_error").reset_index(drop=True)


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


BURDEN_CSV = "https://www.cdc.gov/flu-burden/media/files/flu-disease-burden-past-season-rounded-estimates-all-ages.csv"
MEASURES = {"illnesses": "Symptomatic Illnesses", "visits": "Medical Visits", "hosp": "Hospitalizations", "deaths": "Deaths"}


def fetch_burden() -> pd.DataFrame:
    """Try CDC's own CSV; return wide frame like sources/burden.csv, or raise."""
    import io
    raw = urllib.request.urlopen(urllib.request.Request(BURDEN_CSV, headers={"User-Agent": "weighing-the-evidence"}), timeout=60).read()
    df = pd.read_csv(io.BytesIO(raw), encoding="utf-8-sig")
    cols = {c.lower().strip(): c for c in df.columns}
    season_col = next(c for k, c in cols.items() if "season" in k)
    out = pd.DataFrame({"season": df[season_col].astype(str).str.strip()})
    for key, label in MEASURES.items():
        lab = label.lower()
        est = next(c for k, c in cols.items() if k == lab or (k.startswith(lab) and "bound" not in k and "ui" not in k))
        lo = next(c for k, c in cols.items() if k.startswith(lab) and "lower" in k)
        hi = next(c for k, c in cols.items() if k.startswith(lab) and "upper" in k)
        for name, col in [(key, est), (f"{key}_lo", lo), (f"{key}_hi", hi)]:
            out[name] = pd.to_numeric(df[col].astype(str).str.replace(",", ""), errors="coerce")
    out = out[out.season.str.match(r"^\d{4}-\d{4}$")].dropna(subset=["illnesses"])
    out["season"] = [f"{a}–{b[2:]}" for a, b in out.season.str.split("-")]
    if len(out) < 10:
        raise ValueError(f"only {len(out)} seasons parsed")
    return out


def burden() -> tuple[pd.DataFrame, str]:
    """Share of the US population with each outcome, by season, plus this season so far."""
    src = pd.read_csv(source_dir("flu") / "burden.csv")
    note = ""
    try:
        live = fetch_burden()
        live["preliminary"] = live.season.map(dict(zip(src.season, src.preliminary))).fillna(True)
        src = live
    except Exception as e:
        print(f"  burden fetch failed ({e}); using sources/burden.csv")
    pop = pd.read_csv(source_dir("flu") / "population.csv").set_index("season").population
    cur = pd.read_csv(source_dir("flu") / "burden_current.csv")
    rows = []
    for key in MEASURES:
        scale, unit = (100, "%") if key in ("illnesses", "visits") else (100_000, "per 100,000")
        for r in src.itertuples():
            n = pop.get(r.season)
            if n is None:
                continue
            rows.append(dict(season=r.season, measure=key, unit=unit, value=getattr(r, key) / n * scale,
                             lo=getattr(r, f"{key}_lo") / n * scale, hi=getattr(r, f"{key}_hi") / n * scale,
                             count=getattr(r, key), status="preliminary" if str(r.preliminary) == "True" else "final"))
        for r in cur.itertuples():
            n = pop[r.season]
            lo, hi = getattr(r, f"{key}_lo") / n * scale, getattr(r, f"{key}_hi") / n * scale
            rows.append(dict(season=r.season, measure=key, unit=unit, value=(lo + hi) / 2, lo=lo, hi=hi,
                             count=None, status=f"so far (to {r.as_of})"))
    out = pd.DataFrame(rows)
    out[["value", "lo", "hi"]] = out[["value", "lo", "hi"]].round(3)
    return out, note


def main():
    write_csv(seasons(), NAME, "seasons.csv")
    write_csv(backtest(), NAME, "forecast_backtest.csv")
    write_csv(pd.read_csv(source_dir("flu") / "evidence.csv"), NAME, "evidence.csv")
    b, note = burden()
    write_csv(b, NAME, "burden.csv")
    try:
        write_csv(ili(), NAME, "ili_weekly.csv")
    except Exception as e:  # keep the last good file rather than failing the whole refresh
        note = (note + " " if note else "") + "Weekly flu activity couldn't be downloaded on this run; showing the last saved data."
        print(f"  ILI fetch failed ({e}); kept previous data")
    record_refresh(NAME, ["CDC US Flu VE Network and published interim estimates (sources/seasons.csv)",
                          "CDC FluView weighted ILI via Delphi Epidata API",
                          "CDC estimated flu disease burden, past seasons and in-season (sources/burden*.csv)"], note=note)


if __name__ == "__main__":
    main()
