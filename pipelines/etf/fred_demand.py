"""Fundamental downstream-demand signals from FRED, point-in-time, tested walk-forward against fund returns."""
import json, os, time, urllib.request, urllib.parse
import numpy as np, pandas as pd, statsmodels.api as sm
from pipeline import load_prices

def _key(env, file):
    """API key from the environment (GitHub secret), else ~/.secrets/<file>."""
    return os.environ.get(env) or open(os.path.expanduser(f"~/.secrets/{file}")).read().strip()

K = _key("FRED_API_KEY", "fred")
SERIES = {  # id: (label, family, transform)
    "PCU335311335311": ("Transformer prices (PPI)", "grid", "yoy"),
    "A35CNO": ("Electrical equipment new orders", "grid", "yoy"),
    "A35CUO": ("Electrical equipment backlog", "grid", "yoy"),
    "TLPWRCONS": ("Power construction spending", "grid", "yoy"),
    "TLMFGCONS": ("Factory construction spending", "industry", "yoy"),
    "HOUST": ("Housing starts", "industry", "yoy"),
    "INDPRO": ("Industrial production", "industry", "yoy"),
    "EIA_COM": ("Commercial electricity use (EIA)", "grid", "yoy"),
    "EIA_ALL": ("Total electricity use (EIA)", "grid", "yoy"),
    "PCOPPUSDM": ("Copper price (IMF)", "price", "chg3"),
    "PURANUSDM": ("Uranium price (IMF)", "price", "chg3"),
}

def _get_json(url, label, tries=4, timeout=90):
    """Fetch JSON with retries and growing waits (5, 15, 45 s), since the FRED and EIA APIs
    occasionally stall. The error names only the label, never the URL, which carries the API key."""
    for i in range(tries):
        try:
            return json.load(urllib.request.urlopen(url, timeout=timeout))
        except Exception as e:
            if i == tries - 1:
                raise RuntimeError(f"{label}: failed after {tries} attempts ({type(e).__name__})") from None
            time.sleep(5 * 3 ** i)

def fred(path, **p):
    p.update(api_key=K, file_type="json")
    return _get_json("https://api.stlouisfed.org/fred/" + path + "?" + urllib.parse.urlencode(p), f"FRED {path}")

EK = _key("EIA_API_KEY", "eia")
def eia(sector):
    """EIA has no vintage history: assume each month is known ~2 months after it ends (conservative)."""
    p = [("api_key", EK), ("frequency", "monthly"), ("data[0]", "sales"), ("facets[stateid][]", "US"),
         ("facets[sectorid][]", sector), ("start", "2005-01"), ("length", "5000")]
    d = _get_json("https://api.eia.gov/v2/electricity/retail-sales/data/?" + urllib.parse.urlencode(p), f"EIA retail sales {sector}")["response"]["data"]
    df = pd.DataFrame(d); df["date"] = pd.to_datetime(df["period"]); df["value"] = pd.to_numeric(df["sales"])
    df["avail"] = df["date"] + pd.offsets.MonthEnd(3)
    return df[["date", "value", "avail"]].sort_values("date").set_index("date")

def point_in_time(sid):
    if sid.startswith("EIA_"):
        return eia(sid[4:])
    """value of each period as first published, and the date it was published.
    Periods before FRED's vintage history: latest values, assumed published 2 months after period end."""
    first = fred("series/observations", series_id=sid, output_type=4, realtime_start="1776-07-04",
                 realtime_end="9999-12-31", observation_start="2005-01-01")["observations"]
    latest = fred("series/observations", series_id=sid, observation_start="2005-01-01")["observations"]
    f = pd.DataFrame(first); l = pd.DataFrame(latest)
    for d in (f, l):
        d["date"] = pd.to_datetime(d["date"]); d["value"] = pd.to_numeric(d["value"], errors="coerce")
    f["avail"] = pd.to_datetime(f["realtime_start"])
    l["avail"] = l["date"] + pd.offsets.MonthEnd(3)          # conservative: ~2 months after the period ends
    vint_start = f["avail"].min()
    # a vintage dated at the start of FRED's archive is a backfill, not a real release: treat as unknown
    f = f[f["avail"] > vint_start + pd.Timedelta(days=1)]
    out = pd.concat([l[~l.date.isin(f.date)][["date", "value", "avail"]], f[["date", "value", "avail"]]]).sort_values("date")
    return out.dropna(subset=["value"]).set_index("date")

raw = {}
for sid in SERIES:
    raw[sid] = point_in_time(sid); time.sleep(0.3)
    print(sid, len(raw[sid]), raw[sid].index[0].date(), raw[sid].index[-1].date(),
          "median publication lag (days):", int((raw[sid].avail - raw[sid].index).dt.days.median()))
pd.concat({k: v for k, v in raw.items()}).to_csv("fred_raw.csv")

# ---- signals known at each month-end
px = load_prices("data")
me = px.resample("ME").last().loc["2006-01-01":]
months = me.index
def signal_at_month_ends(df, kind):
    vals = df["value"]
    tr = (vals / vals.shift(12) - 1) if kind == "yoy" else (vals / vals.shift(3) - 1)
    d = pd.DataFrame({"x": tr, "avail": df["avail"]}).dropna()
    s = pd.Series(np.nan, index=months)
    for m in months:
        known = d[d.avail <= m]
        if len(known): s[m] = known.x.iloc[-1]                 # latest period already published by m
    return s
