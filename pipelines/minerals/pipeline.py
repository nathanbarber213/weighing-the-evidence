"""Raw Materials of New Energy: build the dashboard's CSVs from the files fetch.py downloaded.

Annual series (1900 onward)
  * USGS Data Series 140 gives each mineral's unit value (nominal and in 1998 dollars) and world production.
  * Later years are spliced on from USGS Mineral Commodity Summaries (MCS 2026 and MCS 2025) or, for the
    exchange-traded metals, from World Bank annual averages. Splices use growth rates from the overlap year,
    so a change in price definition doesn't create a jump; spliced years are flagged.
  * Real prices are in 2025 US dollars, deflated with the US CPI-U (BLS).
Monthly series (1960 onward): World Bank "Pink Sheet" prices for the traded metals, also in 2025 dollars.
Technology links: sources/tech_map.csv (hand-kept, with a source per row).
"""
import json, re, sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import record_refresh, write_csv  # noqa: E402

NAME = "minerals"
RAW = HERE / "raw"
BASE = 2025

# id: (display name, MCS commodity, preferred MCS price row (regex), World Bank column)
MINERALS = {
    "lithium": ("Lithium", "Lithium", None, None),
    "cobalt": ("Cobalt", "Cobalt", None, None),
    "nickel": ("Nickel", "Nickel", "metric ton", "Nickel"),
    "graphite": ("Graphite (natural)", "Graphite (Natural)", "Flake", None),
    "manganese": ("Manganese", "Manganese", None, None),
    "vanadium": ("Vanadium", "Vanadium", None, None),
    "beryllium": ("Beryllium", "Beryllium", None, None),
    "tungsten": ("Tungsten", "Tungsten", None, None),
    "niobium": ("Niobium", "Niobium (Columbium)", None, None),
    "helium": ("Helium", "Helium", None, None),
    "hafnium": ("Hafnium", "Hafnium", None, None),
    "zirconium": ("Zirconium", "Zirconium", None, None),
    "rare-earths": ("Rare earths", "Rare Earths", "NdPr", None),
    "copper": ("Copper", "Copper", None, "Copper"),
    "aluminum": ("Aluminum", "Aluminum", None, "Aluminum"),
    "silver": ("Silver", "Silver", None, "Silver"),
    "silicon": ("Silicon", "Silicon", "Silicon metal", None),
    "tellurium": ("Tellurium", "Tellurium", None, None),
    "gallium": ("Gallium", "Gallium", None, None),
    "germanium": ("Germanium", "Germanium", "metal", None),
    "indium": ("Indium", "Indium", None, None),
    "tantalum": ("Tantalum", "Tantalum", None, None),
    "molybdenum": ("Molybdenum", "Molybdenum", None, None),
    "chromium": ("Chromium", "Chromium", None, None),
    "tin": ("Tin", "Tin", None, "Tin"),
    "zinc": ("Zinc", "Zinc", None, "Zinc"),
    "iron-ore": ("Iron ore", "Iron Ore", None, "Iron ore, cfr spot"),
    "iron-and-steel": ("Steel", "Iron And Steel", None, None),
    "cement": ("Cement", "Cement", None, None),
}
SHEET = {"iron-and-steel": "Steel"}
# per-mineral MCS 2022/2024 files: file code, preferred price column (regex), preferred world-production row (regex)
SMALL = {"lithium": ("lithi", None, None), "cobalt": ("cobal", None, None), "nickel": ("nicke", None, None),
         "graphite": ("graph", "Flake", None), "manganese": ("manga", None, None), "vanadium": ("vanad", None, None),
         "beryllium": ("beryl", None, None), "tungsten": ("tungs", None, None), "niobium": ("niobi", None, None),
         "helium": ("heliu", None, None), "hafnium": ("zirco", "Hf", "hafnium"), "zirconium": ("zirco", "sponge", "zircon"),
         "rare-earths": ("raree", "Nd2O3", None), "copper": ("coppe", "US", "Mine"), "aluminum": ("alum", None, None),
         "silver": ("silve", None, None), "silicon": ("simet", "Si_", "silicon metal"), "tellurium": ("tellu", "US", None),
         "gallium": ("galli", "High", None), "germanium": ("germa", "Metal", None), "indium": ("indiu", None, None),
         "tantalum": ("tanta", None, None), "molybdenum": ("molyb", None, None), "chromium": ("chrom", None, None),
         "tin": ("tin", "NY", None), "zinc": ("zinc", None, None), "iron-ore": ("feore", None, "usable"),
         "iron-and-steel": ("feste", None, "Raw steel"), "cement": ("cemen", None, "Cement production")}
