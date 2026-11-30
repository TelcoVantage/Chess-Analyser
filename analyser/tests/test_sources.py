import json
from datetime import UTC, datetime

import pytest

from blunderdrill.cache import GameCache
from blunderdrill.models import FetchedGame
from blunderdrill.sources.base import SourceError, http_get, parse_since, user_agent
from blunderdrill.sources.chesscom import fetch_chesscom
from blunderdrill.sources.lichess import fetch_lichess
from blunderdrill.sources.pgnfile import (
    fetch_pgn_file,
    time_class_from_event,
)

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def stamp(year: int, month: int, day: int) -> int:
    """Epoch seconds, the way Chess.com reports end_time."""
    return int(datetime(year, month, day, tzinfo=UTC).timestamp())


GAME_PGN = (
    '[Event "Rated Blitz game"]\n'
    '[Site "https://lichess.org/abcd1234"]\n'
    '[White "me"]\n[Black "them"]\n[Result "0-1"]\n'
    '[UTCDate "2026.11.28"]\n[UTCTime "10:00:00"]\n[TimeControl "180+2"]\n\n'
    "1. e4 e5 2. Qh5 Nc6 3. Qxf7+ Kxf7 0-1\n"
)


class TestParseSince:
    @pytest.mark.parametrize(
        ("value", "days"),
        [("7d", 7), ("1d", 1), ("2w", 14), ("30", 30)],
    )
    def test_reads_relative_windows(self, value, days):
        assert (NOW - parse_since(value, now=NOW)).days == days

    def test_reads_hours(self):
        assert (NOW - parse_since("12h", now=NOW)).total_seconds() == 12 * 3600

    def test_all_means_the_beginning_of_time(self):
        assert parse_since("all", now=NOW).year == 1970

    def test_reads_an_iso_date(self):
        assert parse_since("2026-11-01", now=NOW) == datetime(2026, 11, 1, tzinfo=UTC)

    def test_an_iso_date_without_a_zone_is_treated_as_utc(self):
        assert parse_since("2026-11-01T06:00:00", now=NOW).tzinfo is UTC

    @pytest.mark.parametrize("value", ["", "   ", "soon", "7x", "-3d"])
    def test_nonsense_is_refused(self, value):
        with pytest.raises(ValueError, match="since"):
            parse_since(value, now=NOW)


class TestHttp:
    def test_plain_http_is_refused(self):
        with pytest.raises(SourceError, match="non-HTTPS"):
            http_get("http://example.test/games")

    def test_the_user_agent_says_nothing_personal(self):
        assert user_agent() == "blunderdrill/0.1.0"

    def test_the_user_agent_can_be_overridden(self, monkeypatch):
        monkeypatch.setenv("BLUNDERDRILL_USER_AGENT", "me/1.0 (me@example.test)")
        assert user_agent() == "me/1.0 (me@example.test)"


class TestPgnFile:
    def test_reads_every_game(self, sample_pgn):
        result = fetch_pgn_file(sample_pgn)
        assert len(result.games) == 5
        assert result.downloaded == 0

    def test_takes_the_game_id_from_the_link(self, sample_pgn):
        ids = {game.game_id for game in fetch_pgn_file(sample_pgn).games}
        assert "1000000001" in ids

    def test_reads_the_time_class_from_the_event(self, sample_pgn):
        classes = {game.time_class for game in fetch_pgn_file(sample_pgn).games}
        assert {"blitz", "rapid", "bullet"} <= classes

    def test_reads_the_date(self, sample_pgn):
        dates = {g.played_at.date().isoformat() for g in fetch_pgn_file(sample_pgn).games}
        assert "2026-11-24" in dates

    def test_a_missing_file_is_reported(self, tmp_path):
        with pytest.raises(SourceError, match="no PGN file"):
            fetch_pgn_file(tmp_path / "nope.pgn")

    def test_an_empty_file_is_reported(self, tmp_path):
        empty = tmp_path / "empty.pgn"
        empty.write_text("")
        with pytest.raises(SourceError, match="no readable games"):
            fetch_pgn_file(empty)

    @pytest.mark.parametrize(
        ("event", "expected"),
        [
            ("Rated Blitz game", "blitz"),
            ("Casual Bullet game", "bullet"),
            ("Rated Correspondence game", "correspondence"),
            ("Some Tournament", None),
            (None, None),
        ],
    )
    def test_pulls_the_time_class_out_of_an_event_name(self, event, expected):
        assert time_class_from_event(event) == expected


def chesscom_http(archives, games_by_url, seen=None):
    def fake(url, *, headers=None):
        if seen is not None:
            seen.append(url)
        if url.endswith("/archives"):
            return json.dumps({"archives": archives}).encode()
        if url in games_by_url:
            return json.dumps({"games": games_by_url[url]}).encode()
        raise SourceError(f"unexpected url {url}")

    return fake


def chesscom_game(uuid, end_time, pgn=GAME_PGN, rules="chess"):
    return {
        "uuid": uuid,
        "url": f"https://www.chess.com/game/live/{uuid}",
        "pgn": pgn,
        "time_class": "blitz",
        "time_control": "180+2",
        "rules": rules,
        "end_time": end_time,
    }


