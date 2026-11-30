import chess
import pytest

from blunderdrill.models import (
    THEME_ALLOWED_MATE,
    THEME_HUNG_PIECE,
    THEME_MISSED_CAPTURE,
    THEME_MISSED_FORK,
    THEME_MISSED_MATE,
)
from blunderdrill.tagging import (
    classify_time_control,
    exchange_gain,
    game_phase,
    non_pawn_material,
    themes_for,
)

# White has just played 3...Bc5; 4.Ng5 would drop the knight to Qxg5.
BEFORE_NG5 = "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4"
# Nb5 can play Nc7+, forking the king on e8 and the rook on a8.
FORK = "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1"


def themes(fen: str, best: str, played: str, **kwargs) -> tuple[str, ...]:
    board = chess.Board(fen)
    return themes_for(
        board,
        chess.Move.from_uci(best),
        chess.Move.from_uci(played),
        best_is_mate=kwargs.get("best_is_mate", False),
        played_is_mate=kwargs.get("played_is_mate", False),
        allows_mate=kwargs.get("allows_mate", False),
        phase=kwargs.get("phase", "middlegame"),
    )


class TestExchangeGain:
    def test_a_free_queen_is_worth_a_queen(self):
        board = chess.Board("4k3/8/8/3q4/4P3/8/8/4K3 w - - 0 1")
        assert exchange_gain(board, chess.Move.from_uci("e4d5")) == 900

    def test_a_defended_queen_costs_the_pawn_back(self):
        board = chess.Board("4k3/8/5n2/3q4/4P3/8/8/4K3 w - - 0 1")
        assert exchange_gain(board, chess.Move.from_uci("e4d5")) == 800

    def test_a_losing_capture_comes_out_negative(self):
        # Rook takes a defended pawn: wins 100, loses 500.
        board = chess.Board("4k3/3p4/4p3/8/8/8/8/3RK3 w - - 0 1")
        assert exchange_gain(board, chess.Move.from_uci("d1d7")) == -400

    def test_a_pinned_defender_cannot_recapture(self):
        # Bxd6 takes a knight for nothing: exd6 would expose the king on e8 to
        # the rook on e1, so the only defender is not allowed to recapture.
        board = chess.Board("4k3/4p3/3n4/8/8/B7/8/4R2K w - - 0 1")
        assert exchange_gain(board, chess.Move.from_uci("a3d6")) == 320


class TestPhase:
    def test_the_opening_position_is_the_opening(self):
        assert game_phase(chess.Board()) == "opening"

    def test_a_bare_pawn_endgame_is_the_endgame(self):
        assert game_phase(chess.Board("4k3/8/8/8/8/8/4P3/4K3 w - - 0 40")) == "endgame"

    def test_a_full_board_late_in_the_game_is_the_middlegame(self):
        board = chess.Board()
        board.fullmove_number = 25
        assert game_phase(board) == "middlegame"

    def test_material_count_excludes_pawns_and_kings(self):
        assert non_pawn_material(chess.Board("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1")) == 0


class TestTimeControl:
    @pytest.mark.parametrize(
        ("header", "expected"),
        [
            ("60+0", "bullet"),
            ("180+2", "blitz"),
            ("600+0", "rapid"),
            ("1800+0", "classical"),
            ("1/86400", "correspondence"),
            ("-", "unknown"),
            ("", "unknown"),
            ("wat", "unknown"),
        ],
    )
    def test_reads_the_pgn_header(self, header, expected):
        assert classify_time_control(None, header) == expected

    def test_an_explicit_class_wins_over_the_header(self):
        assert classify_time_control("bullet", "1800+0") == "bullet"

    def test_chesscom_daily_means_correspondence(self):
        assert classify_time_control("daily", None) == "correspondence"

    def test_an_unknown_class_falls_back_to_the_header(self):
        assert classify_time_control("weird", "600+0") == "rapid"


class TestThemes:
    def test_flags_a_hung_piece(self):
        # Regression: this check used to inspect the opponent's pieces instead of
        # the mover's, which meant it never fired at all.
        assert THEME_HUNG_PIECE in themes(BEFORE_NG5, "d2d3", "f3g5")

    def test_does_not_flag_a_hang_when_nothing_is_loose(self):
        quiet = "4k3/8/5n2/8/8/8/4P3/4K3 w - - 0 1"
        assert THEME_HUNG_PIECE not in themes(quiet, "e2e4", "e2e3")

    def test_giving_up_a_single_pawn_is_not_a_hung_piece(self):
        # b2 becomes capturable by the bishop, but a pawn is below the bar.
        board = "4k3/8/8/8/8/6b1/1P6/4K3 w - - 0 1"
        assert THEME_HUNG_PIECE not in themes(board, "b2b4", "e1d1")

    def test_flags_a_missed_capture(self):
        board = "4k3/8/8/3q4/4P3/8/8/4K3 w - - 0 1"
        assert THEME_MISSED_CAPTURE in themes(board, "e4d5", "e1e2")

    def test_flags_a_missed_fork(self):
        assert THEME_MISSED_FORK in themes(FORK, "b5c7", "e1e2")

    def test_flags_a_missed_mate(self):
        assert THEME_MISSED_MATE in themes(FORK, "b5c7", "e1e2", best_is_mate=True)

    def test_a_missed_mate_hides_the_capture_noise(self):
        board = "4k3/8/8/3q4/4P3/8/8/4K3 w - - 0 1"
        result = themes(board, "e4d5", "e1e2", best_is_mate=True)
        assert THEME_MISSED_MATE in result
        assert THEME_MISSED_CAPTURE not in result

    def test_does_not_flag_a_missed_mate_when_the_played_move_also_mates(self):
        assert THEME_MISSED_MATE not in themes(
            FORK, "b5c7", "e1e2", best_is_mate=True, played_is_mate=True
        )

    def test_flags_walking_into_mate(self):
        assert THEME_ALLOWED_MATE in themes(FORK, "b5c7", "e1e2", allows_mate=True)

    def test_falls_back_to_the_phase_so_nothing_is_untagged(self):
        quiet = "4k3/8/5n2/8/8/8/4P3/4K3 w - - 0 1"
        assert themes(quiet, "e2e4", "e2e3", phase="endgame") == ("endgame",)

    def test_themes_are_not_repeated(self):
        result = themes(BEFORE_NG5, "d2d3", "f3g5")
        assert len(result) == len(set(result))
