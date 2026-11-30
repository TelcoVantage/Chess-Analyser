import chess
import pytest
from conftest import ScriptedEngine, fen_after

from blunderdrill.analysis import find_blunders, parse_game
from blunderdrill.config import AnalyseConfig
from blunderdrill.models import FetchedGame

HEADERS = {
    "White": "me",
    "Black": "them",
    "Result": "0-1",
    "UTCDate": "2026.11.25",
    "TimeControl": "600+0",
    "Link": "https://example.test/game/1",
}

# 3.Ng5 drops the knight to Qxg5. White is the player being analysed.
MOVES = "1. e4 e5 2. Nf3 Nc6 3. Ng5 Qxg5"
BEFORE_NG5 = fen_after("e4 e5 Nf3 Nc6")
AFTER_NG5 = fen_after("e4 e5 Nf3 Nc6 Ng5")


def make_pgn(moves: str = MOVES, **header_overrides) -> FetchedGame:
    headers = {**HEADERS, **header_overrides}
    text = "".join(f'[{key} "{value}"]\n' for key, value in headers.items())
    return FetchedGame(
        pgn=f"{text}\n{moves} {headers['Result']}\n",
        source="test",
        game_id="g1",
        url=headers.get("Link"),
        time_class="rapid",
    )


def blunder_script(before_cp=26, second_cp=15, opponent_cp=420):
    """White is slightly better, plays Ng5, and Black wins a knight."""
    return {
        BEFORE_NG5: [("d2d3", before_cp), ("b1c3", second_cp), ("f1b5", 10)],
        AFTER_NG5: [("d8g5", opponent_cp)],
    }


def analyse(script, config=None, game=None):
    engine = ScriptedEngine(script)
    info = parse_game(game or make_pgn(), "me")
    assert not isinstance(info, str), info
    return find_blunders(engine, info, config or AnalyseConfig(depth=8)), engine


class TestParseGame:
    def test_finds_the_player_as_white(self):
        info = parse_game(make_pgn(), "me")
        assert info.user_color == chess.WHITE
        assert info.user_lost is True

    def test_finds_the_player_as_black(self):
        info = parse_game(make_pgn(White="them", Black="me", Result="1-0"), "me")
        assert info.user_color == chess.BLACK
        assert info.user_lost is True

    def test_the_username_is_not_case_sensitive(self):
        assert parse_game(make_pgn(White="Me"), "mE").user_color == chess.WHITE

    def test_a_win_is_not_a_loss(self):
        assert parse_game(make_pgn(Result="1-0"), "me").user_lost is False

    def test_a_draw_is_not_a_loss(self):
        assert parse_game(make_pgn(Result="1/2-1/2"), "me").user_lost is False

    def test_an_unfinished_game_is_not_a_loss(self):
        assert parse_game(make_pgn(Result="*"), "me").user_lost is False

    def test_a_game_without_the_player_is_rejected(self):
        assert parse_game(make_pgn(), "someone-else") == "player not in game"

    def test_a_chess_variant_is_rejected(self):
        assert parse_game(make_pgn(Variant="Chess960"), "me") == "not standard chess"

    def test_an_empty_pgn_is_rejected(self):
        empty = FetchedGame(pgn="", source="test", game_id="x")
        assert parse_game(empty, "me") == "unparseable"

    def test_junk_is_rejected(self):
        # python-chess reads junk as a game with no headers, so it is caught by
        # the "which side am I?" check rather than by the parser.
        junk = FetchedGame(pgn="not a pgn at all", source="test", game_id="x")
        assert isinstance(parse_game(junk, "me"), str)

    def test_reads_the_date_and_time_control(self):
        info = parse_game(make_pgn(), "me")
        assert info.date == "2026-11-25"
        assert info.time_control == "rapid"

    def test_falls_back_to_the_link_header_for_the_game_url(self):
        assert parse_game(make_pgn(), "me").game_url == "https://example.test/game/1"


