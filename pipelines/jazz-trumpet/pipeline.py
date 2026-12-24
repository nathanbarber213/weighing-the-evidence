"""Jazz trumpet dashboard: hand-curated tables copied into the dashboard's data folder.

Runs when pipelines/jazz-trumpet/ changes. Clip ids are YouTube label (Topic channel) uploads,
checked for embedding with YouTube's oEmbed endpoint when they were added.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import record_refresh, source_dir, write_csv  # noqa: E402

NAME = "jazz-trumpet"
SRC = source_dir(NAME)

players = pd.read_csv(SRC / "players.csv")
clips = pd.read_csv(SRC / "clips.csv")
styles = pd.read_csv(SRC / "styles.csv")
links = pd.read_csv(SRC / "links.csv")
assert set(clips.player) <= set(players.id), "clip for unknown player"
assert set(links.source) | set(links.target) <= set(players.id), "link to unknown player"
assert set(players.era) <= set(styles.id), "unknown era"
for f, df in [("players.csv", players), ("clips.csv", clips), ("styles.csv", styles), ("links.csv", links)]:
    write_csv(df, NAME, f)
record_refresh(NAME, ["Wikipedia (dates)", "YouTube label uploads (clips)"],
               note="Curated by hand; edit the CSVs in pipelines/jazz-trumpet/sources to update.",
               players=len(players), clips=len(clips))
