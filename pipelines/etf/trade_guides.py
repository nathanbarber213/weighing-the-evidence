"""Order-placement guides from each ETF's own history, scaled by today's volatility forecast.

Volatility: EWMA of daily close-to-close log returns (known at each close), so the
history and today's guide use the same measure.
Buy limit at distance k*sigma below the close: fills in a Day order if the next session's low
reaches it; a GTC order left one week (5 sessions) fills if any of the next 5 lows reaches it.
Sell limits mirror this with highs. Trail stops: a stop k*sigma below the running high since
entry; how often normal moves trigger it within 1 week / 1 month.
Probabilities are pooled across the 12 ETFs (distances in units of each day's sigma), and
calibrated on data before 2022, then checked on 2022 onward (see calibration.csv).
"""
import numpy as np, pandas as pd, os, json

ETFS = "COPX COPA ICOP CPER URA URNM LIT LITP REMX SETM PICK GRID".split()
ALPHA = 0.06
K = np.round(np.arange(0.0, 12.01, 0.02), 2)
N0 = 750          # shrinkage: an ETF's own curve gets weight n/(n+N0)
TARGETS = {"Day": [0.5, 0.25], "Week (GTC)": [0.75, 0.5, 0.25]}

def load(t):
    d = pd.read_csv(f"data/{t}.csv", parse_dates=["Date"]).set_index("Date").sort_index()
    f = d["Adj Close"] / d["Close"]                              # adjust highs/lows for dividends & splits
    o = pd.DataFrame({"H": d.High * f, "L": d.Low * f, "C": d["Adj Close"], "V": d.Volume * d.Close}).dropna()
    o = o[(o.H >= o.L) & (o.L > 0)]
    stale = (o.C.diff() == 0).groupby(o.index.year).mean()      # same stale-quote filter as the models
    bad = stale[stale > 0.10].index
    if len(bad) and bad.max() < o.index.year.max(): o = o[o.index.year > bad.max()]
    r = np.log(o.C).diff()
    o["sig"] = np.sqrt((r ** 2).ewm(alpha=ALPHA).mean())           # daily sigma known at close t
    o["sig"] = o["sig"].where(np.arange(len(o)) >= 60)            # warm-up
    return o

def events(o):
    """per day t: next-day and next-5-day extremes relative to close t, in sigma units; trail-stop depth"""
    C, H, L, s = o.C.values, o.H.values, o.L.values, o.sig.values
    n = len(o)
    rows = {"date": o.index, "s": s,
            "dn1": np.full(n, np.nan), "up1": np.full(n, np.nan),
            "dn5": np.full(n, np.nan), "up5": np.full(n, np.nan),
            "trail5": np.full(n, np.nan), "trail21": np.full(n, np.nan)}
    for i in range(n - 21):
        if not np.isfinite(s[i]) or s[i] <= 0: continue
        lo1, hi1 = L[i + 1], H[i + 1]
        lo5, hi5 = L[i + 1:i + 6].min(), H[i + 1:i + 6].max()
        rows["dn1"][i] = np.log(C[i] / lo1) / s[i]               # how far down (sigmas) the next low went
        rows["up1"][i] = np.log(hi1 / C[i]) / s[i]
        rows["dn5"][i] = np.log(C[i] / lo5) / s[i]
        rows["up5"][i] = np.log(hi5 / C[i]) / s[i]
        # deepest drawdown from the running high (incl. entry close) within 5 / 21 sessions
        runmax = np.maximum.accumulate(np.r_[C[i], H[i + 1:i + 22]])[:-1]
        dd = np.log(runmax / L[i + 1:i + 22]) / s[i]
        rows["trail5"][i] = dd[:5].max(); rows["trail21"][i] = dd.max()
    return pd.DataFrame(rows).dropna()

ev = []
for t in ETFS:
    e = events(load(t)); e["ticker"] = t; ev.append(e)
ev = pd.concat(ev)

COLS = {"Day": ("dn1", "up1"), "Week (GTC)": ("dn5", "up5")}
def curve(df, col):                                 # P(event depth >= k) for each k
    v = np.sort(df[col].values)
    return 1 - np.searchsorted(v, K, side="left") / len(v)
