"""Helpers used by every dashboard page's Python cell.

The pattern on each page: Python reads the pipeline's CSVs from ./data, hands them to Observable JS
with ojs_define(), and the charts and controls are drawn in the reader's browser.
"""
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

DATA = Path("data")  # pages render with their own folder as the working directory


def load(file: str) -> list[dict]:
    """A CSV from ./data as a list of row dicts (empty if the pipeline hasn't produced it yet)."""
    p = DATA / file
    if not p.exists():
        return []
    df = pd.read_csv(p)
    return df.astype(object).where(df.notna(), None).to_dict("records")


def refreshed() -> str:
    """One line for the page: when the data was last refreshed and from what."""
    p = DATA / "_refresh.json"
    if not p.exists():
        return "*Data not refreshed yet.*"
    r = json.loads(p.read_text())
    when = datetime.strptime(r["refreshed_at"], "%Y-%m-%dT%H:%M:%SZ").strftime("%b %-d, %Y %H:%M UTC")
    line = f"**Data refreshed:** {when}"
    if r.get("latest_close"):
        line += f" · latest close {r['latest_close']}"
    if r.get("note"):
        line += f" · {r['note']}"
    return line


def quiz(questions: list[dict], title: str | None = None, intro: str | None = None) -> str:
    """Markup for the "guess first" quiz popup (assets/quiz.js). Print it from a cell with `output: asis`.

    Each question is either
      {"type": "choice", "q": ..., "options": [...], "answer": <index>, "explain": ..., "target": <heading start>}
      {"type": "number", "q": ..., "min": .., "max": .., "step": .., "answer": .., "unit": "%", "decimals": 0,
       "tolerance": .., "explain": ..., "target": ...}
    Answers should be computed from the page's data so they stay right when the data refreshes.
    `target` is the start of the heading text the "Show me" button scrolls to.
    """
    for q in questions:
        if q["type"] == "choice":
            assert 0 <= q["answer"] < len(q["options"]), q["q"]
        else:
            q["answer"] = float(q["answer"])
            assert q["min"] <= q["answer"] <= q["max"], q["q"]
    data = json.dumps({"title": title, "intro": intro, "questions": questions}).replace("</", "<\\/")
    return (f'\n```{{=html}}\n<link rel="stylesheet" href="../../assets/quiz.css">\n'
            f'<script type="application/json" id="quiz-data">{data}</script>\n'
            f'<script src="../../assets/quiz.js" defer></script>\n```\n')


def pick_options(correct: str, others: list[str], n: int = 4) -> tuple[list[str], int]:
    """Answer options in a stable order: the correct one plus distractors, sorted alphabetically."""
    opts = sorted({correct, *[o for o in others if o != correct][: n - 1]})
    return opts, opts.index(correct)
