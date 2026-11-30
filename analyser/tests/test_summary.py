from collections import Counter

from test_models import make_puzzle

from blunderdrill.summary import RunStats, format_summary, theme_label


def test_labels_are_readable():
    assert theme_label("hung-piece") == "hung piece"
    assert theme_label("allowed-mate") == "allowed mate"
    assert theme_label("something-new") == "something new"


def test_a_single_repeat_reads_in_the_singular():
    stats = RunStats(source="chesscom", puzzles_repeated=1)
    assert "1 repeat of a known mistake" in format_summary(stats)


def test_several_repeats_read_in_the_plural():
    stats = RunStats(source="chesscom", puzzles_repeated=3)
    assert "3 repeats of known mistakes" in format_summary(stats)


def test_a_quiet_week_says_so_instead_of_printing_an_empty_table():
    assert "no new mistakes found this run" in format_summary(RunStats(source="chesscom"))


def test_the_user_is_named_alongside_the_source():
    assert "chesscom (user: me)" in format_summary(RunStats(source="chesscom", user="me"))


def test_skip_reasons_are_listed():
    stats = RunStats(source="chesscom", games_skipped=Counter({"not a loss": 4}))
    assert "4 not a loss" in format_summary(stats)


def test_cached_games_are_called_out():
    stats = RunStats(source="chesscom", games_seen=10, games_from_cache=7)
    assert "10 (7 from cache)" in format_summary(stats)


def test_theme_counts_come_from_the_puzzles():
    stats = RunStats(source="chesscom")
    stats.record_themes([make_puzzle(), make_puzzle(themes=("missed-mate",))])
    assert stats.theme_counts["hung-piece"] == 1
    assert stats.theme_counts["missed-mate"] == 1
