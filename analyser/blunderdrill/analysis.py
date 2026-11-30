"""Finding the moments in a lost game where a move actually threw something away."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import date as date_cls

import chess
import chess.pgn

from blunderdrill.config import MATE_SCORE, AnalyseConfig
from blunderdrill.engine import EngineProtocol, LineEval
from blunderdrill.models import FetchedGame, MoveOption, Puzzle, puzzle_id
from blunderdrill.tagging import classify_time_control, game_phase, themes_for

#: A score at least this big is a mate score rather than a real evaluation.
MATE_THRESHOLD = MATE_SCORE - 1_000


@dataclass(frozen=True, slots=True)
class GameInfo:
    """A parsed game, with the bits needed to attribute mistakes to one player."""

    game: chess.pgn.Game
    user_color: chess.Color
    user_lost: bool
    date: str
    time_control: str
    game_id: str
    source: str
    game_url: str | None


@dataclass(slots=True)
class GameAnalysis:
    """What came out of looking at one game."""

    puzzles: list[Puzzle] = field(default_factory=list)
    positions_evaluated: int = 0
    engine_calls: int = 0
    skipped: str | None = None


def _header_date(game: chess.pgn.Game) -> str:
    for key in ("UTCDate", "Date"):
        raw = game.headers.get(key, "").strip()
        if raw and "?" not in raw:
            return raw.replace(".", "-")
    return date_cls.today().isoformat()


def _find_user_color(game: chess.pgn.Game, username: str) -> chess.Color | None:
    wanted = username.strip().lower()
    if game.headers.get("White", "").strip().lower() == wanted:
        return chess.WHITE
    if game.headers.get("Black", "").strip().lower() == wanted:
        return chess.BLACK
    return None


def _did_user_lose(result: str, user_color: chess.Color) -> bool:
    if result == "1-0":
        return user_color == chess.BLACK
    if result == "0-1":
        return user_color == chess.WHITE
    return False


def parse_game(fetched: FetchedGame, username: str) -> GameInfo | str:
    """Parse a fetched game, or return a short reason it cannot be used."""
    try:
        game = chess.pgn.read_game(io.StringIO(fetched.pgn))
    except (ValueError, UnicodeDecodeError):
        return "unparseable"
    if game is None:
        return "unparseable"
    variant = game.headers.get("Variant", "Standard").strip().lower()
    if variant not in {"", "standard", "chess", "from position"}:
        return "not standard chess"
    user_color = _find_user_color(game, username)
    if user_color is None:
        return "player not in game"
    result = game.headers.get("Result", "*").strip()
    return GameInfo(
        game=game,
        user_color=user_color,
        user_lost=_did_user_lose(result, user_color),
        date=_header_date(game),
        time_control=classify_time_control(fetched.time_class, game.headers.get("TimeControl")),
        game_id=fetched.game_id,
        source=fetched.source,
        game_url=fetched.url or game.headers.get("Link") or game.headers.get("Site"),
    )


def _is_winning_mate(line: LineEval) -> bool:
    return line.is_mate and line.mate_in is not None and line.mate_in > 0


def _eval_after_played(
    engine: EngineProtocol,
    board: chess.Board,
    played: chess.Move,
    lines: list[LineEval],
) -> tuple[int, bool, int]:
    """Evaluate the position the played move leads to, from the mover's view.

    Returns ``(score_cp, was_mate_for_mover, extra_engine_calls)``. When the
    played move is already one of the engine's top lines its score is read
    straight off, which saves a search on most moves.
    """
    for line in lines:
        if line.move == played:
            return line.score_cp, _is_winning_mate(line), 0

    after = board.copy(stack=False)
    after.push(played)
    if after.is_checkmate():
        # The side to move in `after` is mated, so the played move delivered mate.
        return MATE_SCORE, True, 0
    replies = engine.analyse_position(after, 1)
    if not replies:
        return 0, False, 0  # stalemate or another dead draw
    # `replies` is scored for the opponent, so flip it back to the mover's view.
    return -replies[0].score_cp, False, 1


def _should_keep(*, best_cp: int, second_cp: int, after_cp: int, config: AnalyseConfig) -> bool:
    """Apply the keep-or-drop rules to one move."""
    if best_cp - after_cp < config.threshold_cp:
        return False  # not enough was given away
    if config.clear_best_cp and best_cp - second_cp < config.clear_best_cp:
        return False  # only wanted positions with a single clear resource
    if best_cp <= -config.decided_cp:
        return False  # already lost whatever is played
    # A mistake that leaves you still winning by a mile decided nothing.
    return after_cp < config.decided_cp


def accepted_moves(
    engine: EngineProtocol,
    board: chess.Board,
    config: AnalyseConfig,
    *,
    best: LineEval,
) -> tuple[tuple[MoveOption, ...], int]:
    """Every move worth full marks, so a drill never fails an equally good move.

    Returns the options and the number of extra engine searches used. Only called
    for positions that are being kept, so the wider search costs very little.
    """
    lines = engine.analyse_position(board, config.accept_multipv)
    calls = 1 if lines else 0
    if not lines:
        lines = [best]
        calls = 0
    top = lines[0].score_cp
    options: list[MoveOption] = []
    for line in lines:
        if top - line.score_cp > config.accept_within_cp:
            break
        options.append(MoveOption(uci=line.move.uci(), san=board.san(line.move)))
    if not any(option.uci == best.move.uci() for option in options):
        options.insert(0, MoveOption(uci=best.move.uci(), san=board.san(best.move)))
    return tuple(options), calls


def find_blunders(
    engine: EngineProtocol,
    info: GameInfo,
    config: AnalyseConfig,
    *,
    today: date_cls | None = None,
) -> GameAnalysis:
    """Walk a lost game and keep the positions where the user gave something away."""
    analysis = GameAnalysis()
    if not info.user_lost:
        analysis.skipped = "not a loss"
        return analysis

    today = today or date_cls.today()
    engine_name = engine.name
    board = info.game.board()
    candidates: list[Puzzle] = []

    for ply, node in enumerate(info.game.mainline()):
        played = node.move
        if played is None:
            break
        if played not in board.legal_moves:
            break  # the PGN does not line up with the position; stop here
        if board.turn != info.user_color:
            board.push(played)
            continue

        lines = engine.analyse_position(board, config.multipv)
        analysis.engine_calls += 1
        analysis.positions_evaluated += 1
        if len(lines) < 2:
            # A forced move, or no search: nothing to choose between.
            board.push(played)
            continue

        best, second = lines[0], lines[1]
        if best.move == played:
            board.push(played)
            continue

        after_cp, played_is_mate, extra = _eval_after_played(engine, board, played, lines)
        analysis.engine_calls += extra

        if _should_keep(
            best_cp=best.score_cp,
            second_cp=second.score_cp,
            after_cp=after_cp,
            config=config,
        ):
            accepted, extra_calls = accepted_moves(engine, board, config, best=best)
            analysis.engine_calls += extra_calls
            if not any(option.uci == played.uci() for option in accepted):
                candidates.append(
                    _build_puzzle(
                        board=board,
                        best=best,
                        played=played,
                        after_cp=after_cp,
                        played_is_mate=played_is_mate,
                        accepted=accepted,
                        info=info,
                        config=config,
                        ply=ply,
                        engine_name=engine_name,
                        today=today,
                    )
                )
        board.push(played)

    candidates.sort(key=lambda p: (-p.eval_swing_cp, p.ply))
    analysis.puzzles = candidates[: config.max_per_game]
    return analysis


def _build_puzzle(
    *,
    board: chess.Board,
    best: LineEval,
    played: chess.Move,
    after_cp: int,
    played_is_mate: bool,
    accepted: tuple[MoveOption, ...],
    info: GameInfo,
    config: AnalyseConfig,
    ply: int,
    engine_name: str,
    today: date_cls,
) -> Puzzle:
    """Build the puzzle record for a position that passed the keep-or-drop rules."""
    best_cp = best.score_cp
    best_is_mate = _is_winning_mate(best)
    allows_mate = after_cp <= -MATE_THRESHOLD
    phase = game_phase(board)
    fen = board.fen()
    themes = themes_for(
        board,
        best.move,
        played,
        best_is_mate=best_is_mate,
        played_is_mate=played_is_mate,
        allows_mate=allows_mate,
        phase=phase,
    )
    puzzle = Puzzle(
        id=puzzle_id(fen, played.uci()),
        fen=fen,
        side_to_move="white" if board.turn == chess.WHITE else "black",
        best_move_uci=best.move.uci(),
        best_move_san=board.san(best.move),
        accepted_moves=accepted,
        played_move_uci=played.uci(),
        played_move_san=board.san(played),
        eval_before_cp=best_cp,
        eval_after_cp=after_cp,
        themes=themes,
        phase=phase,
        time_control=info.time_control,
        source=info.source,
        game_id=info.game_id,
        date=info.date,
        ply=ply,
        move_number=board.fullmove_number,
        depth=config.depth,
        engine=engine_name,
        game_url=info.game_url,
        best_is_mate=best_is_mate,
        mate_in=best.mate_in if best_is_mate else None,
        allows_mate=allows_mate,
    )
    return puzzle.with_run_metadata(today)
