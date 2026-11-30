"""The records that move between the fetchers, the analyser and puzzles.json."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any, Literal

Phase = Literal["opening", "middlegame", "endgame"]

#: Theme slugs. The web app maps these to display labels; keeping slugs in the
#: JSON means filters and CSS classes never have to deal with spaces.
THEME_HUNG_PIECE = "hung-piece"
THEME_MISSED_FORK = "missed-fork"
THEME_MISSED_MATE = "missed-mate"
THEME_ALLOWED_MATE = "allowed-mate"
THEME_MISSED_CAPTURE = "missed-capture"
THEME_ENDGAME = "endgame"
THEME_OPENING = "opening"

ALL_THEMES = (
    THEME_ALLOWED_MATE,
    THEME_HUNG_PIECE,
    THEME_MISSED_FORK,
    THEME_MISSED_MATE,
    THEME_MISSED_CAPTURE,
    THEME_ENDGAME,
    THEME_OPENING,
)


def position_key(fen: str) -> str:
    """The part of a FEN that identifies a position, ignoring the move clocks.

    Two games that reach the same position with different move numbers should
    produce the same puzzle, so the halfmove and fullmove counters are dropped.
    """
    return " ".join(fen.split(" ")[:4])


def puzzle_id(fen: str, played_move_uci: str) -> str:
    """A stable id for "this position, this mistake".

    Stable across reruns, which is what lets a weekly job merge into an existing
    puzzles.json instead of duplicating it. Playing the same bad move in the same
    position in a later game lands on the same id, which is how repeats are counted.
    """
    digest = hashlib.sha1(
        f"{position_key(fen)}|{played_move_uci}".encode(), usedforsecurity=False
    ).hexdigest()
    return f"bd_{digest[:12]}"


@dataclass(frozen=True, slots=True)
class FetchedGame:
    """One game, however it reached us: an API, or a local PGN file."""

    pgn: str
    source: str
    game_id: str
    url: str | None = None
    time_class: str | None = None
    played_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "game_id": self.game_id,
            "played_at": self.played_at.isoformat() if self.played_at else None,
            "pgn": self.pgn,
            "source": self.source,
            "time_class": self.time_class,
            "url": self.url,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> FetchedGame:
        played_at = raw.get("played_at")
        return cls(
            pgn=raw["pgn"],
            source=raw["source"],
            game_id=raw["game_id"],
            url=raw.get("url"),
            time_class=raw.get("time_class"),
            played_at=datetime.fromisoformat(played_at) if played_at else None,
        )


@dataclass(frozen=True, slots=True)
class MoveOption:
    """A move the drill will accept as a correct answer."""

    uci: str
    san: str

    def to_dict(self) -> dict[str, Any]:
        return {"san": self.san, "uci": self.uci}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> MoveOption:
        return cls(uci=raw["uci"], san=raw["san"])


@dataclass(frozen=True, slots=True)
class Occurrence:
    """One time this mistake actually happened in a game."""

    game_id: str
    date: str
    game_url: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"date": self.date, "game_id": self.game_id, "game_url": self.game_url}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Occurrence:
        return cls(game_id=raw["game_id"], date=raw["date"], game_url=raw.get("game_url"))


@dataclass(frozen=True, slots=True)
class Puzzle:
    """One drillable mistake."""

    id: str
    fen: str
    side_to_move: Literal["white", "black"]
    best_move_uci: str
    best_move_san: str
    accepted_moves: tuple[MoveOption, ...]
    played_move_uci: str
    played_move_san: str
    eval_before_cp: int
    eval_after_cp: int
    themes: tuple[str, ...]
    phase: Phase
    time_control: str
    source: str
    game_id: str
    date: str
    ply: int
    move_number: int
    depth: int
    engine: str
    game_url: str | None = None
    best_is_mate: bool = False
    mate_in: int | None = None
    #: True when the move played let the opponent force mate.
    allows_mate: bool = False
    first_seen: str = ""
    last_seen: str = ""
    seen_count: int = 1
    occurrences: tuple[Occurrence, ...] = field(default_factory=tuple)

    @property
    def eval_swing_cp(self) -> int:
        """How much the played move gave away, in centipawns. Always positive."""
        return self.eval_before_cp - self.eval_after_cp

    def to_dict(self) -> dict[str, Any]:
        """Serialise with a fixed key order, so puzzles.json diffs stay readable."""
        return {
            "accepted_moves": [m.to_dict() for m in self.accepted_moves],
            "allows_mate": self.allows_mate,
            "best_is_mate": self.best_is_mate,
            "best_move_san": self.best_move_san,
            "best_move_uci": self.best_move_uci,
            "date": self.date,
            "depth": self.depth,
            "engine": self.engine,
            "eval_after_cp": self.eval_after_cp,
            "eval_before_cp": self.eval_before_cp,
            "eval_swing_cp": self.eval_swing_cp,
            "fen": self.fen,
            "first_seen": self.first_seen,
            "game_id": self.game_id,
            "game_url": self.game_url,
            "id": self.id,
            "last_seen": self.last_seen,
            "mate_in": self.mate_in,
            "move_number": self.move_number,
            "occurrences": [o.to_dict() for o in self.occurrences],
            "phase": self.phase,
            "played_move_san": self.played_move_san,
            "played_move_uci": self.played_move_uci,
            "ply": self.ply,
            "seen_count": self.seen_count,
            "side_to_move": self.side_to_move,
            "source": self.source,
            "themes": list(self.themes),
            "time_control": self.time_control,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Puzzle:
        return cls(
            id=raw["id"],
            fen=raw["fen"],
            side_to_move=raw["side_to_move"],
            best_move_uci=raw["best_move_uci"],
            best_move_san=raw["best_move_san"],
            accepted_moves=tuple(MoveOption.from_dict(m) for m in raw.get("accepted_moves", ()))
            or (MoveOption(uci=raw["best_move_uci"], san=raw["best_move_san"]),),
            played_move_uci=raw["played_move_uci"],
            played_move_san=raw["played_move_san"],
            eval_before_cp=raw["eval_before_cp"],
            eval_after_cp=raw["eval_after_cp"],
            themes=tuple(raw.get("themes", ())),
            phase=raw["phase"],
            time_control=raw.get("time_control", "unknown"),
            source=raw.get("source", "unknown"),
            game_id=raw.get("game_id", ""),
            date=raw["date"],
            ply=raw.get("ply", 0),
            move_number=raw.get("move_number", 0),
            depth=raw.get("depth", 0),
            engine=raw.get("engine", ""),
            game_url=raw.get("game_url"),
            best_is_mate=raw.get("best_is_mate", False),
            mate_in=raw.get("mate_in"),
            allows_mate=raw.get("allows_mate", False),
            first_seen=raw.get("first_seen", raw["date"]),
            last_seen=raw.get("last_seen", raw["date"]),
            seen_count=raw.get("seen_count", 1),
            occurrences=tuple(Occurrence.from_dict(o) for o in raw.get("occurrences", ())),
        )

    def with_run_metadata(self, today: date) -> Puzzle:
        """Stamp the bookkeeping fields a freshly analysed puzzle has not got yet."""
        stamp = today.isoformat()
        return replace(
            self,
            first_seen=self.first_seen or stamp,
            last_seen=self.last_seen or stamp,
            occurrences=self.occurrences
            or (Occurrence(game_id=self.game_id, date=self.date, game_url=self.game_url),),
        )
