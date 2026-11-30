"""On-disk cache, so a weekly rerun neither re-downloads nor re-analyses games."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from blunderdrill.models import FetchedGame

DEFAULT_CACHE_DIR = Path(".cache/blunderdrill")
_UNSAFE = re.compile(r"[^A-Za-z0-9_.-]+")


def _slug(value: str) -> str:
    cleaned = _UNSAFE.sub("_", value).strip("_")
    return cleaned.lower() or "anon"


def _filename(game_id: str) -> str:
    return hashlib.sha1(game_id.encode(), usedforsecurity=False).hexdigest()[:16] + ".json"


class GameCache:
    """Caches fetched games, plus a little state to avoid redundant requests.

    Keeping the list of already-analysed game ids is the bigger win: engine time
    dominates a run, and a game's mistakes do not change once found.
    """

    def __init__(self, root: Path, source: str, user: str, *, enabled: bool = True) -> None:
        self.enabled = enabled
        self._dir = Path(root) / f"{_slug(source)}_{_slug(user)}"
        self._games_dir = self._dir / "games"
        self._state_path = self._dir / "state.json"
        self._state: dict[str, object] = {}
        if self.enabled and self._state_path.exists():
            try:
                self._state = json.loads(self._state_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self._state = {}

    # -- games ---------------------------------------------------------------

    def get(self, game_id: str) -> FetchedGame | None:
        if not self.enabled:
            return None
        path = self._games_dir / _filename(game_id)
        if not path.exists():
            return None
        try:
            return FetchedGame.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, KeyError):
            return None

    def put(self, game: FetchedGame) -> None:
        if not self.enabled:
            return
        self._games_dir.mkdir(parents=True, exist_ok=True)
        path = self._games_dir / _filename(game.game_id)
        path.write_text(json.dumps(game.to_dict(), indent=2), encoding="utf-8")

    def cached_games(self) -> list[FetchedGame]:
        """Every game currently in the cache, oldest first."""
        if not self.enabled or not self._games_dir.exists():
            return []
        games: list[FetchedGame] = []
        for path in sorted(self._games_dir.glob("*.json")):
            try:
                games.append(FetchedGame.from_dict(json.loads(path.read_text(encoding="utf-8"))))
            except (json.JSONDecodeError, KeyError):
                continue
        games.sort(key=lambda g: (g.played_at.timestamp() if g.played_at else 0.0, g.game_id))
        return games

    # -- state ---------------------------------------------------------------

    def _str_set(self, key: str) -> set[str]:
        value = self._state.get(key, [])
        return set(value) if isinstance(value, list) else set()

    def is_analysed(self, game_id: str) -> bool:
        return self.enabled and game_id in self._str_set("analysed")

    def mark_analysed(self, game_id: str) -> None:
        if not self.enabled:
            return
        self._state["analysed"] = sorted(self._str_set("analysed") | {game_id})

    def is_archive_complete(self, url: str) -> bool:
        return self.enabled and url in self._str_set("complete_archives")

    def mark_archive_complete(self, url: str) -> None:
        if not self.enabled:
            return
        self._state["complete_archives"] = sorted(self._str_set("complete_archives") | {url})

    @property
    def last_timestamp_ms(self) -> int | None:
        value = self._state.get("last_timestamp_ms")
        return value if isinstance(value, int) and self.enabled else None

    def note_timestamp_ms(self, value: int) -> None:
        if not self.enabled:
            return
        current = self._state.get("last_timestamp_ms")
        if not isinstance(current, int) or value > current:
            self._state["last_timestamp_ms"] = value

    def save(self) -> None:
        if not self.enabled:
            return
        self._dir.mkdir(parents=True, exist_ok=True)
        self._state_path.write_text(json.dumps(self._state, indent=2), encoding="utf-8")
