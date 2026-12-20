"""Download one freely licensed photo per mineral from Wikipedia/Wikimedia Commons for the page margins.

Writes dashboards/minerals/images/<id>.<ext> (about 300 px wide) and images.json with the credit and license
for each. Only images under a free license (Creative Commons, Free Art License, GFDL or public domain) are used. Existing images are kept,
so this only downloads what is missing (delete a file to refresh it).
"""
import json, re, time
from pathlib import Path
import requests

OUT = Path(__file__).resolve().parents[2] / "dashboards" / "minerals" / "images"
UA = {"User-Agent": "weighing-the-evidence/1.0 (github.com/nathanbarber213/weighing-the-evidence; data pipeline)"}
PAGES = {"lithium": "Lithium", "cobalt": "Cobalt", "nickel": "Nickel", "graphite": "Graphite", "manganese": "Manganese",
         "vanadium": "Vanadium", "beryllium": "Beryllium", "tungsten": "Tungsten", "niobium": "Niobium", "helium": "Helium",
         "hafnium": "Hafnium", "zirconium": "Zirconium", "rare-earths": "Neodymium", "copper": "Copper",
         "aluminum": "Aluminium", "silver": "Silver", "silicon": "Silicon", "tellurium": "Tellurium", "gallium": "Gallium",
         "germanium": "Germanium", "indium": "Indium", "tantalum": "Tantalum", "molybdenum": "Molybdenum",
         "chromium": "Chromium", "tin": "Tin", "zinc": "Zinc", "iron-ore": "Hematite", "uranium": "Uraninite",
         "iron-and-steel": "Steel", "cement": "Portland cement"}
LABEL = {"rare-earths": "Rare earths (neodymium)", "iron-ore": "Iron ore (hematite)", "uranium": "Uranium (uraninite)",
         "iron-and-steel": "Steel", "cement": "Cement"}

def api(params):
    """English Wikipedia API with polite retries (it answers 429 or an HTML page when rate-limited)."""
    for i in range(5):
        r = requests.get("https://en.wikipedia.org/w/api.php", headers=UA, timeout=30,
                         params={**params, "format": "json", "maxlag": 5})
        try:
            if r.status_code == 200:
                return r.json()
        except ValueError:
            pass
        time.sleep(5 * (i + 1))
    raise RuntimeError(f"Wikipedia API failed: HTTP {r.status_code}")


def strip(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html or "")).strip()

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    meta_path = OUT / "images.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    for mid, title in PAGES.items():
        if mid in meta and (OUT / meta[mid]["file"]).exists():
            continue
        try:
            q = api({"action": "query", "titles": title, "prop": "pageimages", "piprop": "name", "redirects": 1})
            page = next(iter(q["query"]["pages"].values()))
            fname = page.get("pageimage")
            if not fname:
                print("no image", mid); continue
            # the English Wikipedia API also answers for files hosted on Commons
            info = api({"action": "query", "titles": f"File:{fname}", "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 300})
            fp = next(iter(info["query"]["pages"].values()))
            if "imageinfo" not in fp:
                print("no imageinfo", mid, fname); continue
            ii = fp["imageinfo"][0]; em = ii.get("extmetadata", {})
            lic = em.get("LicenseShortName", {}).get("value", "")
            if not re.search(r"CC|Public domain|PD|FAL|Free Art|GFDL", lic, re.I):
                print("skip license", mid, lic); continue
            thumb = ii.get("thumburl") or ii["url"]
            ext = Path(thumb.split("?")[0]).suffix.lower() or ".jpg"
            if ext not in (".jpg", ".jpeg", ".png", ".webp"):
                ext = ".png"
            for i in range(4):
                img = requests.get(thumb, headers=UA, timeout=60)
                if img.status_code == 200: break
                time.sleep(5 * (i + 1))
            img.raise_for_status()
            (OUT / f"{mid}{ext}").write_bytes(img.content)
            meta[mid] = {"file": f"{mid}{ext}", "label": LABEL.get(mid, title), "title": fname,
                         "artist": strip(em.get("Artist", {}).get("value", "")) or "Unknown",
                         "license": lic, "license_url": em.get("LicenseUrl", {}).get("value", ""),
                         "page": ii.get("descriptionurl", "")}
            print("ok", mid, lic)
        except Exception as e:
            print("FAIL", mid, repr(e)[:120])
        time.sleep(2)
    meta_path.write_text(json.dumps(meta, indent=1, ensure_ascii=False))

if __name__ == "__main__":
    main()
