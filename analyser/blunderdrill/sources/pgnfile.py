"""Reading games from a PGN file, and the PGN-to-record conversion the others reuse."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

import chess.pgn

from blunderdrill.models import FetchedGame
from blunderdrill.sources.base import FetchResult, SourceError

_TIME_CLASSES = ("bullet", "blitz", "rapid", "classical", "correspondence")
_URL = re.compile(r"^https?://", re.IGNORECASE)


def time_class_from_event(event: str | None) -> str | None:
    """Pull "blitz" out of an event name like "Rated Blitz game"."""
    if not event:
        return None
    lowered = event.lower()
    for name in _TIME_CLASSES:
        if name in lowered:
            return name
    return None


def played_at_from_headers(headers: chess.pgn.Headers) -> datetime | None:
    """Read UTCDate/UTCTime (or Date) into a datetime, if they are usable."""
    raw_date = headers.get("UTCDate") or headers.get("Date") or ""
    raw_date = raw_date.strip().replace(".", "-")
    if not raw_date or "?" in raw_date:
        return None
    raw_time = (headers.get("UTCTime") or "00:00:00").strip()
    if "?" in raw_time:
        raw_time = "00:00:00"
    try:
        return datetime.fromisoformat(f"{raw_date}T{raw_time}").replace(tzinfo=UTC)
    except ValueError:
        return None


def game_to_fetched(game: chess.pgn.Game, source: str) -> FetchedGame:
    """Convert a parsed PGN game into the record the analyser works with."""
    pgn_text = str(game)
    link = (game.headers.get("Link") or game.headers.get("Site") or "").strip()
    url = link if _URL.match(link) else None
    game_id = ""
    if url:
        game_id = url.rstrip("/").rsplit("/", 1)[-1]
    if not game_id:
        game_id = hashlib.sha1(pgn_text.encode(), usedforsecurity=False).hexdigest()[:16]
    return FetchedGame(
        pgn=pgn_text,
        source=source,
        game_id=game_id,
        url=url,
        time_class=time_class_from_event(game.headers.get("Event")),
        played_at=played_at_from_headers(game.headers),
    )


def read_pgn_stream(handle: TextIO, source: str) -> list[FetchedGame]:
    """Read every game out of an open PGN stream."""
    games: list[FetchedGame] = []
    while True:
        game = chess.pgn.read_game(handle)
        if game is None:
            break
        if not game.headers.get("White") and not game.headers.get("Black"):
            continue
        games.append(game_to_fetched(game, source))
    return games


def fetch_pgn_file(path: Path) -> FetchResult:
    """Read a local PGN file. Nothing is downloaded, so nothing is cached."""
    pgn_path = Path(path)
    if not pgn_path.is_file():
        raise SourceError(f"no PGN file at {pgn_path}")
    with pgn_path.open(encoding="utf-8", errors="replace") as handle:
        games = read_pgn_stream(handle, "pgn")
    if not games:
        raise SourceError(f"{pgn_path} contains no readable games")
    return FetchResult(games=games, downloaded=0, from_cache=0)