UNIT_COL = {"t": 1, "kt": 1e3, "kg": 1e-3, "mmt": 1e6, "mt": 1e6}
UNIT_T = {"metric tons": 1, "thousand metric tons": 1e3, "million metric tons": 1e6, "kilograms": 1e-3,
          "thousand kilograms": 1, "million cubic meters": None}


def num(s):
    return pd.to_numeric(pd.Series(s).astype(str).str.replace(",", "").str.extract(r"(-?\d+\.?\d*)")[0], errors="coerce")


# ---------------------------------------------------------------- inputs
def cpi():
    rows = json.loads((RAW / "bls" / "cpi_u.json").read_text())
    d = pd.DataFrame(rows)
    d = d[d.period.str.match(r"M(0[1-9]|1[0-2])$")]
    d["year"] = d.year.astype(int); d["month"] = d.period.str[1:].astype(int); d["cpi"] = pd.to_numeric(d.value, errors="coerce")
    d = d.dropna(subset=["cpi"])
    d = d.drop_duplicates(["year", "month"]).sort_values(["year", "month"])
    annual = d.groupby("year").cpi.mean()
    return annual, d.set_index(["year", "month"]).cpi


def ds140(mid):
    path = RAW / "ds140" / f"{mid}.xlsx"
    x = pd.ExcelFile(path)
    d = pd.read_excel(x, SHEET.get(mid, x.sheet_names[0]), header=None)
    hi = next(i for i in range(25) if str(d.iloc[i, 0]).strip().lower() == "year")
    hdr = [re.sub(r"\s+", " ", str(h)).strip().lower() for h in d.iloc[hi]]
    body = d.iloc[hi + 1:].copy(); body.columns = range(len(hdr))
    body = body[pd.to_numeric(body[0], errors="coerce").notna()]
    col = lambda f: next((i for i, h in enumerate(hdr) if f(h)), None)
    real = col(lambda h: "unit value" in h and "98" in h)
    worlds = [i for i, h in enumerate(hdr) if h.startswith("world") and "production" in h]
    w = next((i for i in worlds if "mine" in hdr[i]), next((i for i in worlds if "content" in hdr[i]), worlds[0] if worlds else None))
    out = pd.DataFrame({"year": num(body[0]).astype(int).values})
    out["real98"] = num(body[real]).values if real is not None else np.nan
    out["world"] = num(body[w]).values if w is not None else np.nan
    unit = str(d.iloc[2, 0]).strip("[] ").split("unless")[0].replace("All values are in ", "").replace("All values in ", "").replace("All quantities in ", "")
    return out, unit.strip(" ,"), (hdr[w] if w is not None else None)


def mcs_prices(m, commodity, pref):
    s = m[(m.Commodity == commodity) & (m.Statistics == "Price")]
    if s.empty:
        return pd.Series(dtype=float), None
    details = list(dict.fromkeys(s.Statistics_detail))
    pick = next((x for x in details if pref and re.search(pref, x, re.I)), details[0])
    s = s[s.Statistics_detail == pick]
    return pd.Series(num(s.Value).values, index=s.Year.astype(int).values).dropna(), pick


