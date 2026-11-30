import json
from dataclasses import replace

import pytest
from test_models import make_puzzle

from blunderdrill.models import Occurrence
from blunderdrill.store import (
    MAX_OCCURRENCES,
    PuzzleFile,
    PuzzleFileError,
    load,
    merge,
    write,
)


def test_loading_a_missing_file_gives_an_empty_set(tmp_path):
    assert load(tmp_path / "nope.json").puzzles == {}


def test_write_then_load_round_trips(tmp_path):
    path = tmp_path / "puzzles.json"
    original = PuzzleFile(puzzles={"bd_test": make_puzzle()})
    write(path, original)
    assert load(path).puzzles == original.puzzles


def test_write_creates_missing_directories(tmp_path):
    path = tmp_path / "deep" / "deeper" / "puzzles.json"
    write(path, PuzzleFile(puzzles={"bd_test": make_puzzle()}))
    assert path.exists()


def test_a_new_puzzle_is_added():
    target = PuzzleFile()
    result = merge(target, [make_puzzle()])
    assert len(result.added) == 1
    assert len(target.puzzles) == 1


def test_the_same_puzzle_from_the_same_game_is_not_counted_twice():
    puzzle = replace(make_puzzle(), occurrences=(Occurrence(game_id="g1", date="2026-11-24"),))
    target = PuzzleFile(puzzles={puzzle.id: puzzle})
    result = merge(target, [puzzle])
    assert result.repeated == []
    assert target.puzzles[puzzle.id].seen_count == 1


def test_the_same_mistake_in_a_later_game_counts_as_a_repeat():
    first = replace(make_puzzle(), occurrences=(Occurrence(game_id="g1", date="2026-11-24"),))
    again = replace(
        make_puzzle(game_id="g2", date="2026-12-01"),
        occurrences=(Occurrence(game_id="g2", date="2026-12-01"),),
    )
    target = PuzzleFile(puzzles={first.id: first})
    result = merge(target, [again])

    merged = target.puzzles[first.id]
    assert len(result.repeated) == 1
    assert merged.seen_count == 2
    assert merged.last_seen == "2026-12-01"
    assert [o.game_id for o in merged.occurrences] == ["g1", "g2"]


def test_occurrences_are_capped_but_the_count_keeps_climbing():
    puzzle = make_puzzle()
    target = PuzzleFile(puzzles={puzzle.id: puzzle})
    for index in range(MAX_OCCURRENCES + 5):
        again = replace(
            make_puzzle(game_id=f"g{index}", date="2026-12-01"),
            occurrences=(Occurrence(game_id=f"g{index}", date="2026-12-01"),),
        )
        merge(target, [again])

    merged = target.puzzles[puzzle.id]
    assert len(merged.occurrences) == MAX_OCCURRENCES
    assert merged.seen_count == MAX_OCCURRENCES + 6


def test_a_deeper_look_refreshes_the_evaluation():
    shallow = make_puzzle(depth=10, eval_after_cp=-200)
    deeper = make_puzzle(depth=20, eval_after_cp=-900)
    target = PuzzleFile(puzzles={shallow.id: shallow})
    result = merge(target, [deeper])
    assert len(result.refreshed) == 1
    assert target.puzzles[shallow.id].eval_after_cp == -900
    assert target.puzzles[shallow.id].depth == 20


def test_a_shallower_look_does_not_clobber_a_deeper_one():
    deep = make_puzzle(depth=20, eval_after_cp=-900)
    shallow = make_puzzle(depth=8, eval_after_cp=-100)
    target = PuzzleFile(puzzles={deep.id: deep})
    merge(target, [shallow])
    assert target.puzzles[deep.id].eval_after_cp == -900


def test_a_refresh_keeps_the_original_sighting_details():
    shallow = make_puzzle(depth=10, date="2026-11-24", first_seen="2026-11-24", ply=7)
    deeper = make_puzzle(depth=20, date="2026-12-09", first_seen="2026-12-09", ply=99)
    target = PuzzleFile(puzzles={shallow.id: shallow})
    merge(target, [deeper])
    merged = target.puzzles[shallow.id]
    assert merged.date == "2026-11-24"
    assert merged.first_seen == "2026-11-24"
    assert merged.ply == 7


def test_nothing_new_means_no_timestamp_churn(tmp_path):
    path = tmp_path / "puzzles.json"
    write(path, PuzzleFile(puzzles={"bd_test": make_puzzle()}))
    before = path.read_text()

    reloaded = load(path)
    result = merge(reloaded, [])
    write(path, reloaded, touch_timestamp=result.changed)

    assert path.read_text() == before


def test_a_fresh_file_always_gets_a_timestamp(tmp_path):
    path = tmp_path / "puzzles.json"
    write(path, PuzzleFile(puzzles={"bd_test": make_puzzle()}), touch_timestamp=False)
    assert json.loads(path.read_text())["generated_at"]


def test_puzzles_come_out_newest_first():
    old = make_puzzle(id="bd_old", date="2026-01-01")
    new = make_puzzle(id="bd_new", date="2026-12-01")
    ordered = PuzzleFile(puzzles={"bd_old": old, "bd_new": new}).sorted_puzzles()
    assert [p.id for p in ordered] == ["bd_new", "bd_old"]


def test_broken_json_is_reported_clearly(tmp_path):
    path = tmp_path / "puzzles.json"
    path.write_text("{not json")
    with pytest.raises(PuzzleFileError, match="not valid JSON"):
        load(path)


def test_a_file_that_is_not_a_puzzle_file_is_rejected(tmp_path):
    path = tmp_path / "puzzles.json"
    path.write_text('{"something": "else"}')
    with pytest.raises(PuzzleFileError, match="does not look like"):
        load(path)


def test_a_future_schema_is_refused_rather_than_guessed_at(tmp_path):
    path = tmp_path / "puzzles.json"
    path.write_text('{"schema_version": 99, "puzzles": []}')
    with pytest.raises(PuzzleFileError, match="schema version 99"):
        load(path)


def test_a_malformed_record_is_reported(tmp_path):
    path = tmp_path / "puzzles.json"
    path.write_text('{"schema_version": 1, "puzzles": [{"id": "x"}]}')
    with pytest.raises(PuzzleFileError, match="malformed"):
        load(path)
