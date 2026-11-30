"""Shared fixtures, including an engine that returns scripted evaluations."""

from __future__ import annotations

from pathlib import Path

import chess
import pytest

from blunderdrill.engine import LineEval

DATA_DIR = Path(__file__).parent / "data"


class ScriptedEngine:
    """An engine stand-in that answers from a table instead of searching.

    The script maps a FEN to the lines to return, best first, as
    ``(uci, centipawns)`` or ``(uci, centipawns, mate_in)``. Scores are from the
    point of view of the side to move, exactly as a real engine reports them.
    Positions not in the script come back as a dead level choice of legal moves.
    """

    def __init__(self, script: dict[str, list[tuple]] | None = None) -> None:
        self.script = script or {}
        self.calls: list[tuple[str, int]] = []

    @property
    def name(self) -> str:
        return "scripted engine"

    def analyse_position(self, board: chess.Board, multipv: int) -> list[LineEval]:
        self.calls.append((board.fen(), multipv))
        if board.is_game_over(claim_draw=False):
            return []
        entry = self.script.get(board.fen())
        if entry is None:
            return [LineEval(move=move, score_cp=0) for move in list(board.legal_moves)[:multipv]]
        lines = []
        for item in entry[:multipv]:
            uci, score = item[0], item[1]
            mate_in = item[2] if len(item) > 2 else None
            lines.append(
                LineEval(
                    move=chess.Move.from_uci(uci),
                    score_cp=score,
                    is_mate=mate_in is not None,
                    mate_in=mate_in,
                )
            )
        return lines


@pytest.fixture
def sample_pgn() -> Path:
    return DATA_DIR / "sample.pgn"


@pytest.fixture
def scripted_engine() -> ScriptedEngine:
    return ScriptedEngine()


def fen_after(moves: str) -> str:
    """FEN reached after the given space-separated SAN moves from the start."""
    board = chess.Board()
    for san in moves.split():
        board.push(board.parse_san(san))
    return board.fen()
