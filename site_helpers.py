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


# ---------------------------------------------------------------------------
# Decision-communication components (see standards.qmd and the design standards PDF).
# Each returns raw HTML; print it from a Python cell marked `#| output: asis`.
# ---------------------------------------------------------------------------
import html as _html

OWNER = "Nathan Barber"

# One calibrated likelihood scale for the whole site (IPCC AR6 terms). Words always appear with numbers.
LIKELIHOOD = [
    ("virtually certain", 99, 100), ("very likely", 90, 100), ("likely", 66, 100),
    ("about as likely as not", 33, 66), ("unlikely", 0, 33), ("very unlikely", 0, 10),
]


def likely(p: float) -> str:
    """A probability (0-100) as a calibrated word paired with its number, e.g. 'likely (about 70%)'."""
    word = "about as likely as not"
    for w, lo, hi in LIKELIHOOD:
        if w in ("virtually certain", "very likely", "likely") and p >= lo:
            word = w
            break
        if w in ("very unlikely", "unlikely") and p <= hi:
            word = w
    if p <= 10:
        word = "very unlikely"
    elif p <= 33:
        word = "unlikely"
    return f"{word} (about {round(p)}%)"


def _e(s) -> str:
    return _html.escape(str(s), quote=False)


def _block(s: str) -> str:
    return "\n```{=html}\n" + s + "\n```\n"


CONF = {
    "high": ("High confidence", "Several independent, good-quality sources agree."),
    "moderate": ("Moderate confidence", "Reasonable evidence, but with real gaps or disagreement."),
    "low": ("Low confidence", "Thin or indirect evidence; treat as a working estimate."),
    "interpretive": ("Interpretive", "A reasoned reading of sources, not a measurement."),
}


def headline(finding: str, *, range_: str | None = None, confidence: str = "moderate",
             why: str | None = None, question: str | None = None, mode: str = "Informs",
             why_label: str = "Impacts and Consequences") -> str:
    """Layer 1: the finding as a full sentence, its range and how sure we are, readable in five seconds.

    `confidence` is one of high, moderate, low, interpretive. `mode` states whether the page informs or
    advocates (standard 5); every page on this site informs.
    """
    label, gloss = CONF[confidence]
    parts = [f'<section class="wte-headline" aria-label="Key finding">',
             f'<div class="wte-kicker">Key finding</div>',
             f'<p class="wte-finding">{finding}</p>', '<dl class="wte-meta">']
    if range_:
        parts.append(f'<div><dt>Range</dt><dd>{range_}</dd></div>')
    parts.append(f'<div><dt>How sure</dt><dd><span class="wte-conf wte-conf-{confidence}">{label}</span> '
                 f'<span class="wte-gloss">{gloss}</span></dd></div>')
    if why:
        parts.append(f'<div><dt>{why_label}</dt><dd>{why}</dd></div>')
    parts.append(f'<div><dt>Purpose</dt><dd>{mode}: this page sets out evidence; it does not argue for a choice.</dd></div>'
                 if mode == "Informs" else f'<div><dt>Purpose</dt><dd>{mode}</dd></div>')
    parts.append('</dl></section>')
    return _block("".join(parts))


def evidence_values(known: list[str], unsure: list[str], values: list[str]) -> str:
    """Standard 2: what is known, how sure we are, and what is a value judgment, kept apart."""
    col = lambda cls, title, items: (f'<div class="wte-ev-col wte-ev-{cls}"><h4>{title}</h4><ul>'
                                     + "".join(f"<li>{i}</li>" for i in items) + "</ul></div>")
    return _block('<section class="wte-ev" aria-label="Evidence, uncertainty and value judgments">'
                  + col("known", "What the data show", known)
                  + col("unsure", "What remains uncertain", unsure)
                  + col("values", "What is a judgment call", values) + "</section>")


def what_would_change(items: list[tuple[str, str]], intro: str | None = None) -> str:
    """The two or three drivers that would move the conclusion most."""
    body = "".join(f"<li><b>{d}</b> {e}</li>" for d, e in items)
    return _block('<section class="wte-change" aria-label="What would change this view"><h4>What would change this view</h4>'
                  + (f"<p>{intro}</p>" if intro else "") + f"<ol>{body}</ol></section>")