def mcs_world(m, w25, commodity):
    s = m[(m.Commodity == commodity) & m.Country.str.contains("World total", na=False)
          & ~m.Statistics_detail.str.contains("Reserve|capacity", case=False, na=False)]
    out = {}
    if not s.empty:
        det = list(dict.fromkeys(s.Statistics_detail))
        pick = next((x for x in det if "mine" in x.lower()), det[0])
        s = s[s.Statistics_detail == pick]
        for r in s.itertuples():
            f = UNIT_T.get(str(r.Unit).strip().lower())
            v = num([r.Value]).iloc[0]
            if f and pd.notna(v):
                out[int(r.Year)] = v * f
    # MCS 2025 world file adds 2023
    c = w25[(w25.COMMODITY.str.lower() == commodity.split(" (")[0].lower()) & w25.COUNTRY.str.contains("World total", na=False)
            & ~w25.TYPE.str.contains("capacity|reserve", case=False, na=False)]
    if not c.empty:
        r = c.iloc[0]; f = UNIT_T.get(str(r.UNIT_MEAS).strip().lower())
        v = num([r.PROD_2023]).iloc[0]
        if f and pd.notna(v) and 2023 not in out:
            out[2023] = v * f
    return pd.Series(out, dtype=float).sort_index()


def small_mcs(mid):
    """Prices and world totals from the per-mineral MCS 2022 and 2024 files, newest release winning."""
    code, pcol, wrow = SMALL.get(mid, (None, None, None))
    prices, world = [], {}
    if not code:
        return [], {}
    for yr in (2022, 2024):
        f = RAW / "mcs" / f"mcs{yr}" / f"mcs{yr}-{code}_salient.csv"
        if f.exists():
            d = pd.read_csv(f, encoding="utf-8-sig", dtype=str)
            cols = [c for c in d.columns if c.lower().startswith("price")]
            c = next((c for c in cols if pcol and re.search(pcol, c, re.I)), cols[0] if cols else None)
            if c:
                yrs = num(d.Year)
                ok = yrs.notna().values
                prices.append(pd.Series(num(d[c]).values[ok], index=yrs[ok].astype(int).values).dropna())
        f = RAW / "mcs" / f"mcs{yr}" / f"mcs{yr}-{code}_world.csv"
        if f.exists():
            d = pd.read_csv(f, encoding="utf-8-sig", dtype=str)
            tot = d[d.Country.str.contains("World total", na=False)
                    & ~d.Type.str.contains("capacity|reserve|clinker", case=False, na=False)]
            if wrow:
                pref = tot[tot.Type.str.contains(wrow, case=False, na=False)]
                tot = pref if len(pref) else tot
            if tot.empty:
                continue
            r = tot.iloc[0]
            for c in d.columns:
                m = re.match(r"Prod_([a-z]+)_(?:est_)?(\d{4})$", c, re.I)
                if m and m.group(1).lower() in UNIT_COL:
                    v = num([r[c]]).iloc[0]
                    if pd.notna(v):
                        world[int(m.group(2))] = v * UNIT_COL[m.group(1).lower()]
    return prices, world


def chain(series_list):
    """Join price series from successive releases (oldest first) on growth rates at their overlaps."""
    out = pd.Series(dtype=float)
    for s in series_list:
        s = s.dropna()
        if s.empty:
            continue
        if out.empty:
            out = s.copy(); continue
        over = sorted(set(out.index) & set(s.index))
        if over:
            y = over[-1]
            out = pd.concat([out[out.index <= y], s[s.index > y] * out[y] / s[y]]).sort_index()
        else:
            out = pd.concat([out, s[s.index > out.index.max()]]).sort_index()
    return out


