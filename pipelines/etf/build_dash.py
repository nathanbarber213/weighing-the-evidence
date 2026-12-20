"""Turn model outputs into the CSVs the dashboard reads (dash/*.csv) and a manifest for publishing."""
import json, pandas as pd

R = json.load(open("out/results.json"))
names = {"ewma": "EWMA", "har": "HAR", "garch": "GARCH"}
rows = []
for t, tab in R["vol"].items():
    df = pd.DataFrame(tab)
    for m in names:
        rows.append({"ticker": t, "model": names[m], "qlike_skill": round(df.loc[m, "QLIKE skill vs naive"], 4),
                     "rmse_skill": round(df.loc[m, "RMSE skill vs naive"], 4), "corr": round(df.loc[m, "corr"], 3)})
pd.DataFrame(rows).to_csv("dash/vol_scores.csv", index=False)
pd.DataFrame([{"ticker": t, **{k: round(v, 4) for k, v in d.items()}} for t, d in R["live_vol"].items()]).to_csv("dash/vol_live.csv", index=False)
vh = [{"date": r["date"][:10], "ticker": t, "actual": round(r["actual"], 4), "har": round(r["har"], 4), "garch": round(r["garch"], 4)}
      for t, recs in R["vol_hist"].items() for r in recs]
pd.DataFrame(vh).to_csv("dash/vol_hist.csv", index=False)
dl = pd.DataFrame(R["drivers_latest"]).reset_index().rename(columns={"index": "ticker"})
for c in ["SPY", "UUP", "TLT", "CPER", "SRUUF", "R2"]:
    if c not in dl: dl[c] = None
dl[["ticker", "SPY", "UUP", "TLT", "CPER", "SRUUF", "R2"]].round(3).to_csv("dash/drivers_latest.csv", index=False)
dh = [{"date": r["date"][:10], "ticker": t, "factor": f, "beta": round(r[f], 3)}
      for t, recs in R["drivers_hist"].items() for r in recs if r["date"] >= "2021-01-01"
      for f in ["SPY", "UUP", "CPER", "SRUUF"] if r.get(f) is not None and r[f] == r[f]]
pd.DataFrame(dh).to_csv("dash/drivers_hist.csv", index=False)

print("built dashboard datasets")
