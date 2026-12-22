"""Download the raw series for the energy-policy dashboard into pipelines/energy-policy/raw/.

Sources
  EIA API v2 (needs EIA_API_KEY):
    - electricity/operating-generator-capacity  : every operating utility-scale generator (>= 1 MW)
      for solar (SUN), batteries (MWH) and natural gas (NG), with its first month of operation
    - natural-gas/pri/fut                        : Henry Hub spot price (RNGWHHD), monthly
    - natural-gas/move/expc                      : U.S. LNG exports (N9133US2), monthly
    - electricity/electric-power-operational-data: U.S. generation by fuel, monthly
  U.S. Census international trade API (needs CENSUS_API_KEY, free from api.census.gov/data/key_signup.html):
    - imports by country of solar modules, solar cells and lithium-ion batteries, monthly

Each source is written to its own raw file. If a download fails, the previous raw file is kept
so the dashboard keeps its last good values, and the failure is printed in the run log.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

RAW = Path(__file__).resolve().parent / "raw"
RAW.mkdir(exist_ok=True)
EIA = "https://api.eia.gov/v2/"
KEY = os.environ.get("EIA_API_KEY", "")
CENSUS = "https://api.census.gov/data/timeseries/intltrade/imports/"
CKEY = os.environ.get("CENSUS_API_KEY", "")
FAIL: list[str] = []


def log(*a):
    print(*a, flush=True)


def get(url: str, params: list[tuple[str, str]], tries: int = 3, timeout: int = 90):
    q = url + "?" + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            with urllib.request.urlopen(q, timeout=timeout) as r:
                body = r.read()
            if not body:
                return None
            try:
                return json.loads(body)
            except ValueError:
                txt = body[:300].decode("utf-8", "replace")
                for k in (KEY, CKEY):
                    if k:
                        txt = txt.replace(k, "***")
                log(f"    non-JSON reply: {' '.join(txt.split())}")
                return "ERROR"
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            for k in (KEY, CKEY):
                if k:
                    msg = msg.replace(k, "***")
            log(f"    try {i + 1} failed: {msg[:200]}")
            time.sleep(3 * (i + 1))
    return "ERROR"


def eia(route: str, params: list[tuple[str, str]], page: int = 5000) -> list[dict] | None:
    rows, offset = [], 0
    while True:
        p = [("api_key", KEY), *params, ("length", str(page)), ("offset", str(offset))]
        d = get(EIA + route + "/data/", p)
        if d == "ERROR" or not d:
            return None
        resp = d.get("response", {})
        batch = resp.get("data", [])
        rows += batch
        total = int(resp.get("total", len(rows)) or 0)
        if len(batch) < page or len(rows) >= total:
            return rows
        offset += page


def save(name: str, rows) -> None:
    (RAW / name).write_text(json.dumps(rows))
    log(f"  saved raw/{name} ({len(rows)} rows)")


def capacity():
    log("EIA generator inventory")
    d = get(EIA + "electricity/operating-generator-capacity/data/",
            [("api_key", KEY), ("frequency", "monthly"), ("sort[0][column]", "period"),
             ("sort[0][direction]", "desc"), ("length", "1")])
    if d in ("ERROR", None) or not d["response"]["data"]:
        FAIL.append("EIA inventory (latest period)")
        return
    latest = d["response"]["data"][0]["period"]
    log(f"  latest inventory month {latest}")
    out = {"period": latest, "rows": []}
    for code in ("SUN", "MWH", "NG"):
        rows = eia("electricity/operating-generator-capacity",
                   [("frequency", "monthly"), ("start", latest), ("end", latest),
                    ("data[]", "nameplate-capacity-mw"), ("data[]", "operating-year-month"),
                    ("facets[energy_source_code][]", code)])
        if rows is None:
            FAIL.append(f"EIA inventory {code}")
            return
        log(f"  {code}: {len(rows)} generators")
        for r in rows:
            out["rows"].append({"code": code, "mw": r.get("nameplate-capacity-mw"),
                                "start": r.get("operating-year-month"),
                                "tech": r.get("technology"), "state": r.get("stateid")})
    save("eia_generators.json", out)


def simple(name: str, route: str, series: str):
    log(f"EIA {name}")
    rows = eia(route, [("frequency", "monthly"), ("data[]", "value"),
                       ("facets[series][]", series), ("start", "2000-01")])
    if not rows:
        FAIL.append(f"EIA {name}")
        return
    save(f"eia_{name}.json", [{"period": r["period"], "value": r["value"], "units": r.get("units")} for r in rows])


def generation():
    log("EIA generation by fuel")
    f = get(EIA + "electricity/electric-power-operational-data/facet/fueltypeid/", [("api_key", KEY)])
    if f not in ("ERROR", None):
        ids = {x["id"]: x.get("name") for x in f["response"]["facets"]}
        log("  fuel ids: " + ", ".join(f"{k}={v}" for k, v in sorted(ids.items()))[:900])
    rows = eia("electricity/electric-power-operational-data",
               [("frequency", "monthly"), ("data[]", "generation"), ("facets[location][]", "US"),
                ("facets[sectorid][]", "99"), ("facets[fueltypeid][]", "ALL"),
                ("facets[fueltypeid][]", "NG"), ("facets[fueltypeid][]", "SUN"),
                ("facets[fueltypeid][]", "TSN"), ("start", "2001-01")])
    if not rows:
        FAIL.append("EIA generation")
        return
    save("eia_generation.json", [{"period": r["period"], "fuel": r["fueltypeid"], "gwh": r["generation"]} for r in rows])


# Census commodity codes. Before 2022 solar cells and modules sat in HS 8541.40 with LEDs and other
# photosensitive devices, so the 10-digit statistical lines for solar are used; from 2022 HS 2022 gave
# them their own 6-digit headings (8541.42 cells, 8541.43 modules).
PRODUCTS = [
    ("pv_modules", "HS10", "8541406020", 2013, 2017),
    ("pv_modules", "HS6", "854143", 2022, None),
    ("pv_cells", "HS10", "8541406030", 2013, 2017),
    ("pv_cells", "HS6", "854142", 2022, None),
    ("liion", "HS6", "850760", 2013, None),
]


def imports():
    log("Census imports")
    if not CKEY:
        log("::warning::CENSUS_API_KEY not set: the Census trade API requires a key, so imports are skipped.")
        return
    old = RAW / "census_imports.json"
    have = json.loads(old.read_text()) if old.exists() else []
    done = {(r["product"], r["time"][:4]) for r in have}
    this_year = date.today().year
    out = [r for r in have if int(r["time"][:4]) < this_year - 1]   # refetch the last two years
    for product, lvl, code, y0, y1 in PRODUCTS:
        for y in range(y0, (y1 or this_year) + 1):
            if (product, str(y)) in done and y < this_year - 1:
                continue
            d = get(CENSUS + "hs", [("get", "CTY_CODE,CTY_NAME,GEN_VAL_MO,GEN_QY1_MO,UNIT_QY1"),
                                    ("COMM_LVL", lvl), ("I_COMMODITY", code),
                                    ("time", f"from {y}-01 to {y}-12"), ("key", CKEY)])
            if d == "ERROR":
                FAIL.append(f"Census {product} {code} {y}")
                if sum(f.startswith("Census") for f in FAIL) >= 3 and len(out) == len([r for r in have if int(r["time"][:4]) < this_year - 1]):
                    log("  three Census failures and no successes: stopping the Census step")
                    break
                continue
            if not d:
                log(f"  {product} {code} {y}: no data")
                continue
            h = d[0]
            n = 0
            for row in d[1:]:
                r = dict(zip(h, row))
                out.append({"product": product, "code": code, "time": r["time"],
                            "cty_code": r["CTY_CODE"], "cty": r["CTY_NAME"],
                            "value": r["GEN_VAL_MO"], "qty": r.get("GEN_QY1_MO"), "unit": r.get("UNIT_QY1")})
                n += 1
            log(f"  {product} {code} {y}: {n} rows")
            time.sleep(0.5)
    # Mid-2018 to 2021: the 10-digit statistical lines for solar were renumbered, so fetch every line under
    # 8541.40.60 and sort cells from modules by Census's own short description.
    for y in (2018, 2019, 2020, 2021):
        if any(p in done for p in (("pv_modules", str(y)), ("pv_cells", str(y)))):
            continue
        d = get(CENSUS + "hs", [("get", "CTY_CODE,CTY_NAME,GEN_VAL_MO,GEN_QY1_MO,UNIT_QY1,I_COMMODITY,I_COMMODITY_SDESC"),
                                ("COMM_LVL", "HS10"), ("I_COMMODITY", "8541406*"),
                                ("time", f"from {y}-01 to {y}-12"), ("key", CKEY)])
        if d in ("ERROR", None):
            FAIL.append(f"Census solar lines {y}")
            continue
        h = d[0]
        rows = [dict(zip(h, r)) for r in d[1:]]
        descs = sorted({(r["I_COMMODITY"], r["I_COMMODITY_SDESC"]) for r in rows})
        log(f"  solar lines {y}: " + "; ".join(f"{c} {t}" for c, t in descs))
        for r in rows:
            t = r["I_COMMODITY_SDESC"].upper()
            if "LIGHT" in t or "LED" in t.split() or "DIODE" in t:
                continue
            prod = "pv_modules" if any(k in t for k in ("MODULE", "PANEL", "MODS", "PANLS")) else ("pv_cells" if "CELL" in t else None)
            if prod:
                out.append({"product": prod, "code": r["I_COMMODITY"], "time": r["time"], "cty_code": r["CTY_CODE"],
                            "cty": r["CTY_NAME"], "value": r["GEN_VAL_MO"], "qty": r.get("GEN_QY1_MO"),
                            "unit": r.get("UNIT_QY1")})
        log(f"  solar lines {y}: {len(rows)} rows")
    if out:
        save("census_imports.json", out)


def main():
    if KEY:
        for step in (capacity,
                     lambda: simple("henry_hub", "natural-gas/pri/fut", "RNGWHHD"),
                     lambda: simple("lng_exports", "natural-gas/move/expc", "N9133US2"),
                     generation):
            try:
                step()
            except Exception as e:  # noqa: BLE001
                FAIL.append(f"{getattr(step, '__name__', 'step')}: {e}")
    else:
        log("::warning::EIA_API_KEY not set: skipping EIA downloads; keeping previous raw files.")
    try:
        imports()
    except Exception as e:  # noqa: BLE001
        FAIL.append(f"Census: {e}")
    if FAIL:
        log("::warning::Some downloads failed and kept their previous values: " + "; ".join(FAIL))


if __name__ == "__main__":
    sys.exit(main())
