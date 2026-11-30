"""Reading, merging and writing data/puzzles.json.

A weekly job must be able to add to the file forever without duplicating or
losing anything, so merging is keyed on the stable puzzle id and old records are
never dropped.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

from blunderdrill import SCHEMA_VERSION
from blunderdrill.models import Occurrence, Puzzle

#: How many individual games to remember per repeated mistake.
MAX_OCCURRENCES = 10


class PuzzleFileError(RuntimeError):
    """puzzles.json exists but cannot be read as a puzzle file."""


@dataclass(slots=True)
class PuzzleFile:
    """The whole puzzle set, in memory."""

    puzzles: dict[str, Puzzle] = field(default_factory=dict)
    generated_at: str | None = None
    schema_version: int = SCHEMA_VERSION

    def sorted_puzzles(self) -> list[Puzzle]:
        """Newest first, ties broken by id so the file is byte-stable."""
        return sorted(self.puzzles.values(), key=lambda p: (p.date, p.id), reverse=True)


@dataclass(slots=True)
class MergeResult:
    """What a merge changed."""

    added: list[Puzzle] = field(default_factory=list)
    repeated: list[Puzzle] = field(default_factory=list)
    refreshed: list[Puzzle] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.added or self.repeated or self.refreshed)


def load(path: Path) -> PuzzleFile:
    """Load an existing puzzle file, or return an empty one if it is not there."""
    if not path.exists():
        return PuzzleFile()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PuzzleFileError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict) or "puzzles" not in raw:
        raise PuzzleFileError(f"{path} does not look like a blunderdrill puzzle file")
    version = raw.get("schema_version", SCHEMA_VERSION)
    if version > SCHEMA_VERSION:
        raise PuzzleFileError(
            f"{path} uses schema version {version}, but this build only understands "
            f"{SCHEMA_VERSION}. Upgrade the analyser."
        )
    try:
        puzzles = {entry["id"]: Puzzle.from_dict(entry) for entry in raw["puzzles"]}
    except (KeyError, TypeError) as exc:
        raise PuzzleFileError(f"{path} has a malformed puzzle record: {exc}") from exc
    return PuzzleFile(
        puzzles=puzzles,
        generated_at=raw.get("generated_at"),
        schema_version=version,
    )


def _merge_one(existing: Puzzle, incoming: Puzzle) -> tuple[Puzzle, bool, bool]:
    """Fold a freshly found puzzle into one already on file.

    Returns ``(puzzle, counted_as_repeat, refreshed)``.
    """
    known_games = {occurrence.game_id for occurrence in existing.occurrences}
    is_new_game = bool(incoming.game_id) and incoming.game_id not in known_games

    occurrences = existing.occurrences
    seen_count = existing.seen_count
    last_seen = existing.last_seen
    if is_new_game:
        occurrences = (*occurrences, *incoming.occurrences)[-MAX_OCCURRENCES:]
        seen_count = existing.seen_count + 1
        last_seen = max(existing.last_seen or incoming.date, incoming.date)

    # A deeper look at the same position is better information: take it.
    refreshed = incoming.depth > existing.depth
    if refreshed:
        merged = replace(
            incoming,
            first_seen=existing.first_seen or incoming.first_seen,
            last_seen=last_seen or incoming.last_seen,
            seen_count=seen_count,
            occurrences=occurrences or incoming.occurrences,
            date=existing.date,
            game_id=existing.game_id,
            game_url=existing.game_url,
            ply=existing.ply,
            move_number=existing.move_number,
        )
    else:
        merged = replace(
            existing,
            seen_count=seen_count,
            occurrences=occurrences,
            last_seen=last_seen or existing.last_seen,
        )
    return merged, is_new_game, refreshed


def merge(target: PuzzleFile, incoming: list[Puzzle]) -> MergeResult:
    """Merge newly found puzzles into ``target`` in place."""
    result = MergeResult()
    for puzzle in incoming:
        existing = target.puzzles.get(puzzle.id)
        if existing is None:
            target.puzzles[puzzle.id] = puzzle
            result.added.append(puzzle)
            continue
        merged, repeated, refreshed = _merge_one(existing, puzzle)
        target.puzzles[puzzle.id] = merged
        if repeated:
            result.repeated.append(merged)
        if refreshed:
            result.refreshed.append(merged)
    return result


def write(path: Path, puzzle_file: PuzzleFile, *, touch_timestamp: bool = True) -> None:
    """Write the puzzle file.

    ``touch_timestamp`` is left off when nothing changed, so that a weekly run
    that finds no new mistakes produces no diff at all.
    """
    if touch_timestamp or not puzzle_file.generated_at:
        puzzle_file.generated_at = datetime.now(UTC).replace(microsecond=0).isoformat()
    payload = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": puzzle_file.generated_at,
        "puzzle_count": len(puzzle_file.puzzles),
        "puzzles": [puzzle.to_dict() for puzzle in puzzle_file.sorted_puzzles()],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


__all__ = [
    "MAX_OCCURRENCES",
    "MergeResult",
    "Occurrence",
    "PuzzleFile",
    "PuzzleFileError",
    "load",
    "merge",
    "write",
]
