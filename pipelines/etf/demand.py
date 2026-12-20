"""Downstream-demand market proxies: baskets, daily sensitivities, and monthly lead-lag tests.
All tests walk-forward / out-of-sample."""
import json, numpy as np, pandas as pd, statsmodels.api as sm
from pipeline import load_prices

px = load_prices("data")
# drop pre-merger SPAC shell prices
for t, d in {"VRT": "2020-02-10", "SMR": "2022-05-03", "OKLO": "2024-05-10"}.items():
    px.loc[px.index < d, t] = np.nan
px = px.loc["2010-01-01":px[["COPX", "URA"]].dropna().index[-1]]
r = np.log(px).diff()

BASKETS = {"grid": ["ETN", "HUBB", "POWL", "GEV", "VRT"],      # grid / data-center electrical equipment
           "nuclear": ["BWXT", "LEU", "SMR", "OKLO"]}           # reactor builders & fuel services
FUNDS = ["COPX", "CPER", "URA", "URNM", "ICOP", "COPA"]

# equal-weight baskets of whatever members trade that day, and their part not explained by the S&P 500
sr = px.pct_change(fill_method=None)
bask = pd.DataFrame({k: np.log1p(sr[v].mean(axis=1, skipna=True)) for k, v in BASKETS.items()})  # equal-weight daily rebalanced
members = pd.DataFrame({k: r[v].notna().sum(axis=1) for k, v in BASKETS.items()})
bask = bask.where(members >= 2)
def resid(y, x, win=252):
    out = pd.Series(np.nan, index=y.index)
    d = pd.concat([y, x], axis=1).dropna()
    for i in range(win, len(d)):
        w = d.iloc[i - win:i]
        b = np.polyfit(w.iloc[:, 1], w.iloc[:, 0], 1)
        out[d.index[i]] = d.iloc[i, 0] - b[0] * d.iloc[i, 1]   # remove market part only (past beta), keep the theme's own drift
    return out
bx = pd.DataFrame({k: resid(bask[k], r["SPY"]) for k in BASKETS})   # theme returns beyond the market

# ---- 1. daily sensitivities: fund ~ SPY + UUP + grid_x + nuclear_x (rolling 1y)
sens_rows, sens_hist = [], []
for f in FUNDS:
    d = pd.concat([r[f], r["SPY"], r["UUP"], bx["grid"], bx["nuclear"]], axis=1,
                  keys=[f, "SPY", "UUP", "grid", "nuclear"]).dropna()
    if len(d) < 300: continue
    for i in range(252, len(d) + 1, 5):
        w = d.iloc[i - 252:i]
        m = sm.OLS(w[f], sm.add_constant(w[["SPY", "UUP", "grid", "nuclear"]])).fit()
        sens_hist.append({"date": str(w.index[-1].date()), "ticker": f,
                          "grid": round(m.params["grid"], 3), "nuclear": round(m.params["nuclear"], 3)})
    m = sm.OLS(d[f].iloc[-252:], sm.add_constant(d[["SPY", "UUP", "grid", "nuclear"]].iloc[-252:])).fit(cov_type="HC1")
    base = sm.OLS(d[f].iloc[-252:], sm.add_constant(d[["SPY", "UUP"]].iloc[-252:])).fit()
    sens_rows.append({"ticker": f, "grid": m.params["grid"], "grid_t": m.tvalues["grid"],
                      "nuclear": m.params["nuclear"], "nuclear_t": m.tvalues["nuclear"],
                      "r2_added": m.rsquared - base.rsquared, "r2": m.rsquared})
sens = pd.DataFrame(sens_rows).round(3)

# ---- 2. lead-lag: do past theme returns predict the next 1 or 3 months of fund returns (vs SPY)?
me = px.resample("ME").last()
lr = np.log(me).diff()
bm = bx.resample("ME").sum(min_count=15)                   # monthly theme excess returns
excess = lr[FUNDS].sub(lr["SPY"], axis=0)                  # fund return beyond S&P 500
feat = {"grid_3m": bm["grid"].rolling(3).sum(), "nuclear_3m": bm["nuclear"].rolling(3).sum(),
        "own_3m": None}
lead_rows = []
for f in ["COPX", "CPER", "URA", "URNM"]:
    for h in [1, 3]:
        y = excess[f].rolling(h).sum().shift(-h)           # next h months
        for name in ["grid_3m", "nuclear_3m"]:
            X = pd.concat([feat[name], excess[f].rolling(3).sum()], axis=1, keys=[name, "own_3m"])
            d = pd.concat([y.rename("y"), X], axis=1).dropna()
            if len(d) < 48: continue
            # in-sample HAC t-stat
            fit = sm.OLS(d.y, sm.add_constant(d[[name, "own_3m"]])).fit(cov_type="HAC", cov_kwds={"maxlags": h + 1})
            # walk-forward OOS R^2 vs expanding historical mean (Campbell-Thompson)
            pred, bench, act = [], [], []
            for i in range(36, len(d)):
                tr = d.iloc[: i - h + 1]                    # only targets already realized
                if len(tr) < 24: continue
                b = sm.OLS(tr.y, sm.add_constant(tr[[name, "own_3m"]])).fit().params
                pred.append(b["const"] + b[name] * d[name].iloc[i] + b["own_3m"] * d.own_3m.iloc[i])
                bench.append(tr.y.mean()); act.append(d.y.iloc[i])
            pred, bench, act = map(np.array, (pred, bench, act))
            oos = 1 - np.sum((act - pred) ** 2) / np.sum((act - bench) ** 2)
            hit = np.mean(np.sign(pred) == np.sign(act))
            lead_rows.append({"ticker": f, "horizon_m": h, "signal": name.replace("_3m", ""),
                              "coef": fit.params[name], "t_stat": fit.tvalues[name],
                              "oos_r2": oos, "hit_rate": hit, "months": len(d),
                              "start": str(d.index[0].date())})
lead = pd.DataFrame(lead_rows).round(3)

# ---- 3. correlation of monthly theme returns with fund returns (same month), for context
corr = pd.DataFrame({k: lr[FUNDS].sub(lr["SPY"], axis=0).corrwith(bm[k]) for k in BASKETS}).round(3)

# theme basket levels (cumulative excess return) for a chart
level = bx.loc["2021":].cumsum().resample("W").last().dropna(how="all")
level_rows = [{"date": str(i.date()), "basket": k, "cum": round(float(v), 4)}
              for k in BASKETS for i, v in level[k].dropna().items()]

print("members first dates:", {k: {t: str(px[t].first_valid_index().date()) for t in v} for k, v in BASKETS.items()})
print("\n=== DAILY SENSITIVITY (last year), theme returns beyond S&P ===\n", sens.to_string())
print("\n=== SAME-MONTH CORRELATION (fund vs SPY excess, theme) ===\n", corr)
print("\n=== LEAD-LAG (past 3m theme -> next h months fund excess) ===\n", lead.to_string())
pd.DataFrame(sens_hist).to_csv("dash/demand_sens_hist.csv", index=False)
sens.to_csv("dash/demand_sens.csv", index=False)
lead.to_csv("dash/demand_lead.csv", index=False)
pd.DataFrame(level_rows).to_csv("dash/demand_baskets.csv", index=False)
