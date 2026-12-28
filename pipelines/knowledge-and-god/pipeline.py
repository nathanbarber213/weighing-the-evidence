"""Knowledge and God pipeline.

Sources (pipelines/knowledge-and-god/sources/, hand-curated with a source link on every row):
  questions.csv     the questions every position is asked
  positions.csv     one row per position on God, with its answer to each question
  arguments.csv     well-known arguments for and against, eight each, tagged by the kind of support they need
  standards.csv     theories of what justifies belief; for each kind of support, 2 = admitted, 1 = with caution, 0 = not
  surveys.csv       PhilPapers 2020 and Pew 2023-24 figures, as published
  correlations.csv  correlations with theism among philosophers, as published by PhilPapers

The weight an argument has under a standard is computed, never typed in: see weight() below.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import record_refresh, source_dir, write_csv  # noqa: E402

NAME = "knowledge-and-god"
ANSWERS = {"Yes", "No", "Varies", "Open", "N/A"}
KINDS = {"a_priori": "Reasoning", "empirical": "Observation", "experience": "Personal experience",
         "testimony": "Testimony", "practical": "Practical stakes"}


def weight(kinds: list[str], std) -> str:
    """Rule: if the standard fully admits every kind of support the argument needs, it counts;
    if it admits none of them, it does not count; anything in between counts in part."""
    v = [int(getattr(std, k)) for k in kinds]
    return "Counts" if min(v) == 2 else "Does not count" if max(v) == 0 else "Counts in part"


def read(f):
    return pd.read_csv(source_dir(NAME) / f, keep_default_na=False)


def main():
    qs, pos, arg, std = (read(f) for f in ("questions.csv", "positions.csv", "arguments.csv", "standards.csv"))
    sur, cor = read("surveys.csv"), read("correlations.csv")
    for q in qs.id:
        assert set(pos[q]) <= ANSWERS, f"{q}: unexpected answer {set(pos[q]) - ANSWERS}"
    pos[list(qs.id)] = pos[list(qs.id)].replace("N/A", "Does not arise")   # pandas would read "N/A" back as missing
    for df, name in ((pos, "positions"), (arg, "arguments"), (std, "standards"), (sur, "surveys"), (cor, "correlations")):
        assert df.source.str.startswith("https://").all(), f"{name}: every row needs a source link"
    for df in (pos, arg, std):
        assert df.id.is_unique
        assert (df.drop(columns=["family"], errors="ignore") != "").all().all(), "blank cell"
    assert (arg.side == "For").sum() == (arg.side == "Against").sum(), "keep the two sides equal in number"
    assert std[list(KINDS)].isin([0, 1, 2]).all().all()
    assert set(k for s in arg.support for k in s.split("|")) <= set(KINDS)
    assert cor.r.between(-1, 1).all() and sur.value.between(0, 100).all()

    arg["support_label"] = arg.support.map(lambda s: " and ".join(KINDS[k].lower() for k in s.split("|")).capitalize())
    rows = [dict(argument_id=a.id, title=a.title, side=a.side, standard_id=s.id, standard=s.name_,
                 support=a.support_label, weight=weight(a.support.split("|"), s))
            for a in arg.itertuples() for s in std.rename(columns={"name": "name_"}).itertuples()]
    for df, f in ((qs, "questions.csv"), (pos, "positions.csv"), (arg, "arguments.csv"), (std, "standards.csv"),
                  (pd.DataFrame(rows), "weights.csv"), (sur, "surveys.csv"), (cor, "correlations.csv")):
        write_csv(df, NAME, f)
    record_refresh(NAME, ["Hand-curated positions, arguments and standards with a source link on every row (sources/*.csv)",
                          "PhilPapers Survey 2020", "Pew Religious Landscape Study 2023-24"],
                   note=f"{len(pos)} positions, {len(arg)} arguments, {len(std)} standards of justification.")


if __name__ == "__main__":
    main()
