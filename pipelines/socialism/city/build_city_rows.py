"""Turn the drawn New York City samples and their scores into rows of sources/actions.csv.

Reads city/sample.json (from sample_city.py) and the hand-assigned scores in city/scores_*.csv,
then replaces any existing NYC rows in sources/actions.csv. Run after editing a score.
"""
import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "sources/actions.csv"
CRIT = ["scope", "ownership", "private_property", "control_of_production", "planning_vs_markets",
        "distribution", "pluralism", "end_goal"]
ADM = {"Adams": "Adams, NYC 2025", "Mamdani": "Mamdani, NYC 2026"}
COUNCIL = "Democratic City Council (supermajority)"


def main():
    s = json.load(open(HERE / "sample.json"))
    laws = pd.read_csv(HERE / "scores_laws.csv", dtype={"local_law": str}).set_index("local_law")
    rules = pd.read_csv(HERE / "scores_rules.csv")
    eos = pd.read_csv(HERE / "scores_eos.csv")
    rows = []
    for mayor, adm in ADM.items():
        for x in s[mayor]["laws"]:
            sc = laws.loc[x["local_law"]]
            rows.append({"action": f"Local Law {int(x['local_law'][5:])} of {x['local_law'][:4]}: {x['name'].rstrip('.')}",
                         "type": "Law", "date": x["enacted"], "status": x["how"], "source": x["url"],
                         "what_it_does": sc.what_it_does, **{c: int(sc[c]) for c in CRIT},
                         "sample_draw": f"{x['draw']} (seed {x['seed']}, {x['frame_size']} local laws)", "_adm": adm})
        for x in s[mayor]["rules"]:
            hit = rules[[x["title"].startswith(t) for t in rules.title_start]]
            assert len(hit) == 1, x["title"]
            sc = hit.iloc[0]
            rows.append({"action": f"{x['agency']}: {x['title']}", "type": "Significant rule", "date": x["effective"],
                         "status": "Adopted", "source": x["url"], "what_it_does": sc.what_it_does,
                         **{c: int(sc[c]) for c in CRIT},
                         "sample_draw": f"{x['draw']} (seed {x['seed']}, {x['frame_size']} adopted rules)", "_adm": adm})
        frame = 18 if mayor == "Adams" else 26
        seed = 20261225 if mayor == "Adams" else 20261226
        for i, (_, e) in enumerate(eos[eos.mayor == mayor].iterrows()):
            rows.append({"action": f"EO {e.number}: {e.title}", "type": "Executive order", "date": e.date,
                         "status": "Signed", "source": e.url, "what_it_does": e.what_it_does,
                         **{c: int(e[c]) for c in CRIT},
                         "sample_draw": f"(seed {seed}, {frame} regular executive orders)", "_adm": adm})
    df = pd.DataFrame(rows)
    df["administration"] = df.pop("_adm")
    df["year"] = df.date.str[:4].astype(int)
    df["congress_control"] = COUNCIL
    df["congress"] = "New York City Council"
    df["sample_round"] = "City benchmark"
    old = pd.read_csv(SRC)
    old = old[~old.administration.str.contains("NYC", na=False)]
    out = pd.concat([old, df[old.columns.intersection(df.columns)]], ignore_index=True)[old.columns]
    out.to_csv(SRC, index=False)
    print(df.groupby(["administration", "type"]).size())


if __name__ == "__main__":
    main()