def blended(pool_df, own_df, col):
    w = len(own_df) / (len(own_df) + N0) if len(own_df) else 0.0
    return (w * curve(own_df, col) if len(own_df) else 0) + (1 - w) * curve(pool_df, col)
def k_for(p, cv):                                    # smallest distance with fill prob <= p
    idx = np.where(cv <= p)[0]
    return K[idx[0]] if len(idx) else K[-1]

# ---- calibration: fit before 2022, test 2022+
train, test = ev[ev.date < "2022-01-01"], ev[ev.date >= "2022-01-01"]
cal = []
for h, (dn, up) in COLS.items():
    for side, col in [("Buy", dn), ("Sell", up)]:
        for p in TARGETS[h]:
            kp = k_for(p, curve(train, col))
            pooled_rates, blend_rates = {}, {}
            for t, g in test.groupby("ticker"):
                kb = k_for(p, blended(train, train[train.ticker == t], col))
                pooled_rates[t] = (g[col] >= kp).mean(); blend_rates[t] = (g[col] >= kb).mean()
            pr, br = pd.Series(pooled_rates), pd.Series(blend_rates)
            cal.append({"horizon": h, "side": side, "target": p,
                        "realized_all": round((test[col] >= kp).mean(), 3),
                        "pooled_mean_abs_err": round((pr - p).abs().mean(), 3),
                        "blended_mean_abs_err": round((br - p).abs().mean(), 3),
                        "blended_worst": f"{(br - p).abs().idxmax()} {br[(br - p).abs().idxmax()]:.2f}"})
cal = pd.DataFrame(cal)
for col in ["trail5", "trail21"]:
    cv = curve(train, col)
    for p in [0.5, 0.2]:
        k = k_for(p, cv)
        cal = pd.concat([cal, pd.DataFrame([{"horizon": "1 week" if col == "trail5" else "1 month", "side": "Trail stop hit",
                                             "target": p, "realized_all": round((test[col] >= k).mean(), 3)}])])

# ---- final curves on all data, applied to today's sigma per ETF
now, limits, stops = [], [], []
for t in ETFS:
    o = load(t)
    last = o.iloc[-1]; s = last.sig
    adv = o.V.iloc[-20:].mean()
    now.append({"ticker": t, "date": str(o.index[-1].date()), "close": round(last.C, 2),
                "sigma_day": round(s, 5), "sigma_week": round(s * np.sqrt(5), 5),
                "avg_dollar_volume": round(adv, 0)})
    for h, (dn, up) in COLS.items():
        for side, col, sign in [("Buy", dn, -1), ("Sell", up, 1)]:
            cv = blended(ev, ev[ev.ticker == t], col)
            for p in TARGETS[h]:
                k = k_for(p, cv)
                dist = np.exp(sign * k * s) - 1
                limits.append({"ticker": t, "side": side, "horizon": h, "fill_prob": p,
                               "distance": round(dist, 4), "price": round(last.C * (1 + dist), 2)})
    for col, label in [("trail5", "1 week"), ("trail21", "1 month")]:
        cv = blended(ev, ev[ev.ticker == t], col)
        for p in [0.5, 0.2]:
            k = k_for(p, cv)
            stops.append({"ticker": t, "window": label, "hit_prob": p, "trail_pct": round(1 - np.exp(-k * s), 4)})

os.makedirs("dash", exist_ok=True)
pd.DataFrame(now).to_csv("dash/trade_now.csv", index=False)
pd.DataFrame(limits).to_csv("dash/trade_limits.csv", index=False)
pd.DataFrame(stops).to_csv("dash/trade_stops.csv", index=False)
cal.to_csv("dash/trade_calibration.csv", index=False)
pd.set_option("display.width", 200)
print(pd.DataFrame(now).to_string())
print(cal.to_string())
L = pd.DataFrame(limits); print(L[L.ticker == "LIT"].to_string())
print(pd.DataFrame(stops).query("ticker=='LIT'").to_string())
