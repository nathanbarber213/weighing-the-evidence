"""
Copper & uranium ETF models: volatility forecasting, cross-sectional ranking, drivers.

Usage:  python pipeline.py <data_dir> <out_dir>
<data_dir> holds one CSV per ticker named <TICKER>.csv (Yahoo / broker export:
needs a Date column and an 'Adj Close' or 'Close' column).

Target ETFs : COPX COPA ICOP CPER URA URNM   (whichever are present)
Driver CSVs : SPY (equities), UUP (US dollar), TLT (long rates),
              CPER (copper price), SRUUF (Sprott Physical Uranium Trust)  - optional
All evaluation is walk-forward: models only ever see data before the forecast date.
"""
import sys, os, glob, json, warnings, base64, io
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import spearmanr

warnings.filterwarnings("ignore")
TARGETS = ["COPX", "COPA", "ICOP", "CPER", "URA", "URNM", "LIT", "LITP", "REMX", "SETM", "PICK", "GRID"]
COPPER = {"COPX", "COPA", "ICOP", "PICK", "SETM"}      # get the copper-price driver
URANIUM = {"URA", "URNM"}                               # get the physical-uranium driver
DRIVERS = ["SPY", "UUP", "TLT", "CPER", "SRUUF"]
H_VOL = 5      # forecast realized vol over next 5 trading days
H_RANK = 21    # rank on next ~1-month return


# ---------------------------------------------------------------- data
def load_prices(data_dir):
    px = {}
    for f in glob.glob(os.path.join(data_dir, "*.csv")):
        t = os.path.splitext(os.path.basename(f))[0].upper()
        df = pd.read_csv(f)
        cols = {c.lower().strip(): c for c in df.columns}
        dcol = cols.get("date") or cols.get("datetime") or df.columns[0]
        pcol = cols.get("adj close") or cols.get("adj_close") or cols.get("close") or cols.get("last")
        if pcol is None:
            print(f"skip {t}: no close column"); continue
        s = pd.Series(pd.to_numeric(df[pcol].astype(str).str.replace(r"[$,]", "", regex=True),
                                    errors="coerce").values,
                      index=pd.to_datetime(df[dcol], errors="coerce")).dropna()
        s = s[~s.index.duplicated()].sort_index()
        s = s[s > 0]
        # drop early illiquid years (>10% of days with an unchanged price = stale quotes)
        zero = (s.diff() == 0).groupby(s.index.year).mean()
        bad = zero[zero > 0.10].index
        if len(bad) and bad.max() < s.index.year.max():
            s = s[s.index.year > bad.max()]
        px[t] = s
    return pd.DataFrame(px).sort_index()


# ---------------------------------------------------------------- 1. volatility
def fwd_rv(r, h):
    """realized vol (annualized) over days t+1..t+h"""
    sq = (r ** 2).rolling(h).sum().shift(-h)
    return np.sqrt(sq / h * 252)

def qlike(y, f):
    v, fv = y ** 2, f ** 2
    return np.mean(v / fv - np.log(v / fv) - 1)

def vol_models(r, min_train=500, refit=21):
    """returns DataFrame of forecasts (annualized vol) and actual target"""
    from arch import arch_model
    r = r.dropna()
    y = fwd_rv(r, H_VOL)
    rv1 = np.sqrt(r ** 2 * 252)
    har = pd.DataFrame({"d": rv1, "w": rv1.rolling(5).mean(), "m": rv1.rolling(22).mean()})
    out = pd.DataFrame(index=r.index)
    out["actual"] = y
    out["naive_21d"] = r.rolling(21).std() * np.sqrt(252)
    out["ewma"] = np.sqrt((r ** 2).ewm(alpha=0.06).mean() * 252)

    har_f, garch_f = pd.Series(np.nan, index=r.index), pd.Series(np.nan, index=r.index)
    idx = r.index
    for start in range(min_train, len(idx), refit):
        end = min(start + refit, len(idx))
        tr = slice(0, start - H_VOL)           # targets known by `start`
        # HAR (log) regression
        X = np.log(har.iloc[tr].clip(lower=1e-4)); Y = np.log(y.iloc[tr].clip(lower=1e-4))
        ok = X.notna().all(1) & Y.notna()
        if ok.sum() > 100:
            A = np.c_[np.ones(ok.sum()), X[ok].values]
            beta, *_ = np.linalg.lstsq(A, Y[ok].values, rcond=None)
            resid_var = np.var(Y[ok].values - A @ beta)
            Xt = np.log(har.iloc[start:end].clip(lower=1e-4))
            har_f.iloc[start:end] = np.exp(np.c_[np.ones(len(Xt)), Xt.values] @ beta + resid_var / 2)
        # GARCH(1,1) fit on data up to start, filtered forward with fixed params
        try:
            am = arch_model(r.iloc[:start] * 100, vol="GARCH", p=1, q=1, dist="t", mean="Constant")
            res = am.fit(disp="off")
            am2 = arch_model(r.iloc[:end] * 100, vol="GARCH", p=1, q=1, dist="t", mean="Constant")
            fc = am2.fix(res.params).forecast(horizon=H_VOL, start=start, reindex=False)
            garch_f.iloc[start:end] = np.sqrt(fc.variance.mean(axis=1).values / 1e4 * 252)
        except Exception as e:
            pass
    out["har"] = har_f
    out["garch"] = garch_f
    out = out.iloc[min_train:]
    # rows with all forecasts; 'actual' is NaN for the last H_VOL days (the live forecasts)
    return out.dropna(subset=["naive_21d", "ewma", "har", "garch"])

