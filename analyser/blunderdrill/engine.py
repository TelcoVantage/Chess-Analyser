"""Talking to Stockfish through python-chess.

Everything the analyser needs from an engine is behind :class:`EngineProtocol`,
so the tests can script evaluations instead of running a real search.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Protocol, runtime_checkable

import chess
import chess.engine

from blunderdrill.config import MATE_SCORE, AnalyseConfig

ENGINE_ENV_VAR = "BLUNDERDRILL_ENGINE"


class EngineNotFoundError(RuntimeError):
    """No Stockfish binary could be located."""


@dataclass(frozen=True, slots=True)
class LineEval:
    """One engine line: a move, and what the engine thinks of it.

    ``score_cp`` is always from the point of view of the side to move in the
    position that was analysed, so a positive number is good for that side.
    """

    move: chess.Move
    score_cp: int
    is_mate: bool = False
    mate_in: int | None = None


@runtime_checkable
class EngineProtocol(Protocol):
    """The slice of an engine the analyser actually uses."""

    @property
    def name(self) -> str: ...

    def analyse_position(self, board: chess.Board, multipv: int) -> list[LineEval]:
        """Return up to ``multipv`` lines, best first, scored for the side to move."""


def find_engine(explicit: str | Path | None = None) -> Path:
    """Locate a Stockfish binary.

    Order: the ``--engine`` argument, then ``$BLUNDERDRILL_ENGINE``, then PATH.
    """
    candidates = [explicit, os.environ.get(ENGINE_ENV_VAR)]
    for candidate in candidates:
        if candidate:
            path = Path(candidate).expanduser()
            if path.is_file():
                return path
            raise EngineNotFoundError(f"no engine at {path}")
    found = shutil.which("stockfish")
    if found:
        return Path(found)
    raise EngineNotFoundError(
        f"Stockfish not found. Install it, or point --engine / ${ENGINE_ENV_VAR} at the binary."
    )


def _to_line_eval(move: chess.Move, score: chess.engine.PovScore) -> LineEval:
    relative = score.relative
    mate_in = relative.mate()
    return LineEval(
        move=move,
        score_cp=relative.score(mate_score=MATE_SCORE),
        is_mate=mate_in is not None,
        mate_in=mate_in,
    )


class StockfishEngine:
    """A real engine process, driven at a fixed depth."""

    def __init__(self, path: Path, config: AnalyseConfig) -> None:
        self._config = config
        self._engine = chess.engine.SimpleEngine.popen_uci(str(path))
        options = {}
        if "Threads" in self._engine.options:
            options["Threads"] = config.threads
        if "Hash" in self._engine.options:
            options["Hash"] = config.hash_mb
        if options:
            self._engine.configure(options)
        self._limit = chess.engine.Limit(depth=config.depth)

    @property
    def name(self) -> str:
        return str(self._engine.id.get("name", "unknown engine"))

    def analyse_position(self, board: chess.Board, multipv: int) -> list[LineEval]:
        if board.is_game_over(claim_draw=False):
            return []
        wanted = min(multipv, board.legal_moves.count())
        if wanted < 1:
            return []
        infos = self._engine.analyse(board, self._limit, multipv=wanted)
        lines: list[LineEval] = []
        for info in infos:
            pv = info.get("pv")
            score = info.get("score")
            if not pv or score is None:
                continue
            lines.append(_to_line_eval(pv[0], score))
        return lines

    def close(self) -> None:
        self._engine.quit()

    def __enter__(self) -> StockfishEngine:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
