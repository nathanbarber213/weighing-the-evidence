"""Christian denominations pipeline.

Sources (pipelines/christian-denominations/sources/), all hand-kept interpretive estimates:
- scores.csv     one row per U.S. tradition: leaning, share of U.S. Christians, eleven fixed axis scores (0-100), note
                 (herm, literal sense -> fourfold senses, was added in Dec 2026 and sits outside the three factors)
- history.csv    openness and diffusion at the anchor years (1950, 1985, 2024) and the preferred Bible translation
- diversity.csv  estimated spread of members' views around the official position, and the populace offset

Edit those files and push; this pipeline checks them, fills in every year between the anchors,
computes the three broad factors, and writes dashboards/christian-denominations/data/.
To replace an estimate with a measured value (e.g. a Pew item), change it in the source file
and note the source in the dashboard's Sources section.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import record_refresh, source_dir, write_csv  # noqa: E402

NAME = "christian-denominations"
FIXED = ["indiv", "moral", "context", "godRel", "godJust", "sect", "spirit", "women", "escha", "excl", "herm"]
TIMED = ["openness", "diffusion"]
AXES = FIXED + TIMED
# Three broad factors (see the Hierarchy tab). Diffusion is reversed inside the institutional-form factor.
FACTORS = {
    "F1": (["openness", "moral", "godJust", "excl", "escha", "sect", "women"], []),
    "F2": (["indiv", "context", "diffusion"], ["diffusion"]),
    "F3": (["spirit", "godRel"], []),
}
LEANS = {"conservative", "liberal", "mixed"}


def check(scores, hist, div):
    problems = []
    names = set(scores.denomination)
    if scores.denomination.duplicated().any():
        problems.append("duplicate denominations in scores.csv")
    if not set(scores.lean) <= LEANS:
        problems.append(f"lean must be one of {sorted(LEANS)}")
    for c in FIXED:
        if scores[c].isna().any() or not scores[c].between(0, 100).all():
            problems.append(f"scores.csv column {c} must be 0-100 for every row")
    for c in TIMED:
        if not hist[c].between(0, 100).all():
            problems.append(f"history.csv column {c} must be 0-100")
    for n in names:
        yrs = sorted(hist.loc[hist.denomination == n, "year"])
        if len(yrs) < 2:
            problems.append(f"{n}: history.csv needs at least two anchor years")
    for f, label in [(hist, "history.csv"), (div, "diversity.csv")]:
        unknown = set(f.denomination) - names
        if unknown:
            problems.append(f"{label} names not in scores.csv: {sorted(unknown)}")
    if problems:
        raise SystemExit("Source data problems:\n  - " + "\n  - ".join(problems))


def yearly(scores, hist):
    rows = []
    years = range(int(hist.year.min()), int(hist.year.max()) + 1)
    for _, s in scores.iterrows():
        h = hist[hist.denomination == s.denomination].sort_values("year")
        for y in years:
            r = {"denomination": s.denomination, "year": y, **{c: s[c] for c in FIXED}}
            for c in TIMED:
                r[c] = round(float(np.interp(y, h.year, h[c])), 2)
            # translation is categorical: take the nearest anchor year
            r["bible"] = h.iloc[(h.year - y).abs().argmin()].bible
            for f, (members, flip) in FACTORS.items():
                r[f] = round(np.mean([100 - r[m] if m in flip else r[m] for m in members]), 2)
            rows.append(r)
    return pd.DataFrame(rows)


def main():
    src = source_dir(NAME)
    scores = pd.read_csv(src / "scores.csv")
    hist = pd.read_csv(src / "history.csv")
    div = pd.read_csv(src / "diversity.csv")
    check(scores, hist, div)

    yr = yearly(scores, hist)
    latest = yr[yr.year == yr.year.max()]
    corr = latest[AXES].corr().round(2).reset_index().rename(columns={"index": "axis"})

    write_csv(scores, NAME, "denominations.csv")
    write_csv(hist, NAME, "history.csv")
    write_csv(div, NAME, "diversity.csv")
    write_csv(yr, NAME, "yearly.csv")
    write_csv(corr, NAME, "correlations.csv")
    record_refresh(NAME, ["Author's interpretive scores (sources/*.csv)",
                          "Pew Research Center Religious Landscape Study (population shares)"],
                   note="Axis scores are interpretive estimates, not survey measurements.",
                   traditions=len(scores))


if __name__ == "__main__":
    main()
