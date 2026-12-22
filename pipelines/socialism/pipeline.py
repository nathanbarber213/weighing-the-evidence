"""Socialism scorecard pipeline.

Source: pipelines/socialism/sources/actions.csv, one row per sampled government action with its
rubric scores (exported from the scoring spreadsheet). Edit or extend that file, then run this.
Outputs (dashboards/socialism/data/): actions.csv (with computed scores), by_administration.csv,
by_action_type.csv, by_congress_control.csv.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import record_refresh, source_dir, write_csv  # noqa: E402

NAME = "socialism"
CRITERIA = ["ownership", "private_property", "control_of_production", "planning_vs_markets",
            "distribution", "pluralism", "end_goal"]
WEIGHTS = np.array([20, 15, 10, 15, 15, 10, 15])
ORDER = ["Clinton", "Bush", "Obama", "Trump (1st term)", "Biden", "Trump (2nd term)",
         "Reagan (benchmark)", "FDR (benchmark)", "Attlee, UK (benchmark)",
         "Adams, NYC 2025", "Mamdani, NYC 2026"]
YEARS = {"Clinton": "1993–2001", "Bush": "2001–2009", "Obama": "2009–2017", "Trump (1st term)": "2017–2021",
         "Biden": "2021–2025", "Trump (2nd term)": "2025–", "Reagan (benchmark)": "1981–89",
         "FDR (benchmark)": "1933–45", "Attlee, UK (benchmark)": "1945–51",
         "Adams, NYC 2025": "2025", "Mamdani, NYC 2026": "2026"}
DEM = {"Clinton", "Obama", "Biden", "FDR (benchmark)"}
TYPES = {"Executive order": "executive_orders", "Significant rule": "agency_rules", "Law": "laws"}


def classify(score, markers):
    if score >= 60:
        return "Communist" if markers >= 75 else "Socialist"
    for lo, label in [(40, "Socialist-leaning"), (10, "Interventionist"), (-10, "Neutral"), (-40, "Market-leaning")]:
        if score >= lo:
            return label
    return "Strongly market-expanding"


def score(df):
    c = df[CRITERIA].to_numpy(float)
    df["score"] = np.round(c @ WEIGHTS / (4 * WEIGHTS.sum()) * 100, 1)
    df["communist_markers"] = np.round(df[["private_property", "pluralism", "end_goal"]].mean(axis=1) / 4 * 100)
    df["direction"] = np.select([df.score > 0, df.score < 0], ["Toward government", "Toward markets"], "No change")
    df["classification"] = [classify(s, m) for s, m in zip(df.score, df.communist_markers)]
    df["president_party"] = np.select([df.administration.str.startswith("Attlee"), df.administration.str.contains("NYC"),
                                       df.administration.isin(DEM)],
                                      ["UK Labour government", "Democratic mayor (NYC)", "Democratic president"], "Republican president")
    df["group"] = np.select([df.administration.str.contains("NYC"), df.administration.str.contains("benchmark")],
                            ["City", "Benchmark"], "Modern")
    return df


def size_weighted(g):
    return round((g.score * g.scope).sum() / g.scope.sum(), 1) if g.scope.sum() else np.nan


def main():
    df = score(pd.read_csv(source_dir(NAME) / "actions.csv"))
    rows = []
    for adm in ORDER:
        g = df[df.administration == adm]
        rows.append({"administration": adm, "years": YEARS[adm], "group": g.group.iloc[0],
                     "actions_scored": len(g), "avg_score": round(g.score.mean(), 1),
                     "size_weighted_avg": size_weighted(g),
                     "toward_government": int((g.score > 0).sum()), "no_change": int((g.score == 0).sum()),
                     "toward_markets": int((g.score < 0).sum())})
    by_adm = pd.DataFrame(rows)

    rows = []
    for adm in ORDER:
        r = {"administration": adm}
        for t, col in TYPES.items():
            g = df[(df.administration == adm) & (df.type == t)]
            r[col] = size_weighted(g) if len(g) else np.nan
            r[col + "_moved"] = int((g.score != 0).sum()) if len(g) else np.nan
            r[col + "_n"] = len(g)
        rows.append(r)
    by_type = pd.DataFrame(rows)

    modern = df[df.group == "Modern"]
    rows = []
    for cc in ["Unified (president's party)", "Split Congress", "Divided (other party)"]:
        for party in ["Democratic president", "Republican president"]:
            g = modern[(modern.congress_control == cc) & (modern.president_party == party)]
            laws = g[g.type == "Law"]
            rows.append({"congress_control": cc, "president": party,
                         "laws_size_weighted": size_weighted(laws), "laws_scored": len(laws),
                         "laws_moved": int((laws.score != 0).sum()),
                         "eos_size_weighted": size_weighted(g[g.type == "Executive order"]),
                         "rules_size_weighted": size_weighted(g[g.type == "Significant rule"]),
                         "all_size_weighted": size_weighted(g), "all_scored": len(g)})
    by_cong = pd.DataFrame(rows)

    write_csv(df, NAME, "actions.csv")
    write_csv(by_adm, NAME, "by_administration.csv")
    write_csv(by_type, NAME, "by_action_type.csv")
    write_csv(by_cong, NAME, "by_congress_control.csv")
    record_refresh(NAME, ["Federal Register API (executive orders, significant rules)",
                          "govinfo.gov / Congress.gov (public laws)",
                          "American Presidency Project, Wikipedia (benchmark executive-order titles)",
                          "NYC Council Legistar data (local laws), rules.cityofnewyork.us, nyc.gov (mayoral executive orders)"],
                   note="Scores are hand-assigned in sources/actions.csv; this run recomputes the summaries.",
                   actions=len(df))


if __name__ == "__main__":
    main()
