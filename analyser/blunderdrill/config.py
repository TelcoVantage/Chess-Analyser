"""Tunable knobs for a run.

Every threshold the mistake-picker uses lives here so the CLI, the tests and the
GitHub Actions workflow all talk about the same numbers.
"""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_DEPTH = 14
DEFAULT_THRESHOLD_CP = 150
DEFAULT_MAX_PER_GAME = 3
DEFAULT_CLEAR_BEST_CP = 0
DEFAULT_ACCEPT_WITHIN_CP = 50
DEFAULT_ACCEPT_MULTIPV = 8
DEFAULT_DECIDED_CP = 600
MATE_SCORE = 10_000


@dataclass(frozen=True, slots=True)
class AnalyseConfig:
    """How hard to look, and what counts as a mistake worth drilling."""

    depth: int = DEFAULT_DEPTH
    #: Minimum eval drop, in centipawns, for a move to count as a blunder.
    threshold_cp: int = DEFAULT_THRESHOLD_CP
    #: The best move must beat the second best by at least this much. Off by
    #: default: in a position where six moves are fine and you played a seventh
    #: that drops a piece, the second best move is as good as the best, so this
    #: gate would throw the mistake away. Ambiguity is handled by accepting every
    #: good move instead (see ``accept_within_cp``). Set it to 100 to keep only
    #: positions with a single forcing resource.
    clear_best_cp: int = DEFAULT_CLEAR_BEST_CP
    #: Any move within this much of the best counts as a correct answer, so the
    #: drill never marks an equally good move wrong.
    accept_within_cp: int = DEFAULT_ACCEPT_WITHIN_CP
    #: How many lines to ask for when collecting the accepted moves. Only runs
    #: for positions that are being kept, so it costs very little.
    accept_multipv: int = DEFAULT_ACCEPT_MULTIPV
    #: Positions already won or lost by this margin are not worth drilling.
    decided_cp: int = DEFAULT_DECIDED_CP
    #: Keep at most this many puzzles per game (the biggest drops win).
    max_per_game: int = DEFAULT_MAX_PER_GAME
    #: Engine threads and hash, passed straight to Stockfish.
    threads: int = 1
    hash_mb: int = 128
    #: multipv used for the "is the best move clearly best?" check. 3 lets us read
    #: the played move's eval straight off the engine output when it is near-best,
    #: which saves an engine call on most moves.
    multipv: int = 3

    def __post_init__(self) -> None:
        if self.depth < 1:
            raise ValueError("depth must be at least 1")
        if self.threshold_cp < 1:
            raise ValueError("threshold must be at least 1 centipawn")
        if self.max_per_game < 1:
            raise ValueError("max-per-game must be at least 1")
        if self.multipv < 2:
            raise ValueError("multipv must be at least 2 to compare best against second best")
        if self.clear_best_cp < 0:
            raise ValueError("clear-best cannot be negative")
        if self.accept_within_cp < 0:
            raise ValueError("accept-within cannot be negative")
