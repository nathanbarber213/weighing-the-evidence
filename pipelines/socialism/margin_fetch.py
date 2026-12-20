"""Margin text for the socialism page: real passages from the sampled executive orders and agency rules.

Reads dashboards/socialism/data/actions.csv, looks each modern executive order and significant rule up
in the Federal Register API, and keeps a short passage: an order's opening section, a rule's SUMMARY.
Federal government works are public domain. Writes dashboards/socialism/data/margin.json.

Runs on GitHub's runner (the Federal Register is not reachable from every machine). Any lookup that
fails is skipped; the page falls back to titles and standard opening clauses for anything missing.
"""
import json
import re
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "dashboards/socialism/data/margin.json"
API = "https://www.federalregister.gov/api/v1"
S = requests.Session()
S.headers["User-Agent"] = "weighing-the-evidence margin text (github.com/nathanbarber213/weighing-the-evidence)"
MAX_EACH = 45


def get(url, **params):
    for wait in (0, 2, 6):
        time.sleep(wait)
        try:
            r = S.get(url, params=params, timeout=30)
            if r.status_code == 200:
                return r
        except requests.RequestException:
            pass
    return None


def clip(text, n=520):
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= n:
        return text
    cut = text[:n]
    stop = max(cut.rfind(". "), cut.rfind("; "))
    return (cut[: stop + 1] if stop > n * 0.5 else cut.rsplit(" ", 1)[0]) + " …"


def eo_passage(raw):
    """The order's first numbered section, else the text after the authority clause."""
    raw = re.sub(r"<[^>]+>", " ", raw)
    m = re.search(r"(Sec(?:tion|\.)\s*1\.\s.*?)(?=Sec(?:tion|\.)\s*2\.|$)", raw, re.S)
    if m:
        return clip(m.group(1))
    m = re.search(r"(By the authority vested in me.*)", raw, re.S)
    return clip(m.group(1)) if m else None


def main():
    a = pd.read_csv(ROOT / "dashboards/socialism/data/actions.csv")
    a = a[a.group == "Modern"]
    out = []

    eos = a[a.type == "Executive order"].copy()
    eos["num"] = eos.action.str.extract(r"EO (\d+)")[0]
    for _, r in eos.dropna(subset=["num"]).head(MAX_EACH).iterrows():
        res = get(f"{API}/documents.json", **{"conditions[executive_order_numbers][]": r.num,
                                                "conditions[presidential_document_type][]": "executive_order",
                                                "fields[]": ["title", "raw_text_url", "executive_order_number"]})
        hits = res.json().get("results", []) if res else []
        if not hits or not hits[0].get("raw_text_url"):
            continue
        txt = get(hits[0]["raw_text_url"])
        passage = eo_passage(txt.text) if txt else None
        if passage:
            out.append({"kind": "eo", "head": f"Executive Order {r.num}", "title": hits[0]["title"], "text": passage})
        time.sleep(0.5)

    rules = a[a.type == "Significant rule"]
    for _, r in rules.head(MAX_EACH).iterrows():
        m = re.search(r"federalregister\.gov/d/([\w-]+)", str(r.source))
        if m:
            res = get(f"{API}/documents/{m.group(1)}.json", **{"fields[]": ["title", "abstract", "agencies", "action"]})
            doc = res.json() if res else None
        else:
            res = get(f"{API}/documents.json", **{"conditions[term]": r.action, "conditions[type][]": "RULE",
                                                    "fields[]": ["title", "abstract", "agencies", "action"], "per_page": 1})
            hits = res.json().get("results", []) if res else []
            doc = hits[0] if hits else None
        if doc and doc.get("abstract"):
            agency = ", ".join(x.get("name") or x.get("raw_name", "") for x in (doc.get("agencies") or [])[:1])
            out.append({"kind": "rule", "head": agency.upper() or "AGENCY RULE", "title": doc["title"],
                        "action": (doc.get("action") or "Final rule.").strip(), "text": clip(doc["abstract"])})
        time.sleep(0.5)

    print(f"margin text: {sum(o['kind'] == 'eo' for o in out)} executive orders, {sum(o['kind'] == 'rule' for o in out)} rules")
    if out:
        OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
