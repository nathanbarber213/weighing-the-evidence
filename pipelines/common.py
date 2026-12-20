"""Shared helpers for every dashboard pipeline.

Each pipeline reads its raw inputs (a hand-kept file in pipelines/<name>/sources/, or an API),
writes clean CSVs to dashboards/<name>/data/, and records when and from what it ran in
dashboards/<name>/data/_refresh.json, which the dashboard page shows as "Data refreshed".
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def data_dir(name: str) -> Path:
    d = ROOT / "dashboards" / name / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def source_dir(name: str) -> Path:
    return ROOT / "pipelines" / name / "sources"


def write_csv(df, name: str, file: str) -> Path:
    p = data_dir(name) / file
    df.to_csv(p, index=False)
    print(f"  wrote {p.relative_to(ROOT)} ({len(df)} rows)")
    return p


def record_refresh(name: str, sources: list[str], note: str = "", **extra) -> None:
    info = {
        "refreshed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": sources,
        "note": note,
        **extra,
    }
    (data_dir(name) / "_refresh.json").write_text(json.dumps(info, indent=1) + "\n")
