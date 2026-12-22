"""Download the raw inputs for the Raw Materials of New Energy dashboard into pipelines/minerals/raw/.

Sources (all public, no keys needed):
  * USGS Data Series 140, historical statistics for each mineral (annual, ~1900 onward; xlsx)
  * USGS Mineral Commodity Summaries data releases on ScienceBase (latest five years; csv)
  * FRED: IMF monthly metal prices and US CPI (fredgraph.csv, no API key)
  * World Bank Commodity Price Data ("Pink Sheet"), monthly history (xlsx)
A failed download is logged and skipped; the previous copy in raw/ is kept.
"""
import json, os, re, sys, time
from pathlib import Path
import requests

RAW = Path(__file__).resolve().parent / "raw"
UA = {"User-Agent": "Mozilla/5.0 (weighing-the-evidence data pipeline; github.com/nathanbarber213/weighing-the-evidence)"}

DS140 = ["lithium", "cobalt", "nickel", "graphite", "manganese", "vanadium", "beryllium", "tungsten", "niobium",
         "helium", "hafnium", "zirconium", "rare-earths", "copper", "aluminum", "silver", "silicon", "tellurium",
         "gallium", "germanium", "indium", "tantalum", "iron-and-steel", "iron-ore", "cement", "zinc", "tin",
         "molybdenum", "platinum-group-metals", "chromium"]
MCS_LABELS = ["LITHIUM", "COBALT", "NICKEL", "GRAPHITE (NATURAL)", "MANGANESE", "VANADIUM", "BERYLLIUM", "TUNGSTEN",
              "NIOBIUM (COLUMBIUM)", "HELIUM", "ZIRCONIUM AND HAFNIUM", "RARE EARTHS", "COPPER", "ALUMINUM", "SILVER",
              "SILICON", "TELLURIUM", "GALLIUM", "GERMANIUM", "INDIUM", "TANTALUM", "IRON AND STEEL", "IRON ORE", "CEMENT",
              "ZINC", "TIN", "MOLYBDENUM", "CHROMIUM"]
SCIENCEBASE = {"mcs2026": "69837e43b66b01367d7ec7c7", "mcs2026_salient": "69837ec8b66b01367d7ec7d9",
               "mcs2025_world": "6798fd34d34ea8c18376e8ee"}
FRED = ["PCOPPUSDM", "PALUMUSDM", "PNICKUSDM", "PZINCUSDM", "PTINUSDM", "PLEADUSDM", "PIORECRUSDM", "PURANUSDM",
        "PCOBAUSDM", "PLITHUSDM", "PMOLYUSDM", "CPIAUCNS", "INDPRO", "PALLFNFINDEXM", "PMETAINDEXM"]

class _Log(list):
    # print each line as it is logged, so a slow step shows up in the run log
    def append(self, line):
        print(line, flush=True)
        super().append(line)

log = _Log()
def get(url, dest, **kw):
    for i in range(2):
        try:
            r = requests.get(url, headers=UA, timeout=60, allow_redirects=True, **kw)
            if r.status_code == 200 and len(r.content) > 200:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(r.content)
                log.append(f"ok    {dest.relative_to(RAW)}  {len(r.content):,} B  <- {r.url.split('api_key=')[0]}")
                return r
            err = f"HTTP {r.status_code}, {len(r.content)} B"
        except Exception as e:
            err = repr(e)[:120]
        time.sleep(3 * (i + 1))
    log.append(f"FAIL  {dest.relative_to(RAW)}  {err}  <- {url.split('api_key=')[0]}")

# USGS releases (DS140 workbooks, Mineral Commodity Summaries) are fixed once published, so files already in
# raw/ are reused; set FULL_REFRESH=1 to download them again. ScienceBase can be very slow.
FULL = os.environ.get("FULL_REFRESH") == "1"
have = lambda folder, n=1: not FULL and folder.is_dir() and len([f for f in folder.iterdir() if f.is_file()]) >= n