sig = pd.DataFrame({sid: signal_at_month_ends(raw[sid], SERIES[sid][2]) for sid in SERIES})
# turn each signal into its change vs a year ago is not used; z-score on an expanding window (no look-ahead)
z = (sig - sig.expanding(36).mean()) / sig.expanding(36).std()

lr = np.log(me).diff()
excess = lr[["COPX", "CPER", "URA", "URNM"]].sub(lr["SPY"], axis=0)
rows = []
for f in excess:
    own = excess[f].rolling(3).sum()
    for h in [1, 3, 6]:
        y = excess[f].rolling(h).sum().shift(-h)
        for sid in SERIES:
            d = pd.concat([y.rename("y"), z[sid].rename("x"), own.rename("own")], axis=1).dropna()
            if len(d) < 60: continue
            fit = sm.OLS(d.y, sm.add_constant(d[["x", "own"]])).fit(cov_type="HAC", cov_kwds={"maxlags": h + 1})
            def oos(dd):
                pred, bench, base, act = [], [], [], []
                for i in range(48, len(dd)):
                    tr = dd.iloc[: i - h + 1]
                    b = sm.OLS(tr.y, sm.add_constant(tr[["x", "own"]])).fit().params
                    b0 = sm.OLS(tr.y, sm.add_constant(tr[["own"]])).fit().params
                    pred.append(b["const"] + b["x"] * dd.x.iloc[i] + b["own"] * dd.own.iloc[i])
                    base.append(b0["const"] + b0["own"] * dd.own.iloc[i])
                    bench.append(tr.y.mean()); act.append(dd.y.iloc[i])
                pred, bench, base, act = map(np.array, (pred, bench, base, act))
                sse = lambda p: np.sum((act - p) ** 2)
                return 1 - sse(pred) / sse(bench), 1 - sse(pred) / sse(base), np.mean(np.sign(pred) == np.sign(act))
            r2_mean, r2_mom, hit = oos(d)
            d2 = d.loc["2011-01-01":]
            fit2 = sm.OLS(d2.y, sm.add_constant(d2[["x", "own"]])).fit(cov_type="HAC", cov_kwds={"maxlags": h + 1})
            rows.append({"ticker": f, "horizon_m": h, "signal": SERIES[sid][0], "series": sid,
                         "coef": fit.params["x"], "t_stat": fit.tvalues["x"], "t_post2011": fit2.tvalues["x"],
                         "oos_r2": r2_mean, "oos_r2_vs_momentum": r2_mom,
                         "hit_rate": hit, "months": len(d)})
res = pd.DataFrame(rows)
res.round(4).to_csv("dash/fred_lead.csv", index=False)

# latest readings for display
latest = pd.DataFrame([{"series": sid, "signal": SERIES[sid][0],
                        "transform": "Change over 3 months" if SERIES[sid][2] == "chg3" else "Change over 12 months",
                        "latest_period": str(raw[sid].index[-1].date())[:7],
                        "value": round(float(sig[sid].dropna().iloc[-1]), 4),
                        "zscore": round(float(z[sid].dropna().iloc[-1]), 2)} for sid in SERIES])
latest.to_csv("dash/fred_latest.csv", index=False)
zl = z.loc["2015":].rename_axis("index").reset_index().melt(id_vars="index", var_name="series", value_name="z").dropna()
zl["date"] = zl["index"].dt.strftime("%Y-%m-%d"); zl = zl[["date", "series", "z"]].round(3)
zl.to_csv("dash/fred_z.csv", index=False)

pd.set_option("display.width", 200)
print(latest.to_string())
print(res.sort_values("oos_r2_vs_momentum", ascending=False).round(3).head(12).to_string())
print("\nOOS R2 vs momentum > 0:", (res.oos_r2_vs_momentum > 0).sum(), "of", len(res), "| >1%:", (res.oos_r2_vs_momentum > 0.01).sum(), "| |t|>2 full:", (res.t_stat.abs()>2).sum(), "| |t|>2 post-2011:", (res.t_post2011.abs()>2).sum())

# ---- per-signal summary for the dashboard
rows = []
for sid, g in res.groupby("series", sort=False):
    b = g.sort_values("oos_r2_vs_momentum").iloc[-1]
    beat = int((g.oos_r2_vs_momentum > 0.01).sum())
    rows.append({"series": sid, "signal": g.signal.iloc[0], "tests": len(g), "beat_momentum": beat,
                 "best_gain": round(b.oos_r2_vs_momentum, 4), "best_case": f"{b.ticker}, {int(b.horizon_m)} mo",
                 "strong_t": int((g.t_stat.abs() > 2).sum()),
                 "verdict": "Not reliable: driven by 2020–21, reversed since 2022" if sid == "INDPRO"
                            else ("No edge" if beat == 0 else "Isolated, likely chance")})
S = pd.DataFrame(rows).merge(latest[["series", "latest_period", "value", "zscore"]], on="series")
S.to_csv("dash/fred_summary.csv", index=False)
