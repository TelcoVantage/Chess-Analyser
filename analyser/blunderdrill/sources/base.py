"""Shared plumbing for the game sources: time windows and plain HTTP GETs."""

from __future__ import annotations

import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from datetime import UTC, datetime, timedelta
from typing import Protocol

from blunderdrill import __version__
from blunderdrill.models import FetchedGame

#: Deliberately anonymous. Chess.com asks clients to identify themselves, so the
#: README explains how to add contact details via BLUNDERDRILL_USER_AGENT if you
#: want to; nothing personal is sent by default.
DEFAULT_USER_AGENT = f"blunderdrill/{__version__}"
USER_AGENT_ENV_VAR = "BLUNDERDRILL_USER_AGENT"

DEFAULT_TIMEOUT = 30.0
MAX_ATTEMPTS = 4

_DURATION = re.compile(r"^\s*(\d+)\s*([hdws])\s*$", re.IGNORECASE)
_UNITS = {
    "h": timedelta(hours=1),
    "d": timedelta(days=1),
    "w": timedelta(weeks=1),
    "s": timedelta(seconds=1),
}


class SourceError(RuntimeError):
    """A game source could not be read."""


@dataclass(slots=True)
class FetchResult:
    """Games in the requested window, and where they came from."""

    games: list[FetchedGame] = dataclass_field(default_factory=list)
    downloaded: int = 0
    from_cache: int = 0


class HttpGet(Protocol):
    """Just enough of an HTTP client to be swapped out in tests."""

    def __call__(self, url: str, *, headers: dict[str, str] | None = None) -> bytes: ...


def user_agent() -> str:
    return os.environ.get(USER_AGENT_ENV_VAR, "").strip() or DEFAULT_USER_AGENT


def parse_since(value: str, *, now: datetime | None = None) -> datetime:
    """Turn ``7d`` / ``12h`` / ``2w`` / ``2026-11-01`` / ``all`` into a UTC datetime."""
    now = now or datetime.now(UTC)
    text = value.strip()
    if not text:
        raise ValueError("--since cannot be empty")
    if text.lower() == "all":
        return datetime.fromtimestamp(0, UTC)
    match = _DURATION.match(text)
    if match:
        amount, unit = int(match.group(1)), match.group(2).lower()
        return now - _UNITS[unit] * amount
    if text.isdigit():
        return now - timedelta(days=int(text))
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(
            f"could not read --since {value!r}; use e.g. 7d, 12h, 2w, all, or 2026-11-01"
        ) from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def http_get(url: str, *, headers: dict[str, str] | None = None) -> bytes:
    """GET a URL, retrying transient failures with a growing pause."""
    if not url.lower().startswith("https://"):
        raise SourceError(f"refusing to fetch a non-HTTPS url: {url}")
    request_headers = {"User-Agent": user_agent(), **(headers or {})}
    last_error: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        request = urllib.request.Request(url, headers=request_headers)
        try:
            with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise SourceError(f"not found: {url}") from exc
            if exc.code in {429, 500, 502, 503, 504} and attempt < MAX_ATTEMPTS:
                last_error = exc
                time.sleep(min(2**attempt, 10))
                continue
            raise SourceError(f"HTTP {exc.code} from {url}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = exc
            if attempt < MAX_ATTEMPTS:
                time.sleep(min(2**attempt, 10))
                continue
            raise SourceError(f"could not reach {url}: {exc}") from exc
    raise SourceError(f"gave up on {url}: {last_error}")


GameSource = Callable[[], list[FetchedGame]]