def worldbank():
    d = pd.read_excel(RAW / "worldbank" / "CMO-Historical-Data-Monthly.xlsx", "Monthly Prices", header=None)
    hi = next(i for i in range(12) if str(d.iloc[i, 1]).strip().startswith("Crude oil"))
    names = [str(v).strip() for v in d.iloc[hi]]
    units = [str(v).strip() for v in d.iloc[hi + 1]]
    body = d.iloc[hi + 2:]
    body = body[body[0].astype(str).str.match(r"^\d{4}M\d{2}$")]
    out = []
    for name in ["Aluminum", "Copper", "Lead", "Tin", "Nickel", "Zinc", "Iron ore, cfr spot", "Silver", "Platinum", "Gold"]:
        j = names.index(name)
        s = pd.DataFrame({"date": body[0].values, "price": pd.to_numeric(body[j], errors="coerce").values})
        s["metal"] = name.split(",")[0]; s["unit"] = units[j].strip("()")
        out.append(s)
    w = pd.concat(out).dropna(subset=["price"])
    w["year"] = w.date.str[:4].astype(int); w["month"] = w.date.str[5:].astype(int)
    return w


def extend_levels(base: pd.Series, ext: pd.Series):
    """World production is reported on the same basis by DS140 and MCS, so later MCS years are appended as levels.
    Only if the two disagree by a wide margin (a different basis or unit) are the later years rescaled."""
    base = base.dropna(); ext = ext.dropna()
    if base.empty:
        return ext.copy(), set(ext.index), None
    later = ext[ext.index > base.index.max()]
    if later.empty:
        return base, set(), None
    over = sorted(set(base.index) & set(ext.index))
    if over:
        y = over[-1]; ratio = base[y] / ext[y]
        scale = 1 if 0.8 < ratio < 1.25 else ratio
    else:
        y = base.index.max(); ratio = base[y] / later.iloc[0]
        scale = 1 if 0.25 < ratio < 4 else ratio
    add = later * scale
    return pd.concat([base, add]).sort_index(), set(add.index), y


def splice(base: pd.Series, ext: pd.Series):
    """Extend `base` past its last year with the growth rates of `ext`, linked at the latest overlapping year."""
    base = base.dropna(); ext = ext.dropna()
    if base.empty:
        return ext.copy(), set(ext.index), None
    over = sorted(set(base.index) & set(ext.index))
    if not over or ext[ext.index > base.index.max()].empty:
        return base, set(), None
    y = over[-1]
    add = ext[ext.index > base.index.max()] * (base[y] / ext[y])
    return pd.concat([base, add]).sort_index(), set(add.index), y


