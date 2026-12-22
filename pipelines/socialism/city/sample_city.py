"""Draw the New York City benchmark samples (Adams 2025, Mamdani 2026) with fixed seeds.

Frames:
  Local laws   every local law of 2025 (Adams) or 2026 (Mamdani) in the Council's Legistar data
               (github.com/jehiah/nyc_legislation), assigned by the date the bill was sent to the mayor,
               so a bill passed by the old Council and sent to Adams in December 2025 counts as his.
  Executive orders  every regular mayoral executive order of the year (raw/eos.json, from fetch_city.py);
               emergency five-day extensions of the jail and shelter emergencies are left out.
  Rules        every adopted rule on rules.cityofnewyork.us (raw/rules.json) adopted during the mayor's
               year, taken as an effective date 30 days later: Feb 1 2025 – Jan 31 2026 for Adams,
               Feb 1 2026 onward for Mamdani.
Sizes: 17 executive orders (or all, if fewer), 17 local laws and 16 rules per mayor.
Usage: python sample_city.py <path to nyc_legislation checkout>
"""
import glob
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEEDS = {"Adams": 20261225, "Mamdani": 20261226}


def laws(repo):
    out = {"Adams": [], "Mamdani": []}
    for f in sorted(glob.glob(f"{repo}/introduction/202[2-6]/*.json")):
        d = json.load(open(f))
        ll = d.get("LocalLaw") or ""
        if not ll.startswith(("2025/", "2026/")):
            continue
        hist = d.get("History", [])
        sent = [h["Date"] for h in hist if (h.get("Action") or "").startswith("Sent to Mayor")]
        acts = [h.get("Action") or "" for h in hist]
        sent = sent[-1][:10] if sent else d["EnactmentDate"][:10]
        mayor = "Mamdani" if sent >= "2026-01-01" else "Adams"
        how = ("Enacted over mayor's veto" if "Overridden by Council" in acts else
               "Signed by mayor" if "Signed Into Law by Mayor" in acts else "Became law unsigned")
        out[mayor].append({"local_law": ll, "file": d["File"], "name": d["Name"], "title": d["Title"],
                           "summary": d.get("Summary") or "", "enacted": d["EnactmentDate"][:10], "sent": sent,
                           "how": how, "url": f"https://intro.nyc/local-laws/{ll[:4]}-{int(ll[5:])}"})
    # Adams' year is local laws sent to him in 2025 (or late 2024 and enacted in 2025)
    out["Adams"] = [x for x in out["Adams"] if x["enacted"] >= "2025-01-01"]
    return out


def main(repo):
    frames = laws(repo)
    eos = json.load(open(HERE / "raw/eos.json")) if (HERE / "raw/eos.json").exists() else []
    rules = json.load(open(HERE / "raw/rules.json")) if (HERE / "raw/rules.json").exists() else []
    window = {"Adams": ("2025-02-01", "2026-01-31"), "Mamdani": ("2026-02-01", "2027-12-31")}
    sample = {}
    for mayor, seed in SEEDS.items():
        f_laws = sorted(frames[mayor], key=lambda x: x["local_law"])
        f_eos = sorted([e for e in eos if e["mayor"] == mayor], key=lambda e: e["number"])
        lo, hi = window[mayor]
        f_rules = sorted([r for r in rules if r.get("effective") and lo <= r["effective"] <= hi], key=lambda r: (r["effective"], r["title"]))
        # one generator per type (seed, seed+1, seed+2), so each draw is independent of the other frames
        pick = lambda frame, k, off: [dict(x, draw=i + 1, frame_size=len(frame), seed=seed + off)
                                      for i, x in enumerate(random.Random(seed + off).sample(frame, min(k, len(frame))))]
        sample[mayor] = {"eos": pick(f_eos, 17, 0), "laws": pick(f_laws, 17, 1), "rules": pick(f_rules, 16, 2),
                         "frame_sizes": {"eos": len(f_eos), "laws": len(f_laws), "rules": len(f_rules)}}
        print(mayor, sample[mayor]["frame_sizes"])
    (HERE / "sample.json").write_text(json.dumps(sample, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