def likelihood_scale() -> str:
    rows = "".join(f"<tr><td>{w.capitalize()}</td><td>{lo}–{hi}%</td></tr>" for w, lo, hi in LIKELIHOOD)
    return _block('<details class="wte-scale"><summary>How this site uses words of likelihood</summary>'
                  '<p>Words such as “likely” always come with a number, using the calibrated scale of the IPCC (AR6):</p>'
                  f'<table><thead><tr><th>Term</th><th>Probability</th></tr></thead><tbody>{rows}</tbody></table></details>')


def provenance(sources: str, method: str, *, cadence_days: float | None = None, owner: str = OWNER,
               changelog: str | None = None) -> str:
    """Standard 7 and the provenance rules: source, method version, owner and last update on every page,
    and a visible warning when the data are later than the pipeline's schedule."""
    p = DATA / "_refresh.json"
    when_txt, late = "not refreshed yet", False
    extra = ""
    if p.exists():
        r = json.loads(p.read_text())
        when = datetime.strptime(r["refreshed_at"], "%Y-%m-%dT%H:%M:%SZ")
        when_txt = when.strftime("%-d %b %Y, %H:%M UTC")
        if cadence_days:
            age = (datetime.utcnow() - when).total_seconds() / 86400
            late = age > cadence_days * 1.5 + 1
        if r.get("latest_close"):
            extra = f" · latest market close {r['latest_close']}"
    sched = (f"refreshed automatically about every {cadence_days:g} days" if cadence_days and cadence_days < 20
             else "refreshed monthly" if cadence_days else "curated by hand; updated when sources change")
    warn = ('<p class="wte-status wte-status-warning" role="status"><span aria-hidden="true">⚠</span> '
            f'<b>Data late:</b> the last refresh was {when_txt}, later than the usual schedule. Figures below may be out of date.</p>'
            if late else "")
    cl = f' · <a href="{changelog}">change log</a>' if changelog else ' · <a href="../../standards.html#change-log">change log</a>'
    return _block(f'{warn}<p class="wte-prov"><b>Last updated</b> {when_txt}{extra} ({sched}) · <b>Sources</b> {sources} · '
                  f'<b>Method</b> {method} · <b>Owner</b> {owner}{cl}</p>')


# ---------------------------------------------------------------------------
# Topics: the grouping of dashboards shown on the home page and the Dashboards page (topics.yml).
# ---------------------------------------------------------------------------
def topic_index(root: str = ".", *, full: bool = False) -> str:
    """Dashboards grouped by main topic. By default each topic is a card that opens to show its pages;
    with full=True every topic is a section (for the Dashboards page) with each page's full description."""
    import yaml
    base = Path(root) / "dashboards"
    pages = {}
    for f in sorted(base.glob("*/index.qmd")):
        meta = yaml.safe_load(f.read_text().split("---", 2)[1])
        if not meta.get("draft"):
            pages[f.parent.name] = meta
    topics = yaml.safe_load((Path(root) / "topics.yml").read_text())
    listed = {p for t in topics for p in t["pages"]}
    left = [p for p in pages if p not in listed]
    if left:
        topics.append({"topic": "More topics", "id": "more", "about": "Newer pages that have not been placed under a topic yet.",
                       "pages": {p: pages[p].get("subtitle") or pages[p].get("description", "") for p in left}})
    href = (lambda p: f"{p}/index.html") if full else (lambda p: f"dashboards/{p}/index.html")
    out = []
    for t in topics:
        items = [(p, teaser) for p, teaser in t["pages"].items() if p in pages]
        if not items:
            continue
        n = f"{len(items)} dashboard" + ("" if len(items) == 1 else "s")
        if full:
            cards = "".join(f'<li><a href="{href(p)}">{_e(pages[p]["title"])}</a><p>{_e(pages[p].get("description", teaser))}</p></li>' for p, teaser in items)
            out.append(f'\n## {t["topic"]} {{#{t["id"]}}}\n\n{t["about"]}\n' + _block(f'<ul class="tp-pages tp-full">{cards}</ul>'))
        else:
            cards = "".join(f'<li><a href="{href(p)}">{_e(pages[p]["title"])}</a><p>{_e(teaser)}</p></li>' for p, teaser in items)
            out.append(f'<details class="tp-topic" id="{t["id"]}"><summary><span class="tp-name">{_e(t["topic"])}</span>'
                       f'<span class="tp-n">{n}</span><span class="tp-about">{_e(t["about"])}</span></summary><ul class="tp-pages">{cards}</ul></details>')
    return "".join(out) if full else _block('<div class="tp-grid">' + "".join(out) + "</div>")