# ---------------------------------------------------------------- build
def main():
    annual_cpi, monthly_cpi = cpi()
    cpi_base = annual_cpi[BASE]
    m = pd.read_csv(RAW / "mcs" / "mcs2026" / "MCS2026_Commodities_Data.csv", encoding="latin-1")
    w25 = pd.read_csv(RAW / "mcs" / "mcs2025_world" / "MCS2025_World_Data.csv", encoding="latin-1")
    w25.columns = [c.replace("\ufeff", "").replace("ï»¿", "").strip() for c in w25.columns]
    wb = worldbank()
    wb_annual = wb.groupby(["metal", "year"]).price.mean()

    rows, meta = [], []
    for mid, (label, commodity, pref, wbname) in MINERALS.items():
        d, unit, wcol = ds140(mid)
        d = d.groupby("year").last()      # a few workbooks repeat a year (revised rows): keep the later one
        # real price in BASE dollars: DS140 1998 dollars rebased with CPI
        price = d.real98 * cpi_base / annual_cpi[1998]
        price_src = "USGS DS140"
        if wbname:                       # traded metal: extend with World Bank annual averages (deflated)
            ext = wb_annual.loc[wbname.split(",")[0]]
            ext = ext[ext.index <= BASE] * cpi_base / annual_cpi.reindex(ext[ext.index <= BASE].index)
            price2, added, link = splice(price, ext); ext_src = "World Bank"
            pdetail = f"World Bank {wbname} price"
        else:
            ext26, pdetail = mcs_prices(m, commodity, pref)
            older, _ = small_mcs(mid)
            ext = chain(older + [ext26])
            ext = ext * cpi_base / annual_cpi.reindex(ext.index)
            price2, added, link = splice(price, ext); ext_src = "USGS MCS 2026"
        world = d.world
        _, wsmall = small_mcs(mid)
        wext = pd.Series({**wsmall, **mcs_world(m, w25, commodity).to_dict()}, dtype=float).sort_index()
        world2, wadded, wlink = extend_levels(world, wext)
        years = sorted(set(price2.dropna().index) | set(world2.dropna().index))
        for y in years:
            rows.append(dict(mineral=mid, year=y, price=price2.get(y, np.nan), price_src=ext_src if y in added else price_src,
                             world=world2.get(y, np.nan), world_src="USGS MCS" if y in wadded else "USGS DS140"))
        meta.append(dict(mineral=mid, name=label, unit=unit, world_series=wcol, recent_price_series=pdetail,
                         price_link_year=link, world_link_year=wlink))

    # optional: uranium from FRED (IMF monthly) when the FRED key is configured
    fu = RAW / "fred" / "PURANUSDM.json"
    if fu.exists():
        o = pd.DataFrame(json.loads(fu.read_text())["observations"])
        o["year"] = o.date.str[:4].astype(int); o["v"] = pd.to_numeric(o.value, errors="coerce")
        u = o.groupby("year").v.mean() * 2204.62           # $/lb U3O8 -> $/t
        u = u[u.index <= BASE] * cpi_base / annual_cpi.reindex(u[u.index <= BASE].index)
        rows += [dict(mineral="uranium", year=y, price=v, price_src="IMF via FRED", world=np.nan, world_src="") for y, v in u.items()]
        meta.append(dict(mineral="uranium", name="Uranium", unit="metric tons U3O8 (price only)", world_series=None,
                         recent_price_series="IMF uranium spot price", price_link_year=None, world_link_year=None))

    ann = pd.DataFrame(rows)
    ann = ann[(ann.year >= 1900) & (ann.year <= BASE)]
    meta = pd.DataFrame(meta)

    # ---------------- growth and concentration summary
    tm = pd.read_csv(HERE / "sources" / "tech_map.csv")
    summ = []
    for r in meta.itertuples():
        a = ann[ann.mineral == r.mineral].set_index("year")
        p, w = a.price.dropna(), a.world.dropna()
        def cagr(s, y0, y1):
            if y0 in s.index and y1 in s.index and s[y0] > 0:
                return (s[y1] / s[y0]) ** (1 / (y1 - y0)) - 1
            return np.nan
        wl = w.index.max() if len(w) else None
        pl = p.index.max() if len(p) else None
        summ.append(dict(mineral=r.mineral, name=r.name,
                         groups="|".join(sorted(set(tm[tm.mineral == r.mineral].group))),
                         price_latest=p.iloc[-1] if len(p) else np.nan, price_year=pl,
                         price_vs_2000=(p[pl] / p[2000] - 1) if len(p) and 2000 in p.index else np.nan,
                         price_vs_2015=(p[pl] / p[2015] - 1) if len(p) and 2015 in p.index else np.nan,
                         price_pctile=(p < p.iloc[-1]).mean() if len(p) > 20 else np.nan,
                         world_latest=w.iloc[-1] if len(w) else np.nan, world_year=wl,
                         world_cagr_10=cagr(w, wl - 10, wl) if wl else np.nan,
                         world_cagr_prev=cagr(w, wl - 30, wl - 10) if wl else np.nan,
                         price_from=p.index.min() if len(p) else None, world_from=w.index.min() if len(w) else None))
    summ = pd.DataFrame(summ)

    # top producer share from MCS 2026 world production by country (latest year, mine production when given)
    prod = []
    for mid, (label, commodity, _, _) in MINERALS.items():
        s = m[(m.Commodity == commodity) & m.Section.str.startswith("World", na=False) & (m.Statistics == "Production")]
        if s.empty: continue
        det = [x for x in dict.fromkeys(s.Statistics_detail) if "capacity" not in x.lower()]
        if not det: continue
        pick = next((x for x in det if "mine" in x.lower()), det[0]).split(":")[0]
        s = s[s.Statistics_detail.str.startswith(pick)]     # "Mine production" and "Mine production: rounded" (the total)
        yr = s.Year.astype(int).max(); s = s[s.Year.astype(int) == yr].copy()
        s["v"] = num(s.Value).values
        tot = s[s.Country.str.contains("World total", na=False)].v.dropna()
        c = s[~s.Country.str.contains("World|Other", na=False)].dropna(subset=["v"]).sort_values("v", ascending=False)
        if c.empty or tot.empty or not tot.iloc[0]: continue
        for rank, cr in enumerate(c.head(3).itertuples(), 1):
            prod.append(dict(mineral=mid, year=yr, basis=pick.split(":")[0], rank=rank, country=cr.Country.strip(), share=cr.v / tot.iloc[0]))
    prod = pd.DataFrame(prod)
    top = prod[prod["rank"] == 1].set_index("mineral")
    summ["top_country"] = summ.mineral.map(top.country); summ["top_share"] = summ.mineral.map(top.share)

    # ---------------- technology-group indexes (geometric mean of each mineral's index, 2000-04 = 100)
    def index(col, start=1960, need=0.6):
        out = []
        for g, gm in tm[tm.weight >= 2].groupby("group"):
            mins = [x for x in gm.mineral.unique() if x in set(ann.mineral)]
            piv = ann[ann.mineral.isin(mins)].pivot_table(index="year", columns="mineral", values=col)
            piv = piv[piv.index >= start]
            basev = piv.loc[2000:2004].mean()
            idx = np.log(piv / basev * 100)
            ok = idx.notna().sum(axis=1) >= max(2, need * len(mins))
            gi = np.exp(idx[ok].mean(axis=1))
            out += [dict(group=g, year=y, value=v, n=int(idx.loc[y].notna().sum()), of=len(mins)) for y, v in gi.items()]
        return pd.DataFrame(out)

    gi = index("price").assign(measure="Real price")
    gw = index("world").assign(measure="World production")
    groups = pd.concat([gi, gw])

    # ---------------- monthly World Bank, real
    wb = wb[wb.year >= 1960].copy()
    wb["cpi"] = [monthly_cpi.get((y, mth), np.nan) for y, mth in zip(wb.year, wb.month)]
    wb["cpi"] = wb.cpi.ffill()
    wb["real"] = wb.price * cpi_base / wb.cpi
    wb["date"] = pd.to_datetime(dict(year=wb.year, month=wb.month, day=1)).dt.strftime("%Y-%m-%d")
    monthly = wb[["metal", "date", "unit", "price", "real"]]

    write_csv(ann.round(4), NAME, "annual.csv")
    write_csv(meta, NAME, "minerals.csv")
    write_csv(summ.round(5), NAME, "summary.csv")
    write_csv(groups.round(3), NAME, "groups.csv")
    write_csv(prod.round(4), NAME, "producers.csv")
    write_csv(tm, NAME, "tech_map.csv")
    write_csv(monthly.round(3), NAME, "monthly.csv")
    log = (RAW / "fetch_log.txt").read_text()
    record_refresh(NAME, ["USGS Data Series 140 (historical statistics)", "USGS Mineral Commodity Summaries 2025 and 2026 data releases",
                          "World Bank Commodity Price Data (Pink Sheet)", "US CPI-U (BLS)"] + (["IMF uranium price via FRED"] if fu.exists() else []),
                   note=f"{len(meta)} minerals; prices in {BASE} dollars; World Bank monthly data through {monthly.date.max()[:7]}.",
                   failed_downloads=sum(l.startswith("FAIL") for l in log.splitlines()))


if __name__ == "__main__":
    main()
