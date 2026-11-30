"""Fetching games from the public Chess.com API.

Chess.com serves games in monthly archives. A month that has ended can never
gain more games, so once an archive has been read it is marked complete in the
cache and never requested again.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from blunderdrill.cache import GameCache
from blunderdrill.models import FetchedGame
from blunderdrill.sources.base import FetchResult, HttpGet, SourceError, http_get

ARCHIVES_URL = "https://api.chess.com/pub/player/{user}/games/archives"
SOURCE_NAME = "chesscom"


def _archive_month(url: str) -> tuple[int, int] | None:
    parts = url.rstrip("/").split("/")
    if len(parts) < 2:
        return None
    try:
        return int(parts[-2]), int(parts[-1])
    except ValueError:
        return None


def _month_could_contain(month: tuple[int, int], since: datetime) -> bool:
    """Could a game in this archive month be at or after ``since``?"""
    year, number = month
    if year > since.year:
        return True
    return year == since.year and number >= since.month


def _is_closed_month(month: tuple[int, int], now: datetime) -> bool:
    """Is this month fully in the past, so the archive can never grow again?"""
    return (month[0], month[1]) < (now.year, now.month)


def _game_from_payload(payload: dict) -> FetchedGame | None:
    if payload.get("rules", "chess") != "chess":
        return None
    pgn = payload.get("pgn")
    if not pgn:
        return None  # still in progress
    url = payload.get("url")
    game_id = str(payload.get("uuid") or "").strip()
    if not game_id and url:
        game_id = str(url).rstrip("/").rsplit("/", 1)[-1]
    if not game_id:
        return None
    end_time = payload.get("end_time")
    played_at = (
        datetime.fromtimestamp(int(end_time), UTC) if isinstance(end_time, int | float) else None
    )
    return FetchedGame(
        pgn=pgn,
        source=SOURCE_NAME,
        game_id=game_id,
        url=url,
        time_class=payload.get("time_class"),
        played_at=played_at,
    )


def fetch_chesscom(
    user: str,
    since: datetime,
    cache: GameCache,
    *,
    http: HttpGet = http_get,
    now: datetime | None = None,
) -> FetchResult:
    """Fetch this player's games played at or after ``since``."""
    now = now or datetime.now(UTC)
    try:
        listing = json.loads(http(ARCHIVES_URL.format(user=user)))
    except json.JSONDecodeError as exc:
        raise SourceError(f"Chess.com returned something that is not JSON: {exc}") from exc
    archives = [str(url) for url in listing.get("archives", [])]
    if not archives:
        raise SourceError(f"Chess.com has no game archives for {user!r}")

    newly_downloaded: set[str] = set()
    fresh: list[FetchedGame] = []

    for url in sorted(archives):
        month = _archive_month(url)
        if month is None or not _month_could_contain(month, since):
            continue
        if cache.is_archive_complete(url):
            continue  # a closed month we have already read in full
        try:
            payload = json.loads(http(url))
        except json.JSONDecodeError as exc:
            raise SourceError(f"could not read archive {url}: {exc}") from exc
        for entry in payload.get("games", []):
            game = _game_from_payload(entry)
            if game is None:
                continue
            if cache.get(game.game_id) is None:
                newly_downloaded.add(game.game_id)
                cache.put(game)
            fresh.append(game)
        if _is_closed_month(month, now):
            cache.mark_archive_complete(url)

    pool = cache.cached_games() if cache.enabled else fresh
    by_id = {game.game_id: game for game in pool}
    for game in fresh:
        by_id.setdefault(game.game_id, game)

    games = [game for game in by_id.values() if game.played_at is None or game.played_at >= since]
    games.sort(key=lambda g: (g.played_at.timestamp() if g.played_at else 0.0, g.game_id))
    cache.save()
    # Count only the games being returned, so the two numbers always add up to
    # the number of games seen, whatever else happens to be in the cache.
    downloaded = sum(1 for game in games if game.game_id in newly_downloaded)
    return FetchResult(games=games, downloaded=downloaded, from_cache=len(games) - downloaded)