def score_vol(df):
    df = df.dropna()
    df = df[df.actual > 0.01]   # drop stale-price periods with zero realized vol
    rows = {}
    base = qlike(df.actual, df.naive_21d)
    base_rmse = np.sqrt(np.mean((df.actual - df.naive_21d) ** 2))
    for m in ["naive_21d", "ewma", "har", "garch"]:
        q = qlike(df.actual, df[m]); rm = np.sqrt(np.mean((df.actual - df[m]) ** 2))
        rows[m] = {"QLIKE": q, "RMSE": rm, "QLIKE skill vs naive": 1 - q / base,
                   "RMSE skill vs naive": 1 - rm / base_rmse,
                   "corr": np.corrcoef(df.actual, df[m])[0, 1]}
    return pd.DataFrame(rows).T


# ---------------------------------------------------------------- 2. ranking
def rank_features(px):
    r = np.log(px).diff()
    f = {}
    f["mom_1m"] = np.log(px / px.shift(21))
    f["mom_3m"] = np.log(px / px.shift(63))
    f["mom_6m"] = np.log(px / px.shift(126))
    f["mom_12_1"] = np.log(px.shift(21) / px.shift(252))
    f["rev_5d"] = -np.log(px / px.shift(5))
    f["vol_21d"] = r.rolling(21).std()
    f["dist_200ma"] = px / px.rolling(200).mean() - 1
    f["vol_ratio"] = r.rolling(21).std() / r.rolling(126).std()
    return f

def ranking_backtest(px, min_months=24):
    import lightgbm as lgb
    px = px.dropna(how="all")
    feats = rank_features(px)
    fwd = np.log(px.shift(-H_RANK) / px)
    # rebalance every 21 trading days
    dates = list(px.index[252::H_RANK])
    if dates[-1] != px.index[-1]:
        dates.append(px.index[-1])          # live ranking for today
    rows = []
    for d in dates:
        for t in px.columns:
            x = {k: v.at[d, t] for k, v in feats.items()}
            rows.append({"date": d, "ticker": t, **x, "y": fwd.at[d, t]})
    panel = pd.DataFrame(rows).dropna(subset=list(feats))
    # cross-sectional rank-normalize features and target per date
    fcols = list(feats)
    panel[fcols] = panel.groupby("date")[fcols].rank(pct=True)
    panel["y_rank"] = panel.groupby("date")["y"].rank(pct=True)
    panel = panel[panel.groupby("date")["ticker"].transform("count") >= 3]

    udates = sorted(panel.date.unique())
    res = []
    for i, d in enumerate(udates):
        if i < min_months:
            continue
        # train only on dates whose 21d forward return is fully realized before d
        tr = panel[(panel.date < udates[i - 1]) & panel.y.notna()]
        te = panel[panel.date == d].copy()
        if len(tr) < 60 or te.empty:
            continue
        # ridge on ranks
        A = np.c_[np.ones(len(tr)), tr[fcols].values - 0.5]
        lam = 5.0
        beta = np.linalg.solve(A.T @ A + lam * np.eye(A.shape[1]), A.T @ tr.y_rank.values)
        te["ridge"] = np.c_[np.ones(len(te)), te[fcols].values - 0.5] @ beta
        gbm = lgb.LGBMRegressor(n_estimators=150, learning_rate=0.03, num_leaves=7,
                                min_child_samples=20, subsample=0.8, subsample_freq=1,
                                colsample_bytree=0.8, verbose=-1)
        gbm.fit(tr[fcols], tr.y_rank)
        te["lgbm"] = gbm.predict(te[fcols])
        te["momentum_12_1"] = te["mom_12_1"]
        te["random"] = np.random.default_rng(i).random(len(te))
        res.append(te)
    if not res:
        return None, None
    res = pd.concat(res)
    global LIVE_RANK
    LIVE_RANK = res[res.date == res.date.max()][["date", "ticker", "ridge", "lgbm", "mom_12_1"]]
    res = res.dropna(subset=["y"])
    summ = {}
    for m in ["ridge", "lgbm", "momentum_12_1", "random"]:
        ics, spreads = [], []
        for d, g in res.groupby("date"):
            if g[m].nunique() < 2: continue
            ics.append(spearmanr(g[m], g.y).correlation)
            s = g.sort_values(m)
            spreads.append(s.y.iloc[-1] - s.y.iloc[0])   # best-ranked minus worst-ranked
        ics, spreads = np.array(ics), np.array(spreads)
        summ[m] = {"mean IC": ics.mean(), "IC t-stat": ics.mean() / (ics.std(ddof=1) / np.sqrt(len(ics))),
                   "hit rate (IC>0)": (ics > 0).mean(),
                   "top-minus-bottom / month": spreads.mean(),
                   "periods": len(ics)}
    return pd.DataFrame(summ).T, res


