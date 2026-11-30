from datetime import date

import pytest

from blunderdrill.models import (
    MoveOption,
    Occurrence,
    Puzzle,
    position_key,
    puzzle_id,
)

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def make_puzzle(**overrides) -> Puzzle:
    defaults = dict(
        id="bd_test",
        fen=START,
        side_to_move="white",
        best_move_uci="e2e4",
        best_move_san="e4",
        accepted_moves=(MoveOption(uci="e2e4", san="e4"),),
        played_move_uci="a2a3",
        played_move_san="a3",
        eval_before_cp=30,
        eval_after_cp=-200,
        themes=("hung-piece",),
        phase="opening",
        time_control="blitz",
        source="chesscom",
        game_id="g1",
        date="2026-11-24",
        ply=0,
        move_number=1,
        depth=14,
        engine="Stockfish 17.1",
    )
    defaults.update(overrides)
    return Puzzle(**defaults)


def test_position_key_drops_the_move_clocks():
    early = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    later = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 7 40"
    assert position_key(early) == position_key(later)


def test_puzzle_id_is_stable_across_runs():
    assert puzzle_id(START, "a2a3") == puzzle_id(START, "a2a3")


def test_puzzle_id_ignores_the_move_clocks_so_repeats_collapse():
    later = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 7 40"
    assert puzzle_id(START, "a2a3") == puzzle_id(later, "a2a3")


def test_puzzle_id_separates_different_mistakes_in_one_position():
    assert puzzle_id(START, "a2a3") != puzzle_id(START, "h2h3")


def test_eval_swing_is_the_drop():
    assert make_puzzle(eval_before_cp=30, eval_after_cp=-200).eval_swing_cp == 230


def test_round_trips_through_a_dict():
    puzzle = make_puzzle(
        occurrences=(Occurrence(game_id="g1", date="2026-11-24", game_url="u"),),
        accepted_moves=(
            MoveOption(uci="e2e4", san="e4"),
            MoveOption(uci="d2d4", san="d4"),
        ),
        allows_mate=True,
    )
    assert Puzzle.from_dict(puzzle.to_dict()) == puzzle


def test_old_records_without_accepted_moves_fall_back_to_the_best_move():
    raw = make_puzzle().to_dict()
    del raw["accepted_moves"]
    restored = Puzzle.from_dict(raw)
    assert [m.uci for m in restored.accepted_moves] == ["e2e4"]


def test_serialised_keys_are_ordered_so_diffs_stay_readable():
    keys = list(make_puzzle().to_dict())
    assert keys == sorted(keys)


def test_run_metadata_stamps_first_and_last_seen():
    stamped = make_puzzle().with_run_metadata(date(2026, 11, 30))
    assert stamped.first_seen == "2026-11-30"
    assert stamped.last_seen == "2026-11-30"
    assert [o.game_id for o in stamped.occurrences] == ["g1"]


def test_run_metadata_does_not_overwrite_an_existing_stamp():
    stamped = make_puzzle(first_seen="2026-01-01").with_run_metadata(date(2026, 11, 30))
    assert stamped.first_seen == "2026-01-01"


@pytest.mark.parametrize("bad", ["", "nonsense"])
def test_position_key_tolerates_short_input(bad):
    assert position_key(bad) == bad