def usgs(only=()):
    for m in ([] if "mcs-only" in only else DS140):
        # the usgs.gov media page links to the workbook on S3
        dest = RAW / "ds140" / f"{m}.xlsx"
        if dest.exists() and not FULL:
            log.append(f"keep  ds140/{m}.xlsx (already downloaded)"); continue
        try:
            page = requests.get(f"https://www.usgs.gov/media/files/{m}-historical-statistics-data-series-140", headers=UA, timeout=60).text
            link = re.search(r'href="(https://[^"]+?\.xlsx)"', page)
            if link: get(link.group(1), dest)
            else: log.append(f"FAIL  ds140/{m}: no xlsx link on page")
        except Exception as e:
            log.append(f"FAIL  ds140/{m}: {e!r}"[:200])
        time.sleep(0.5)
    for tag, item in SCIENCEBASE.items():
        if have(RAW / "mcs" / tag):
            log.append(f"keep  mcs/{tag} (already downloaded)"); continue
        try:
            j = requests.get(f"https://www.sciencebase.gov/catalog/item/{item}?format=json", headers=UA, timeout=60).json()
            files = j.get("files", []) + [f for a in j.get("facets", []) for f in a.get("files", [])]
            kids = requests.get(f"https://www.sciencebase.gov/catalog/items?parentId={item}&format=json&max=50&fields=files,title",
                                headers=UA, timeout=60).json().get("items", [])
            for k in kids: files += k.get("files", [])
            (RAW / "mcs").mkdir(parents=True, exist_ok=True)
            (RAW / "mcs" / f"{tag}_item.json").write_text(json.dumps({"item": j, "children": kids}, indent=1)[:2_000_000])
            for f in files:
                name = f.get("name", "")
                if re.search(r"\.(csv|zip|xlsx)$", name, re.I) and f.get("size", 0) < 60_000_000:
                    get(f.get("downloadUri") or f.get("url"), RAW / "mcs" / tag / name)
        except Exception as e:
            log.append(f"FAIL  sciencebase {tag}: {e!r}"[:200])
    # per-mineral MCS 2022 and 2024 releases (salient statistics and world production) bridge the years
    # between the end of each DS140 workbook and the latest summaries
    for year in (2022, 2024):
        if have(RAW / "mcs" / f"mcs{year}", 2 * len(MCS_LABELS)):
            log.append(f"keep  mcs/mcs{year} (already downloaded)"); continue
        for label in MCS_LABELS:
            title = f"Mineral Commodity Summaries {year} - {label} Data Release"
            try:
                j = requests.get("https://www.sciencebase.gov/catalog/items", headers=UA, timeout=60,
                                 params={"q": title, "format": "json", "fields": "title,files", "max": 5}).json()
                hit = next((it for it in j.get("items", []) if it.get("title", "").strip().lower() == title.lower()), None)
                if not hit:
                    log.append(f"FAIL  mcs{year} {label}: not found"); continue
                for f in hit.get("files", []):
                    if f.get("name", "").lower().endswith(".csv"):
                        get(f.get("downloadUri") or f.get("url"), RAW / "mcs" / f"mcs{year}" / f["name"])
            except Exception as e:
                log.append(f"FAIL  mcs{year} {label}: {e!r}"[:200])
            time.sleep(0.3)


def live():
    """Sources that update monthly or more often: FRED, BLS CPI, World Bank."""
    key = os.environ.get("FRED_API_KEY")
    if key:
        for s in FRED:
            get(f"https://api.stlouisfed.org/fred/series/observations?series_id={s}&api_key={key}&file_type=json",
                RAW / "fred" / f"{s}.json")
    else:
        log.append("skip  fred: no FRED_API_KEY secret (uranium and IMF prices need it)")
    # US CPI-U annual averages from BLS (no key; v1 allows 10 years per request)
    try:
        rows = []
        for start in range(1913, time.gmtime().tm_year + 1, 10):
            r = requests.post("https://api.bls.gov/publicAPI/v1/timeseries/data/", headers={**UA, "Content-type": "application/json"},
                              data=json.dumps({"seriesid": ["CUUR0000SA0"], "startyear": str(start), "endyear": str(start + 9)}), timeout=60)
            rows += [d for d in r.json()["Results"]["series"][0]["data"]]
            time.sleep(1)
        (RAW / "bls").mkdir(parents=True, exist_ok=True)
        (RAW / "bls" / "cpi_u.json").write_text(json.dumps(rows))
        log.append(f"ok    bls/cpi_u.json  {len(rows)} months")
    except Exception as e:
        log.append(f"FAIL  bls cpi: {e!r}"[:200])
    try:
        page = requests.get("https://www.worldbank.org/en/research/commodity-markets", headers=UA, timeout=60).text
        m = re.search(r'href="([^"]*CMO-Historical-Data-Monthly\.xlsx)"', page)
        url = m.group(1) if m else None
        if url and url.startswith("/"): url = "https://www.worldbank.org" + url
        if url: get(url, RAW / "worldbank" / "CMO-Historical-Data-Monthly.xlsx")
        else: log.append("FAIL  worldbank: link not found on commodity-markets page")
    except Exception as e:
        log.append(f"FAIL  worldbank: {e!r}"[:200])


def main():
    live()
    usgs(set(sys.argv[1:]))
    (RAW / "fetch_log.txt").write_text("\n".join(log) + "\n")
    print("\n".join(log))
    print(sum(l.startswith("ok") for l in log), "ok,", sum(l.startswith("FAIL") for l in log), "failed")

if __name__ == "__main__":
    main()