# ---------------------------------------------------------------- 3. drivers
def drivers(px, window=252):
    r = np.log(px).diff()
    out, latest = {}, {}
    for t in [c for c in TARGETS if c in px]:
        facs = [f for f in ["SPY", "UUP", "TLT"] if f in px]
        if t in COPPER and "CPER" in px: facs.append("CPER")
        if t in URANIUM and "SRUUF" in px: facs.append("SRUUF")
        if not facs: continue
        d = r[[t] + facs].dropna()
        betas, r2 = [], []
        for i in range(window, len(d), 5):
            w = d.iloc[i - window:i]
            A = np.c_[np.ones(len(w)), w[facs].values]
            b, *_ = np.linalg.lstsq(A, w[t].values, rcond=None)
            fit = A @ b
            r2.append(1 - np.var(w[t].values - fit) / np.var(w[t].values))
            betas.append(pd.Series(b[1:], index=facs, name=w.index[-1]))
        if not betas: continue
        B = pd.DataFrame(betas); B["R2"] = r2
        out[t] = B
        latest[t] = B.iloc[-1]
    return out, pd.DataFrame(latest).T


# ---------------------------------------------------------------- report
def fig_b64(fig):
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=110, bbox_inches="tight"); plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()

def main(data_dir, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    px = load_prices(data_dir)
    tg = [t for t in TARGETS if t in px]
    px = px.loc[:px[tg].dropna(how="all").index[-1]]
    print("loaded:", {c: f"{px[c].first_valid_index().date()}..{px[c].last_valid_index().date()}" for c in px})
    results = {"tickers": tg}

    # 1. volatility
    vol_tables, vol_series = {}, {}
    for t in tg:
        r = np.log(px[t]).diff().dropna()
        if len(r) < 700: print(f"vol: {t} too short ({len(r)})"); continue
        df = vol_models(r)
        vol_tables[t] = score_vol(df); vol_series[t] = df
        vol_tables[t].to_csv(os.path.join(out_dir, f"vol_{t}.csv"))
    # 2. ranking
    rank_summ, rank_res = None, None
    global LIVE_RANK; LIVE_RANK = pd.DataFrame(columns=['date','ticker','ridge','lgbm','mom_12_1'])
    if rank_summ is not None: rank_summ.to_csv(os.path.join(out_dir, "ranking_summary.csv"))
    # 3. drivers
    drv, drv_latest = drivers(px)
    drv_latest.to_csv(os.path.join(out_dir, "drivers_latest.csv"))

    # latest forecasts
    latest_vol = {t: vol_series[t].iloc[-1][["naive_21d", "ewma", "har", "garch"]].to_dict() for t in vol_series}

    # charts
    imgs = {}
    for t, df in vol_series.items():
        fig, ax = plt.subplots(figsize=(9, 3))
        d = df.dropna().iloc[-750:]
        ax.plot(d.index, d.actual, lw=.7, color="#999", label="realized (next 5d)")
        ax.plot(d.index, d.har, lw=1.2, label="HAR"); ax.plot(d.index, d.garch, lw=1.2, label="GARCH")
        ax.set_title(f"{t}: forecast vs realized annualized volatility"); ax.legend(frameon=False, fontsize=8)
        imgs[f"vol_{t}"] = fig_b64(fig)
    for t, B in drv.items():
        fig, ax = plt.subplots(figsize=(9, 3))
        for c in B.columns.drop("R2"): ax.plot(B.index, B[c], label=f"beta {c}")
        ax2 = ax.twinx(); ax2.plot(B.index, B.R2, color="k", ls=":", label="R²"); ax2.set_ylim(0, 1)
        ax.axhline(0, color="#ccc", lw=.5); ax.set_title(f"{t}: rolling 1-year sensitivities")
        ax.legend(frameon=False, fontsize=8, loc="upper left")
        imgs[f"drv_{t}"] = fig_b64(fig)

    fmt = lambda df: df.to_html(float_format=lambda x: f"{x:.3f}", border=0, classes="t")
    html = ["<html><head><meta charset='utf-8'><style>body{font-family:system-ui;max-width:960px;margin:auto;padding:16px}"
            ".t{border-collapse:collapse;font-size:13px}.t td,.t th{padding:4px 8px;border-bottom:1px solid #ddd;text-align:right}"
            "img{max-width:100%}</style></head><body><h1>Copper & uranium ETF models</h1>"]
    html.append(f"<p>Data: {', '.join(f'{c} ({px[c].first_valid_index().date()} → {px[c].last_valid_index().date()})' for c in px)}</p>")
    html.append("<h2>1. Volatility forecasts (next 5 trading days)</h2><p>Skill &gt; 0 means better than the 21-day trailing-vol baseline. QLIKE is the standard volatility loss.</p>")
    for t, tab in vol_tables.items():
        html.append(f"<h3>{t}</h3>" + fmt(tab) + f"<img src='data:image/png;base64,{imgs[f'vol_{t}']}'>")
    html.append("<h3>Latest forecasts (annualized vol)</h3>" + fmt(pd.DataFrame(latest_vol).T))
    html.append("<h2>2. Cross-sectional ranking (next ~1 month)</h2><p>IC = rank correlation between predicted and realized order each month. "
                "Compare against 12-1 momentum and random.</p>")
    if rank_summ is not None:
        html.append(fmt(rank_summ))
        last = LIVE_RANK.sort_values("ridge", ascending=False).drop(columns="date")
        html.append(f"<h3>Live ranking as of {LIVE_RANK.date.max().date()} (higher = expected to outperform peers)</h3>"
                    + fmt(last.set_index("ticker")))
    html.append("<h2>3. Drivers (rolling 1-year regression of daily returns)</h2>" + fmt(drv_latest))
    for t in drv: html.append(f"<img src='data:image/png;base64,{imgs[f'drv_{t}']}'>")
    html.append("</body></html>")
    with open(os.path.join(out_dir, "report.html"), "w") as f: f.write("\n".join(html))

    print("\n=== VOL ===");  [print(t, "\n", tab.round(3)) for t, tab in vol_tables.items()]
    print("\n=== RANK ===\n", None if rank_summ is None else rank_summ.round(3))
    print("\n=== DRIVERS (latest) ===\n", drv_latest.round(3))
    print("\n=== LIVE VOL ===\n", pd.DataFrame(latest_vol).T.round(3))
    print("\n=== LIVE RANK ===\n", LIVE_RANK.round(3))
    json.dump({"vol": {t: tab.to_dict() for t, tab in vol_tables.items()},
               "live_vol": latest_vol,
               "rank": None if rank_summ is None else rank_summ.to_dict(),
               "live_rank": LIVE_RANK.assign(date=LIVE_RANK.date.astype(str)).to_dict("records"),
               "drivers_latest": drv_latest.to_dict(),
               "drivers_hist": {t: B.assign(date=B.index.astype(str)).to_dict("records") for t, B in drv.items()},
               "vol_hist": {t: df.dropna().iloc[-500:][["actual", "naive_21d", "har", "garch"]]
                                 .assign(date=df.dropna().iloc[-500:].index.astype(str)).to_dict("records")
                            for t, df in vol_series.items()},
               "data_range": {c: [str(px[c].first_valid_index().date()), str(px[c].last_valid_index().date())] for c in px}},
              open(os.path.join(out_dir, "results.json"), "w"), default=float)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
