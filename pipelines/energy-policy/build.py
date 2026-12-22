"""Turn the raw downloads and hand-kept tables into the dashboard's CSVs.

Outputs (dashboards/energy-policy/data/):
  series.csv     long table: id, tech, measure, date, value  (every plotted series)
  series_meta.csv one row per series: label, unit, frequency, source, how it was built
  imports.csv    monthly import value by product and supplier group ($ million)
  events.csv     the dated policy events
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import record_refresh, source_dir, write_csv  # noqa: E402

NAME = "energy-policy"
RAW = Path(__file__).resolve().parent / "raw"
SRC = source_dir(NAME)

META = []   # rows for series_meta.csv
PARTS = []  # frames for series.csv


def add(sid, tech, measure, df, label, unit, freq, source, how):
    df = df.dropna(subset=["value"]).copy()
    if df.empty:
        print(f"  (skipped {sid}: no data)")
        return
    df["id"], df["tech"], df["measure"] = sid, tech, measure
    PARTS.append(df[["id", "tech", "measure", "date", "value"]])
    META.append(dict(id=sid, tech=tech, measure=measure, label=label, unit=unit, frequency=freq,
                     source=source, how=how, first=df["date"].min(), last=df["date"].max()))


def raw(name):
    p = RAW / name
    return json.loads(p.read_text()) if p.exists() else None


def month(s):
    """'2012-5', '2012-05' or '2012-05-01' -> '2012-05-01'."""
    try:
        y, m = str(s).split("-")[:2]
        return f"{int(y):04d}-{int(m):02d}-01"
    except Exception:  # noqa: BLE001
        return None


def additions():
    g = raw("eia_generators.json")
    if not g:
        return
    df = pd.DataFrame(g["rows"])
    df["mw"] = pd.to_numeric(df["mw"], errors="coerce")
    df["date"] = df["start"].map(month)
    df = df.dropna(subset=["date", "mw"])
    names = {"SUN": ("pv", "pv_add", "Utility-scale solar added"),
             "MWH": ("bess", "bess_add", "Battery storage added"),
             "NG": ("gas", "gas_add", "Gas-fired capacity added")}
    full = pd.date_range("2000-01-01", f"{g['period']}-01", freq="MS").strftime("%Y-%m-%d")
    for code, (tech, sid, label) in names.items():
        m = df[df.code == code].groupby("date")["mw"].sum().reindex(full, fill_value=0)
        out = pd.DataFrame({"date": m.index, "value": m.values.round(1)})
        add(sid, tech, "deployment", out, label, "MW per month", "monthly",
            "EIA-860M via EIA API (electricity/operating-generator-capacity)",
            f"Sum of nameplate capacity of generators still operating in the {g['period']} inventory, by "
            "first month of operation. Units later retired are absent, so older gas additions are understated.")


def eia_simple(name, sid, tech, measure, label, unit, scale, source):
    rows = raw(f"eia_{name}.json")
    if not rows:
        return
    df = pd.DataFrame(rows)
    df["date"] = df["period"].map(month)
    df["value"] = pd.to_numeric(df["value"], errors="coerce") * scale
    df = df.groupby("date", as_index=False)["value"].mean().round(3)
    add(sid, tech, measure, df, label, unit, "monthly", source, "")


def generation():
    rows = raw("eia_generation.json")
    if not rows:
        return
    df = pd.DataFrame(rows)
    df["gwh"] = pd.to_numeric(df["gwh"], errors="coerce")
    df["date"] = df["period"].map(month)
    w = df.pivot_table(index="date", columns="fuel", values="gwh", aggfunc="sum").sort_index()
    if "ALL" not in w:
        return
    tot = w["ALL"]
    if "NG" in w:
        add("gas_share", "gas", "deployment",
            pd.DataFrame({"date": w.index, "value": (100 * w["NG"] / tot).round(2).values}),
            "Gas share of U.S. electricity generation", "% of generation", "monthly",
            "EIA Electric Power Monthly via EIA API", "Natural gas generation divided by total generation, all sectors.")
    sol = "TSN" if "TSN" in w and w["TSN"].notna().sum() > 24 else ("SUN" if "SUN" in w else None)
    if sol:
        add("solar_share", "pv", "deployment",
            pd.DataFrame({"date": w.index, "value": (100 * w[sol] / tot).round(2).values}),
            "Solar share of U.S. electricity generation", "% of generation", "monthly",
            "EIA Electric Power Monthly via EIA API",
            "All solar including small-scale rooftop" if sol == "TSN" else "Utility-scale solar only")


GROUPS = {
    "China": ["CHINA", "HONG KONG", "MACAU"],
    "Cambodia, Malaysia, Thailand, Vietnam": ["CAMBODIA", "MALAYSIA", "THAILAND", "VIETNAM"],
    "India, Indonesia, Laos": ["INDIA", "INDONESIA", "LAOS"],
    "Africa": ["ETHIOPIA", "KENYA", "NIGERIA", "DJIBOUTI", "GHANA", "EGYPT", "SOUTH AFRICA", "MOROCCO", "TANZANIA",
               "RWANDA", "UGANDA", "TUNISIA", "ALGERIA", "SENEGAL", "COTE D", "MAURITIUS", "NAMIBIA", "ZAMBIA", "TOGO"],
    "Other Asia": ["KOREA, SOUTH", "JAPAN", "TAIWAN", "PHILIPPINES", "SINGAPORE", "TURKEY", "SRI LANKA", "BANGLADESH",
                   "PAKISTAN", "OMAN", "SAUDI ARABIA", "UNITED ARAB EMIRATES", "ISRAEL", "BRUNEI", "BURMA", "MONGOLIA"],
    "Mexico and Canada": ["MEXICO", "CANADA"],
}


def group(name):
    n = str(name).upper()
    for g, keys in GROUPS.items():
        if any(n.startswith(k) for k in keys):
            return g
    return "All others"


def imports():
    rows = raw("census_imports.json")
    if not rows:
        return None
    df = pd.DataFrame(rows)
    # 8541406015 ("SOLAR CELLS,CRYSLN SILIC PHOTV ASSMB MODS OR PANLS", 2019-21) is modules; earlier
    # downloads filed it with cells because of the abbreviated description.
    df.loc[df["code"] == "8541406015", "product"] = "pv_modules"
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df["qty"] = pd.to_numeric(df["qty"], errors="coerce")
    df["date"] = df["time"].map(month)
    # Countries only: Census also returns a "-" total row and regional groupings (codes below 1000 or with X).
    c = df[df.cty_code.str.fullmatch(r"\d{4}") & (pd.to_numeric(df.cty_code, errors="coerce") >= 1000)].copy()
    c["group"] = c["cty"].map(group)
    byg = (c.groupby(["product", "date", "group"], as_index=False)["value"].sum())
    byg["value_musd"] = (byg["value"] / 1e6).round(2)
    out = byg.drop(columns="value")
    labels = {"pv_modules": ("pv", "Solar module imports"), "pv_cells": ("pv", "Solar cell imports"),
              "liion": ("bess", "Lithium-ion battery imports")}
    for prod, (tech, label) in labels.items():
        t = c[c["product"] == prod].groupby("date")["value"].sum()
        if t.empty:
            continue
        add(f"{prod}_imp", tech, "supply", pd.DataFrame({"date": t.index, "value": (t / 1e6).round(1).values}),
            label, "$ million per month", "monthly", "U.S. Census Bureau international trade API",
            "General imports, customs value, all countries.")
        ch = c[(c["product"] == prod) & (c["group"] == "China")].groupby("date")["value"].sum().reindex(t.index, fill_value=0)
        add(f"{prod}_china", tech, "supply", pd.DataFrame({"date": t.index, "value": (100 * ch / t).round(1).values}),
            f"{label}: share from China", "% of import value", "monthly",
            "U.S. Census Bureau international trade API", "China including Hong Kong and Macau.")
        if prod.startswith("pv"):
            se = c[(c["product"] == prod) & (c["group"] == GROUPS_KEY_SEA)].groupby("date")["value"].sum().reindex(t.index, fill_value=0)
            add(f"{prod}_sea", tech, "supply", pd.DataFrame({"date": t.index, "value": (100 * se / t).round(1).values}),
                f"{label}: share from Cambodia, Malaysia, Thailand and Vietnam", "% of import value", "monthly",
                "U.S. Census Bureau international trade API", "")
        # Unit value, where Census reports quantity in watts.
        sub = c[(c["product"] == prod) & c["unit"].astype(str).str.upper().isin(["W", "WTS", "WATTS"])]
        if not sub.empty:
            u = sub.groupby("date")[["value", "qty"]].sum()
            u = u[u.qty > 0]
            add(f"{prod}_uv", tech, "price", pd.DataFrame({"date": u.index, "value": (u.value / u.qty).round(3).values}),
                f"{label}: average value per watt", "$ per watt", "monthly",
                "U.S. Census Bureau international trade API",
                "Import value divided by reported watts; an import price, not an installed cost.")
    return out


GROUPS_KEY_SEA = "Cambodia, Malaysia, Thailand, Vietnam"


def hand_tables():
    c = pd.read_csv(SRC / "costs.csv")
    for sid, g in c.groupby("series"):
        df = pd.DataFrame({"date": g["year"].astype(int).astype(str) + "-07-01", "value": g["value"]})
        add(sid, g["tech"].iloc[0], "price", df, "Lithium-ion battery pack price (BNEF survey average)",
            "$ per kWh", "annual", "BloombergNEF annual battery price surveys (press releases)",
            "Average across all segments, as published in each year's survey (real dollars of that year).")
    m = pd.read_csv(SRC / "manufacturing.csv")
    for sid, g in m.groupby("series"):
        add(sid, g["tech"].iloc[0], "supply", g[["date", "value"]], "U.S. solar module manufacturing capacity",
            "GW per year", "point estimates", "SEIA/Wood Mackenzie US Solar Market Insight", "Nameplate factory capacity.")


def main():
    additions()
    eia_simple("henry_hub", "hh_price", "gas", "price", "Henry Hub natural gas spot price", "$ per MMBtu", 1,
               "EIA natural gas spot prices via EIA API")
    eia_simple("lng_exports", "lng_exports", "gas", "supply", "U.S. LNG exports", "Bcf per month", 1 / 1000,
               "EIA natural gas exports via EIA API")
    generation()
    imp = imports()
    hand_tables()

    series = pd.concat(PARTS, ignore_index=True).sort_values(["id", "date"])
    write_csv(series, NAME, "series.csv")
    write_csv(pd.DataFrame(META), NAME, "series_meta.csv")
    if imp is not None:
        write_csv(imp, NAME, "imports.csv")
    ev = pd.read_csv(SRC / "events.csv").sort_values("date")
    write_csv(ev, NAME, "events.csv")
    gen = raw("eia_generators.json")
    record_refresh(NAME, ["EIA API v2", "U.S. Census international trade API", "BloombergNEF", "SEIA/Wood Mackenzie"],
                   note="EIA and Census series refresh monthly; policy events and hand tables are edited by hand.",
                   inventory_month=(gen or {}).get("period"),
                   series=len(META), events=len(ev))


if __name__ == "__main__":
    main()