class TestChesscom:
    ARCHIVE_OCT = "https://api.chess.com/pub/player/me/games/2026/10"
    ARCHIVE_NOV = "https://api.chess.com/pub/player/me/games/2026/11"

    def test_fetches_games_in_the_window(self, tmp_path):
        http = chesscom_http(
            [self.ARCHIVE_NOV],
            {self.ARCHIVE_NOV: [chesscom_game("g1", stamp(2026, 11, 28))]},
        )
        cache = GameCache(tmp_path, "chesscom", "me")
        result = fetch_chesscom("me", datetime(2026, 11, 23, tzinfo=UTC), cache, http=http, now=NOW)
        assert [g.game_id for g in result.games] == ["g1"]
        assert result.downloaded == 1

    def test_games_before_the_window_are_dropped(self, tmp_path):
        http = chesscom_http(
            [self.ARCHIVE_NOV],
            {self.ARCHIVE_NOV: [chesscom_game("old", stamp(2026, 11, 2))]},
        )
        cache = GameCache(tmp_path, "chesscom", "me")
        result = fetch_chesscom("me", datetime(2026, 11, 23, tzinfo=UTC), cache, http=http, now=NOW)
        assert result.games == []

    def test_archives_older_than_the_window_are_not_requested(self, tmp_path):
        seen = []
        http = chesscom_http(
            [self.ARCHIVE_OCT, self.ARCHIVE_NOV],
            {self.ARCHIVE_NOV: [chesscom_game("g1", stamp(2026, 11, 28))]},
            seen=seen,
        )
        cache = GameCache(tmp_path, "chesscom", "me")
        fetch_chesscom("me", datetime(2026, 11, 23, tzinfo=UTC), cache, http=http, now=NOW)
        assert self.ARCHIVE_OCT not in seen

    def test_a_finished_month_is_only_downloaded_once(self, tmp_path):
        seen = []
        games = {self.ARCHIVE_OCT: [chesscom_game("g1", stamp(2026, 10, 15))]}
        http = chesscom_http([self.ARCHIVE_OCT], games, seen=seen)
        since = datetime(2026, 10, 1, tzinfo=UTC)

        def fetch() -> object:
            cache = GameCache(tmp_path, "chesscom", "me")
            return fetch_chesscom("me", since, cache, http=http, now=NOW)

        first = fetch()
        assert first.downloaded == 1

        second = fetch()
        assert second.downloaded == 0
        assert second.from_cache == 1
        assert [g.game_id for g in second.games] == ["g1"]
        assert seen.count(self.ARCHIVE_OCT) == 1

    def test_the_current_month_is_always_re_read(self, tmp_path):
        seen = []
        games = {self.ARCHIVE_NOV: [chesscom_game("g1", stamp(2026, 11, 28))]}
        http = chesscom_http([self.ARCHIVE_NOV], games, seen=seen)
        since = datetime(2026, 11, 1, tzinfo=UTC)
        for _ in range(2):
            fetch_chesscom("me", since, GameCache(tmp_path, "chesscom", "me"), http=http, now=NOW)
        assert seen.count(self.ARCHIVE_NOV) == 2

    def test_variants_and_unfinished_games_are_skipped(self, tmp_path):
        when = stamp(2026, 11, 28)
        payload = [
            chesscom_game("v1", when, rules="chess960"),
            {"uuid": "inprogress", "url": "u", "time_class": "blitz", "end_time": when},
            chesscom_game("ok", when),
        ]
        http = chesscom_http([self.ARCHIVE_NOV], {self.ARCHIVE_NOV: payload})
        cache = GameCache(tmp_path, "chesscom", "me")
        result = fetch_chesscom("me", datetime(2026, 11, 1, tzinfo=UTC), cache, http=http, now=NOW)
        assert [g.game_id for g in result.games] == ["ok"]

    def test_the_counts_only_describe_the_games_returned(self, tmp_path):
        # Two games are downloaded and cached, but only one is inside the window,
        # so the counts must add up to one, not two.
        payload = [
            chesscom_game("inside", stamp(2026, 11, 28)),
            chesscom_game("outside", stamp(2026, 11, 2)),
        ]
        http = chesscom_http([self.ARCHIVE_NOV], {self.ARCHIVE_NOV: payload})
        cache = GameCache(tmp_path, "chesscom", "me")
        result = fetch_chesscom("me", datetime(2026, 11, 23, tzinfo=UTC), cache, http=http, now=NOW)
        assert [g.game_id for g in result.games] == ["inside"]
        assert result.downloaded == 1
        assert result.from_cache == 0
        assert result.downloaded + result.from_cache == len(result.games)

    def test_a_player_with_no_archives_is_reported(self, tmp_path):
        http = chesscom_http([], {})
        with pytest.raises(SourceError, match="no game archives"):
            fetch_chesscom("me", NOW, GameCache(tmp_path, "chesscom", "me"), http=http, now=NOW)

    def test_a_non_json_reply_is_reported(self, tmp_path):
        def http(url, *, headers=None):
            return b"<html>nope</html>"

        with pytest.raises(SourceError, match="not JSON"):
            fetch_chesscom("me", NOW, GameCache(tmp_path, "chesscom", "me"), http=http, now=NOW)


