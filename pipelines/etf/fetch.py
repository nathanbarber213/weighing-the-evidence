"""Download full daily history (OHLC + adjusted close) from Yahoo Finance into data/<TICKER>.csv.
Usage: python fetch.py [TICKER,TICKER,...]   (default: every ticker the models use)"""
import json, os, sys, time, urllib.request
import pandas as pd

ETFS = "COPX COPA ICOP CPER URA URNM LIT LITP REMX SETM PICK GRID".split()
DRIVERS = "SPY UUP TLT SRUUF".split()
PROXIES = "ETN HUBB POWL GEV VRT BWXT LEU SMR OKLO".split()
ALL = ETFS + DRIVERS + PROXIES

def fetch(t, out="data"):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1=0&period2=9999999999&interval=1d&events=div,split"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for i in range(3):
        try:
            d = json.load(urllib.request.urlopen(req, timeout=30))["chart"]["result"][0]; break
        except Exception:
            if i == 2: raise
            time.sleep(3)
    ts = pd.to_datetime(d["timestamp"], unit="s").normalize()
    q = d["indicators"]["quote"][0]; adj = d["indicators"]["adjclose"][0]["adjclose"]
    df = pd.DataFrame({"Date": ts, "Open": q["open"], "High": q["high"], "Low": q["low"],
                       "Close": q["close"], "Adj Close": adj, "Volume": q["volume"]}).dropna(subset=["Close"])
    df = df.drop_duplicates("Date", keep="last")
    os.makedirs(out, exist_ok=True)
    df.to_csv(f"{out}/{t}.csv", index=False)
    return df

if __name__ == "__main__":
    tick = sys.argv[1].split(",") if len(sys.argv) > 1 else ALL
    for t in tick:
        df = fetch(t)
        print(t, len(df), df.Date.iloc[0].date(), df.Date.iloc[-1].date(), round(df["Close"].iloc[-1], 2))
        time.sleep(0.4)
