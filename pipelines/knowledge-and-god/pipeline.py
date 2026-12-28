"""Knowledge and God pipeline.

Sources (pipelines/knowledge-and-god/sources/, hand-curated with a source link on every row):
  questions.csv     the questions every position is asked
  positions.csv     one row per position on God, with its answer to each question
  arguments.csv     well-known arguments for and against, eight each, tagged by the kind of support they need
  standards.csv     theories of what justifies belief; for each kind of support, 2 = admitted, 1 = with caution, 0 = not
  surveys.csv       PhilPapers 2020 and Pew 2023-24 figures, as published
  approaches.csv    ways of speaking of God, views of mysticism and theories of right action; the survey's share of
                    philosophers and correlation with theism where it reported them
  reader_survey.csv the questions readers answer to get their own report, one row per answer option
  survey_rules.json how those answers place 100 points across the positions
  correlations.csv  correlations with theism among philosophers, as published by PhilPapers

The weight an argument has under a standard is computed, never typed in: see weight() below.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import data_dir, record_refresh, source_dir, write_csv  # noqa: E402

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

    app = read("approaches.csv")
    assert app.id.is_unique and set(app.topic) == {"speech", "mysticism", "ethics"} and app.source.str.startswith("https://").all()
    assert (app.drop(columns=["share", "r"]) != "").all().all(), "blank cell in approaches.csv"

    # reader survey: every option is usable and every rule shares out exactly 100 points among known positions
    rs = read("reader_survey.csv")
    rules = json.loads((source_dir(NAME) / "survey_rules.json").read_text())
    opts = rs.groupby("question").option.apply(set)
    assert not rs.duplicated(["question", "option"]).any()
    assert opts["belief"] == set(rules["belief"]) and opts["picture"] == set(rules["picture"])
    assert opts["knowable"] == set(rules["knowable_to_agnosticism"]) and opts["matters"] == set(rules["matters_to_apatheism"])
    assert opts["weigh"] <= set(arg.id) and opts["support"] == set(KINDS) and opts["standard"] == set(std.id)
    for shares in [x for b in rules["belief"].values() for x in b.values()] + list(rules["picture"].values()):
        assert sum(shares.values()) == 100, f"points do not total 100: {shares}"
        assert set(shares) <= set(pos.id) | {"affirmed"}, f"unknown position in {shares}"
    for pic, rule in rules["nonbelief_to_nontheism"].items():
        assert pic in opts["picture"] and rule["to"] in set(pos.id) and 0 <= rule["share"] <= 100
    picked = arg.set_index("id").side[list(opts["weigh"])]
    assert (picked == "For").sum() == (picked == "Against").sum(), "offer as many considerations for as against"

    arg["support_label"] = arg.support.map(lambda s: " and ".join(KINDS[k].lower() for k in s.split("|")).capitalize())
    rows = [dict(argument_id=a.id, title=a.title, side=a.side, standard_id=s.id, standard=s.name_,
                 support=a.support_label, weight=weight(a.support.split("|"), s))
            for a in arg.itertuples() for s in std.rename(columns={"name": "name_"}).itertuples()]
    for df, f in ((qs, "questions.csv"), (pos, "positions.csv"), (arg, "arguments.csv"), (std, "standards.csv"),
                  (pd.DataFrame(rows), "weights.csv"), (sur, "surveys.csv"), (cor, "correlations.csv"), (rs, "reader_survey.csv"), (app, "approaches.csv")):
        write_csv(df, NAME, f)
    (data_dir(NAME) / "survey_rules.json").write_text(json.dumps(rules, indent=1) + "\n")
    record_refresh(NAME, ["Hand-curated positions, arguments and standards with a source link on every row (sources/*.csv)",
                          "PhilPapers Survey 2020", "Pew Religious Landscape Study 2023-24"],
                   note=f"{len(pos)} positions, {len(arg)} arguments, {len(std)} standards of justification.")


if __name__ == "__main__":
    main()
