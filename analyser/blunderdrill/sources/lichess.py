"""Fetching games from the Lichess API.

Lichess will export games as PGN directly, so one request covers the whole
window. The newest game's timestamp is remembered, and later runs ask only for
what came after it.
"""

from __future__ import annotations

import io
from datetime import datetime
from urllib.parse import urlencode

from blunderdrill.cache import GameCache
from blunderdrill.models import FetchedGame
from blunderdrill.sources.base import FetchResult, HttpGet, SourceError, http_get
from blunderdrill.sources.pgnfile import read_pgn_stream

EXPORT_URL = "https://lichess.org/api/games/user/{user}"
SOURCE_NAME = "lichess"
MAX_GAMES = 300


def fetch_lichess(
    user: str,
    since: datetime,
    cache: GameCache,
    *,
    http: HttpGet = http_get,
    max_games: int = MAX_GAMES,
) -> FetchResult:
    """Fetch this player's games played at or after ``since``."""
    since_ms = int(since.timestamp() * 1000)
    remembered = cache.last_timestamp_ms
    # Everything up to the remembered point is already on disk; ask for the rest.
    effective_ms = max(since_ms, remembered + 1) if remembered else since_ms

    query = urlencode(
        {
            "since": effective_ms,
            "max": max_games,
            "moves": "true",
            "tags": "true",
            "clocks": "false",
            "evals": "false",
            "opening": "false",
        }
    )
    url = f"{EXPORT_URL.format(user=user)}?{query}"
    body = http(url, headers={"Accept": "application/x-chess-pgn"})
    text = body.decode("utf-8", errors="replace")

    newly_downloaded: set[str] = set()
    fresh: list[FetchedGame] = []
    for game in read_pgn_stream(io.StringIO(text), SOURCE_NAME):
        if cache.get(game.game_id) is None:
            newly_downloaded.add(game.game_id)
            cache.put(game)
        fresh.append(game)
        if game.played_at:
            cache.note_timestamp_ms(int(game.played_at.timestamp() * 1000))

    pool = cache.cached_games() if cache.enabled else fresh
    by_id = {game.game_id: game for game in pool}
    for game in fresh:
        by_id.setdefault(game.game_id, game)

    games = [game for game in by_id.values() if game.played_at is None or game.played_at >= since]
    games.sort(key=lambda g: (g.played_at.timestamp() if g.played_at else 0.0, g.game_id))
    if not games and not fresh and not cache.enabled:
        raise SourceError(f"Lichess returned no games for {user!r} since {since.date()}")
    cache.save()
    downloaded = sum(1 for game in games if game.game_id in newly_downloaded)
    return FetchResult(games=games, downloaded=downloaded, from_cache=len(games) - downloaded)
