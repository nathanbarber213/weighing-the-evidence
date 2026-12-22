"""Ancient Near East literature pipeline.

Sources (pipelines/ane-literature/sources/, hand-curated with a source link on every row):
  texts.csv      one row per text
  datings.csv    date ranges per text and per scholarly camp (negative years = BCE)
  parallels.csv  one row per proposed parallel between an ANE text and a Hebrew Bible text, scored 1-5
  elements.csv   point-by-point comparison for each parallel
  directions.csv scholarly views on the direction of influence for each parallel (one row per view,
                 exactly one marked "majority"), with who holds it and a source
This script checks the files, then writes them to dashboards/ane-literature/data/ together with
order.csv: for each parallel and each dating camp of the biblical text, which text came first.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import record_refresh, source_dir, write_csv  # noqa: E402

NAME = "ane-literature"
STRENGTH = {1: "Common theme", 2: "Shared motif", 3: "Close parallel", 4: "Specific correspondence", 5: "Likely direct use"}
CAMPS = ["Traditional", "Mainstream critical", "Alternative scholarly"]
VIEWS = {"older_to_bible_direct": "Older text → Bible (direct use)",
         "older_to_bible_indirect": "Older tradition → Bible (indirect)",
         "shared_tradition": "Shared tradition (neither copied the other)",
         "bible_first": "Biblical text or tradition came first"}
STANDING = ["majority", "minority", "historical"]


def load():
    src = source_dir(NAME)
    return [pd.read_csv(src / f) for f in ("texts.csv", "datings.csv", "parallels.csv", "elements.csv", "directions.csv")]


def check(texts, dat, par, el, dirs):
    ids = set(texts.id)
    errors = []
    errors += [f"dating for unknown text {t}" for t in set(dat.text_id) - ids]
    errors += [f"parallel {r.id} has unknown text" for r in par.itertuples() if r.ane_text not in ids or r.bible_text not in ids]
    errors += [f"elements for unknown parallel {p}" for p in set(el.parallel_id) - set(par.id)]
    errors += [f"{r.text_id} {r.camp}: from after to" for r in dat.itertuples() if r.from_year > r.to_year]
    errors += [f"parallel {r.id}: strength {r.strength} not 1-5" for r in par.itertuples() if r.strength not in STRENGTH]
    bible = set(texts[texts.corpus == "Hebrew Bible"].id)
    errors += [f"{t}: missing camp {c}" for t in bible for c in CAMPS[:2] if not ((dat.text_id == t) & (dat.camp == c)).any()]
    errors += [f"parallel {p} has no elements" for p in set(par.id) - set(el.parallel_id)]
    errors += [f"direction for unknown parallel {p}" for p in set(dirs.parallel_id) - set(par.id)]
    errors += [f"{r.parallel_id}: unknown view {r.view}" for r in dirs.itertuples() if r.view not in VIEWS]
    errors += [f"{r.parallel_id}: unknown standing {r.standing}" for r in dirs.itertuples() if r.standing not in STANDING]
    nmaj = dirs[dirs.standing == "majority"].groupby("parallel_id").size()
    errors += [f"parallel {p} needs exactly one majority view" for p in par.id if nmaj.get(p, 0) != 1]
    if errors:
        raise SystemExit("Data problems:\n  " + "\n  ".join(errors))


def order(par, dat):
    rows = []
    for r in par.itertuples():
        a = dat[(dat.text_id == r.ane_text) & (dat.camp != "Still copied")]
        ane_from = a.from_year.min()
        for b in dat[dat.text_id == r.bible_text].itertuples():
            if r.ane_by < b.from_year:
                o = "Ancient Near East text first"
            elif ane_from > b.to_year:
                o = "Hebrew Bible text first"
            else:
                o = "Overlapping dates"
            rows.append(dict(parallel_id=r.id, camp=b.camp, bible_from=b.from_year, bible_to=b.to_year,
                             ane_from=ane_from, ane_by=r.ane_by, order=o))
    return pd.DataFrame(rows)


def main():
    texts, dat, par, el, dirs = load()
    check(texts, dat, par, el, dirs)
    par["strength_label"] = par.strength.map(STRENGTH)
    dirs["view_label"] = dirs.view.map(VIEWS)
    major = dirs[dirs.standing == "majority"].set_index("parallel_id")
    par["main_view"] = par.id.map(major.view)
    par["main_view_label"] = par.id.map(major.view_label)
    par["bible_first_argued"] = par.id.isin(dirs[dirs.view == "bible_first"].parallel_id)
    # could the biblical text be older? not if the older text is attested before the earliest date any camp gives it
    bmin = dat.groupby("text_id").from_year.min()
    par["older_attested_first"] = par.ane_by < par.bible_text.map(bmin)
    deg = pd.concat([par.ane_text, par.bible_text]).value_counts()
    texts["links"] = texts.id.map(deg).fillna(0).astype(int)
    span = dat[dat.camp != "Still copied"].groupby("text_id").agg(earliest=("from_year", "min"), latest=("to_year", "max"))
    texts = texts.join(span, on="id")
    # unproven theories of contact between traditions: hand-curated, each with a case for and against
    th = pd.read_csv(source_dir(NAME) / "theories.csv")
    STATUS = ["Widely held, still debated", "Debated", "Speculative", "Doubted by most", "Largely rejected"]
    assert th.status.isin(STATUS).all(), set(th.status) - set(STATUS)
    assert th.related.fillna("").isin(["", *par.id]).all(), "theory links to an unknown parallel"
    assert th.sources.str.startswith("http").all()
    th["status_rank"] = th.status.map(STATUS.index)
    th["related_title"] = th.related.map(par.set_index("id").title)
    th = th.sort_values(["status_rank", "title"])
    for df, f in [(texts, "texts.csv"), (dat, "datings.csv"), (par, "parallels.csv"), (el, "elements.csv"),
                  (order(par, dat), "order.csv"), (dirs, "directions.csv"), (th, "theories.csv")]:
        write_csv(df, NAME, f)
    record_refresh(NAME, ["Hand-curated texts, dates and parallels with a source link on every row (sources/*.csv)"],
                   note=f"{len(texts)} texts, {len(par)} parallels, {len(el)} compared elements.")


if __name__ == "__main__":
    main()
