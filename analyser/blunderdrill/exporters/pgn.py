"""Exporting puzzles as PGN, for importing into a Lichess Study."""

from __future__ import annotations

import chess
import chess.pgn

from blunderdrill.models import Puzzle
from blunderdrill.summary import theme_label


def _describe(puzzle: Puzzle) -> str:
    if puzzle.best_is_mate and puzzle.mate_in:
        verdict = f"mate in {puzzle.mate_in}"
    else:
        verdict = f"{puzzle.eval_before_cp / 100:+.2f}"
    themes = ", ".join(theme_label(theme) for theme in puzzle.themes)
    return f"best: {verdict} | theme: {themes} | {puzzle.phase}, {puzzle.time_control}"


def puzzle_to_game(puzzle: Puzzle) -> chess.pgn.Game:
    """One puzzle as a PGN game: the best move as the line, your move beside it."""
    board = chess.Board(puzzle.fen)
    game = chess.pgn.Game()
    game.setup(board)
    game.headers["Event"] = f"blunderdrill: {', '.join(puzzle.themes)}"
    game.headers["Site"] = puzzle.game_url or "https://github.com/CallFlowRich/blunderdrill"
    game.headers["Date"] = puzzle.date.replace("-", ".")
    game.headers["Round"] = str(puzzle.move_number)
    game.headers["White"] = "Find the best move" if puzzle.side_to_move == "white" else "?"
    game.headers["Black"] = "Find the best move" if puzzle.side_to_move == "black" else "?"
    game.headers["Result"] = "*"
    game.headers["Annotator"] = "blunderdrill"
    game.headers["Orientation"] = puzzle.side_to_move
    game.headers["PuzzleId"] = puzzle.id

    best = chess.Move.from_uci(puzzle.best_move_uci)
    played = chess.Move.from_uci(puzzle.played_move_uci)
    game.comment = _describe(puzzle)
    game.add_variation(best, comment="the move to find")
    if played != best and played in board.legal_moves:
        game.add_variation(
            played,
            comment=(
                f"played in the game, giving away {puzzle.eval_swing_cp} centipawns "
                f"({puzzle.eval_before_cp / 100:+.2f} to {puzzle.eval_after_cp / 100:+.2f})"
            ),
        )
    return game


def puzzles_to_pgn(puzzles: list[Puzzle]) -> str:
    """Render puzzles as one PGN document."""
    return "\n\n".join(str(puzzle_to_game(puzzle)) for puzzle in puzzles) + "\n"
