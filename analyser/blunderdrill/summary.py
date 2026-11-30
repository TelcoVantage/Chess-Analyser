"""The short report printed at the end of a run."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from blunderdrill.models import Puzzle

THEME_LABELS = {
    "hung-piece": "hung piece",
    "missed-fork": "missed fork",
    "missed-mate": "missed mate",
    "allowed-mate": "allowed mate",
    "missed-capture": "missed capture",
    "opening": "opening",
    "middlegame": "middlegame",
    "endgame": "endgame",
}


def theme_label(theme: str) -> str:
    return THEME_LABELS.get(theme, theme.replace("-", " "))


@dataclass(slots=True)
class RunStats:
    """Counters gathered while a run happens."""

    source: str = ""
    user: str = ""
    games_seen: int = 0
    games_from_cache: int = 0
    games_downloaded: int = 0
    losses: int = 0
    games_analysed: int = 0
    games_skipped: Counter[str] = field(default_factory=Counter)
    positions_evaluated: int = 0
    engine_calls: int = 0
    puzzles_added: int = 0
    puzzles_repeated: int = 0
    puzzles_refreshed: int = 0
    total_puzzles: int = 0
    theme_counts: Counter[str] = field(default_factory=Counter)
    elapsed_seconds: float = 0.0

    def record_themes(self, puzzles: list[Puzzle]) -> None:
        for puzzle in puzzles:
            self.theme_counts.update(puzzle.themes)


def format_summary(stats: RunStats) -> str:
    """Render the run summary as a short block of text."""
    lines = ["", "blunderdrill run summary", "-" * 24]
    who = f"{stats.source}"
    if stats.user:
        who += f" (user: {stats.user})"
    rows: list[tuple[str, str]] = [("source", who)]

    games = f"{stats.games_seen}"
    if stats.games_from_cache:
        games += f" ({stats.games_from_cache} from cache)"
    rows.append(("games seen", games))
    rows.append(("losses found", str(stats.losses)))

    analysed = str(stats.games_analysed)
    if stats.games_skipped:
        reasons = ", ".join(
            f"{count} {reason}" for reason, count in stats.games_skipped.most_common()
        )
        analysed += f"  [skipped: {reasons}]"
    rows.append(("games analysed", analysed))
    rows.append(("positions looked at", str(stats.positions_evaluated)))
    rows.append(("engine searches", str(stats.engine_calls)))

    added = str(stats.puzzles_added)
    extras = []
    if stats.puzzles_repeated:
        extras.append(
            f"{stats.puzzles_repeated} repeat of a known mistake"
            if stats.puzzles_repeated == 1
            else f"{stats.puzzles_repeated} repeats of known mistakes"
        )
    if stats.puzzles_refreshed:
        extras.append(f"{stats.puzzles_refreshed} re-analysed deeper")
    if extras:
        added += f"  ({', '.join(extras)})"
    rows.append(("puzzles added", added))
    rows.append(("puzzles on file", str(stats.total_puzzles)))
    rows.append(("time taken", f"{stats.elapsed_seconds:.1f}s"))

    width = max(len(label) for label, _ in rows)
    lines.extend(f"  {label.ljust(width)}  {value}" for label, value in rows)

    if stats.theme_counts:
        lines.append("")
        lines.append("  top mistake themes")
        for theme, count in stats.theme_counts.most_common(5):
            lines.append(f"    {theme_label(theme).ljust(16)} {count}")
    else:
        lines.append("")
        lines.append("  no new mistakes found this run")
    lines.append("")
    return "\n".join(lines)