class TestFindBlunders:
    def test_a_win_is_skipped_without_touching_the_engine(self):
        result, engine = analyse(blunder_script(), game=make_pgn(Result="1-0"))
        assert result.skipped == "not a loss"
        assert result.puzzles == []
        assert engine.calls == []

    def test_keeps_a_move_that_drops_a_piece(self):
        result, _ = analyse(blunder_script())
        assert len(result.puzzles) == 1
        puzzle = result.puzzles[0]
        assert puzzle.played_move_san == "Ng5"
        assert puzzle.best_move_san == "d3"
        assert puzzle.eval_before_cp == 26
        assert puzzle.eval_after_cp == -420
        assert puzzle.eval_swing_cp == 446

    def test_records_the_position_and_side_to_move(self):
        result, _ = analyse(blunder_script())
        puzzle = result.puzzles[0]
        assert puzzle.fen == BEFORE_NG5
        assert puzzle.side_to_move == "white"
        assert puzzle.move_number == 3

    def test_every_good_move_is_accepted_as_an_answer(self):
        result, _ = analyse(blunder_script())
        accepted = {m.uci for m in result.puzzles[0].accepted_moves}
        assert accepted == {"d2d3", "b1c3", "f1b5"}

    def test_the_move_actually_played_is_never_an_accepted_answer(self):
        result, _ = analyse(blunder_script())
        accepted = {m.uci for m in result.puzzles[0].accepted_moves}
        assert "f3g5" not in accepted

    def test_moves_far_from_the_best_are_not_accepted(self):
        script = blunder_script()
        script[BEFORE_NG5] = [("d2d3", 26), ("b1c3", 15), ("f1b5", -400)]
        result, _ = analyse(script)
        accepted = {m.uci for m in result.puzzles[0].accepted_moves}
        assert accepted == {"d2d3", "b1c3"}

    def test_a_small_drop_is_ignored(self):
        result, _ = analyse(blunder_script(opponent_cp=-10))
        assert result.puzzles == []

    def test_the_threshold_is_configurable(self):
        config = AnalyseConfig(depth=8, threshold_cp=1_000)
        result, _ = analyse(blunder_script(), config=config)
        assert result.puzzles == []

    def test_clear_best_is_off_by_default_so_quiet_positions_still_count(self):
        # best beats second by only 11cp, which the old default would have binned
        result, _ = analyse(blunder_script(before_cp=26, second_cp=15))
        assert len(result.puzzles) == 1

    def test_clear_best_can_be_switched_on(self):
        config = AnalyseConfig(depth=8, clear_best_cp=100)
        result, _ = analyse(blunder_script(before_cp=26, second_cp=15), config=config)
        assert result.puzzles == []

    def test_clear_best_keeps_a_position_with_one_real_resource(self):
        config = AnalyseConfig(depth=8, clear_best_cp=100)
        result, _ = analyse(blunder_script(before_cp=400, second_cp=15), config=config)
        assert len(result.puzzles) == 1

    def test_a_position_already_lost_is_skipped(self):
        result, _ = analyse(blunder_script(before_cp=-900, second_cp=-950))
        assert result.puzzles == []

    def test_a_mistake_that_leaves_you_winning_is_skipped(self):
        # 2000 down to 700: a big drop, but the game is still won.
        result, _ = analyse(blunder_script(before_cp=2_000, opponent_cp=-700))
        assert result.puzzles == []

    def test_playing_the_best_move_is_not_a_mistake(self):
        script = blunder_script()
        script[BEFORE_NG5] = [("f3g5", 26), ("d2d3", 15), ("b1c3", 10)]
        result, _ = analyse(script)
        assert result.puzzles == []

    def test_a_missed_mate_is_recorded_as_one(self):
        script = {
            BEFORE_NG5: [("d2d3", 9_999, 1), ("b1c3", 15)],
            AFTER_NG5: [("d8g5", 420)],
        }
        result, _ = analyse(script)
        puzzle = result.puzzles[0]
        assert puzzle.best_is_mate is True
        assert puzzle.mate_in == 1
        assert "missed-mate" in puzzle.themes

    def test_walking_into_mate_is_recorded_as_one(self):
        script = {
            BEFORE_NG5: [("d2d3", 26), ("b1c3", 15)],
            AFTER_NG5: [("d8g5", 9_999, 1)],
        }
        result, _ = analyse(script)
        puzzle = result.puzzles[0]
        assert puzzle.allows_mate is True
        assert "allowed-mate" in puzzle.themes

    def test_delivering_mate_is_not_a_mistake(self):
        game = make_pgn("1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7#", Result="1-0")
        info = parse_game(game, "me")
        assert info.user_lost is False

    def test_the_per_game_cap_keeps_the_worst_mistakes(self):
        # Two blunders in one game, cap of one: the bigger drop should survive.
        before_second = fen_after("e4 e5 Nf3 Nc6 Ng5 Qxg5")
        after_second = fen_after("e4 e5 Nf3 Nc6 Ng5 Qxg5 d3")
        script = {
            BEFORE_NG5: [("d2d3", 26), ("b1c3", 15)],
            AFTER_NG5: [("d8g5", 420)],
            before_second: [("h2h4", -300), ("b1c3", -400)],
            after_second: [("g5g2", 9_000)],
        }
        game = make_pgn("1. e4 e5 2. Nf3 Nc6 3. Ng5 Qxg5 4. d3 Qxg2")
        config = AnalyseConfig(depth=8, max_per_game=1)
        result, _ = analyse(script, config=config, game=game)
        assert len(result.puzzles) == 1
        assert result.puzzles[0].played_move_san == "d3"

    def test_counts_the_positions_it_looked_at(self):
        result, _ = analyse(blunder_script())
        assert result.positions_evaluated == 3  # White moved three times

    def test_reads_the_played_move_off_the_engine_lines_when_it_can(self):
        # Ng5 is in the top lines, so no extra search of the resulting position.
        script = {BEFORE_NG5: [("d2d3", 26), ("b1c3", 15), ("f3g5", -420)]}
        result, engine = analyse(script)
        assert len(result.puzzles) == 1
        assert AFTER_NG5 not in [fen for fen, _ in engine.calls]

    def test_stamps_the_engine_name_and_depth(self):
        result, _ = analyse(blunder_script())
        assert result.puzzles[0].engine == "scripted engine"
        assert result.puzzles[0].depth == 8


class TestConfigValidation:
    @pytest.mark.parametrize(
        "kwargs",
        [
            {"depth": 0},
            {"threshold_cp": 0},
            {"max_per_game": 0},
            {"multipv": 1},
            {"clear_best_cp": -1},
            {"accept_within_cp": -5},
        ],
    )
    def test_nonsense_settings_are_refused(self, kwargs):
        with pytest.raises(ValueError):
            AnalyseConfig(**kwargs)