class TestLichess:
    def test_fetches_and_parses_the_pgn_export(self, tmp_path):
        def http(url, *, headers=None):
            assert headers["Accept"] == "application/x-chess-pgn"
            return GAME_PGN.encode()

        cache = GameCache(tmp_path, "lichess", "me")
        result = fetch_lichess("me", datetime(2026, 11, 23, tzinfo=UTC), cache, http=http)
        assert [g.game_id for g in result.games] == ["abcd1234"]
        assert result.games[0].time_class == "blitz"
        assert result.downloaded == 1

    def test_the_since_window_is_passed_as_milliseconds(self, tmp_path):
        seen = {}

        def http(url, *, headers=None):
            seen["url"] = url
            return GAME_PGN.encode()

        since = datetime(2026, 11, 23, tzinfo=UTC)
        fetch_lichess("me", since, GameCache(tmp_path, "lichess", "me"), http=http)
        assert f"since={int(since.timestamp() * 1000)}" in seen["url"]

    def test_the_counts_add_up_to_the_games_returned(self, tmp_path):
        def http(url, *, headers=None):
            return GAME_PGN.encode()

        since = datetime(2026, 11, 23, tzinfo=UTC)
        first = fetch_lichess("me", since, GameCache(tmp_path, "lichess", "me"), http=http)
        assert first.downloaded + first.from_cache == len(first.games)
        second = fetch_lichess("me", since, GameCache(tmp_path, "lichess", "me"), http=http)
        assert second.from_cache == len(second.games)
        assert second.downloaded == 0

    def test_a_later_run_only_asks_for_what_is_new(self, tmp_path):
        urls = []

        def http(url, *, headers=None):
            urls.append(url)
            return GAME_PGN.encode()

        since = datetime(2026, 11, 23, tzinfo=UTC)
        fetch_lichess("me", since, GameCache(tmp_path, "lichess", "me"), http=http)
        result = fetch_lichess("me", since, GameCache(tmp_path, "lichess", "me"), http=http)

        newest_ms = int(datetime(2026, 11, 28, 10, 0, tzinfo=UTC).timestamp() * 1000)
        assert f"since={newest_ms + 1}" in urls[1]
        assert result.downloaded == 0
        assert [g.game_id for g in result.games] == ["abcd1234"]


class TestCache:
    def test_stores_and_returns_a_game(self, tmp_path):
        cache = GameCache(tmp_path, "chesscom", "me")
        game = FetchedGame(pgn=GAME_PGN, source="chesscom", game_id="g1", url="u")
        cache.put(game)
        assert GameCache(tmp_path, "chesscom", "me").get("g1") == game

    def test_a_disabled_cache_remembers_nothing(self, tmp_path):
        cache = GameCache(tmp_path, "chesscom", "me", enabled=False)
        cache.put(FetchedGame(pgn=GAME_PGN, source="chesscom", game_id="g1"))
        assert cache.get("g1") is None
        assert cache.cached_games() == []

    def test_remembers_which_games_were_analysed(self, tmp_path):
        cache = GameCache(tmp_path, "chesscom", "me")
        assert cache.is_analysed("g1") is False
        cache.mark_analysed("g1")
        cache.save()
        assert GameCache(tmp_path, "chesscom", "me").is_analysed("g1") is True

    def test_remembers_completed_archives(self, tmp_path):
        cache = GameCache(tmp_path, "chesscom", "me")
        cache.mark_archive_complete("https://example.test/2026/10")
        cache.save()
        reloaded = GameCache(tmp_path, "chesscom", "me")
        assert reloaded.is_archive_complete("https://example.test/2026/10") is True

    def test_keeps_the_newest_timestamp_only(self, tmp_path):
        cache = GameCache(tmp_path, "lichess", "me")
        cache.note_timestamp_ms(1_000)
        cache.note_timestamp_ms(500)
        assert cache.last_timestamp_ms == 1_000

    def test_different_users_do_not_share_a_cache(self, tmp_path):
        GameCache(tmp_path, "chesscom", "me").put(
            FetchedGame(pgn=GAME_PGN, source="chesscom", game_id="g1")
        )
        assert GameCache(tmp_path, "chesscom", "someone").get("g1") is None

    def test_an_id_with_awkward_characters_is_still_storable(self, tmp_path):
        cache = GameCache(tmp_path, "pgn", "me")
        game = FetchedGame(pgn=GAME_PGN, source="pgn", game_id="https://x/y?z=1")
        cache.put(game)
        assert cache.get("https://x/y?z=1") == game

    def test_a_corrupt_state_file_is_ignored(self, tmp_path):
        cache = GameCache(tmp_path, "chesscom", "me")
        cache.mark_analysed("g1")
        cache.save()
        (tmp_path / "chesscom_me" / "state.json").write_text("{broken")
        assert GameCache(tmp_path, "chesscom", "me").is_analysed("g1") is False
