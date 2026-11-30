"""Working out what a mistake *was*: theme, game phase and time control."""

from __future__ import annotations

import chess

from blunderdrill.models import (
    THEME_ALLOWED_MATE,
    THEME_HUNG_PIECE,
    THEME_MISSED_CAPTURE,
    THEME_MISSED_FORK,
    THEME_MISSED_MATE,
    Phase,
)

PIECE_VALUES: dict[chess.PieceType, int] = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 20_000,
}

#: Total non-pawn, non-king material at the start of a game, both sides.
_START_NON_PAWN = 2 * (900 + 2 * 500 + 2 * 330 + 2 * 320)

ENDGAME_MATERIAL = 2_600
OPENING_MATERIAL = 5_000
OPENING_MAX_MOVE = 12

#: A capture has to win at least this much to count as "material winning".
MATERIAL_EDGE = 80

#: Losing this much counts as hanging a piece. Set above a pawn so that giving up
#: a single pawn is not reported as a hung piece.
HUNG_PIECE_EDGE = 200


def _victim_value(board: chess.Board, move: chess.Move) -> int:
    """What the mover gains in material by playing ``move``, ignoring replies."""
    if board.is_en_passant(move):
        gained = PIECE_VALUES[chess.PAWN]
    else:
        victim = board.piece_at(move.to_square)
        gained = PIECE_VALUES[victim.piece_type] if victim else 0
    if move.promotion:
        gained += PIECE_VALUES[move.promotion] - PIECE_VALUES[chess.PAWN]
    return gained


def _captures_on(board: chess.Board, square: chess.Square) -> list[chess.Move]:
    return [move for move in board.legal_moves if move.to_square == square]


def _best_capture_gain(board: chess.Board, square: chess.Square) -> int:
    """Best material the side to move can win by capturing on ``square``.

    Recursive, so it plays the whole exchange out rather than guessing, and it
    uses legal moves, which means a pinned defender correctly cannot recapture.
    Zero when declining the capture is best.
    """
    best = 0
    for move in _captures_on(board, square):
        gained = _victim_value(board, move)
        board.push(move)
        try:
            gain = gained - _best_capture_gain(board, square)
        finally:
            board.pop()
        best = max(best, gain)
    return best


def exchange_gain(board: chess.Board, move: chess.Move) -> int:
    """Static exchange evaluation for ``move``, in centipawns, for the mover.

    Positive means the move wins material once both sides have taken everything
    worth taking on the destination square.
    """
    gained = _victim_value(board, move)
    after = board.copy(stack=False)
    after.push(move)
    return gained - _best_capture_gain(after, move.to_square)


def non_pawn_material(board: chess.Board) -> int:
    """Total value of all pieces except pawns and kings, both sides."""
    total = 0
    for piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        count = len(board.pieces(piece_type, chess.WHITE)) + len(
            board.pieces(piece_type, chess.BLACK)
        )
        total += count * PIECE_VALUES[piece_type]
    return total


def game_phase(board: chess.Board) -> Phase:
    """Opening, middlegame or endgame, from material left and how early it is."""
    material = non_pawn_material(board)
    if material <= ENDGAME_MATERIAL:
        return "endgame"
    if board.fullmove_number <= OPENING_MAX_MOVE and material >= OPENING_MATERIAL:
        return "opening"
    return "middlegame"


def classify_time_control(time_class: str | None, time_control_header: str | None) -> str:
    """Normalise a time control to bullet / blitz / rapid / classical / correspondence."""
    if time_class:
        normalised = time_class.strip().lower()
        if normalised in {"bullet", "blitz", "rapid", "classical"}:
            return normalised
        if normalised in {"daily", "correspondence"}:
            return "correspondence"
    header = (time_control_header or "").strip()
    if not header or header == "-":
        return "unknown"
    if "/" in header:
        return "correspondence"
    base = header.split("+")[0]
    try:
        seconds = int(base)
    except ValueError:
        return "unknown"
    if seconds < 180:
        return "bullet"
    if seconds < 600:
        return "blitz"
    if seconds < 1_800:
        return "rapid"
    return "classical"


def _hangs_a_piece(board: chess.Board, played: chess.Move) -> bool:
    """After the played move, can the opponent just win material by capturing?

    Looks only at pieces belonging to the player who moved, which is the side to
    move in ``board``.
    """
    mover = board.turn
    after = board.copy(stack=False)
    after.push(played)
    for square in chess.SQUARES:
        piece = after.piece_at(square)
        if piece is None or piece.color != mover:
            continue
        if piece.piece_type == chess.KING:
            continue
        if _best_capture_gain(after, square) >= HUNG_PIECE_EDGE:
            return True
    return False


def _is_fork(board: chess.Board, best: chess.Move) -> bool:
    """Does the best move land a piece where it attacks two things at once?"""
    mover = board.turn
    after = board.copy(stack=False)
    after.push(best)
    piece = after.piece_at(best.to_square)
    if piece is None:
        return False
    attacker_value = PIECE_VALUES[piece.piece_type]
    targets = 0
    for square in after.attacks(best.to_square):
        victim = after.piece_at(square)
        if victim is None or victim.color == mover:
            continue
        worth_taking = (
            victim.piece_type == chess.KING
            or PIECE_VALUES[victim.piece_type] >= attacker_value
            or not after.is_attacked_by(not mover, square)
        )
        if worth_taking:
            targets += 1
    return targets >= 2


def themes_for(
    board: chess.Board,
    best: chess.Move,
    played: chess.Move,
    *,
    best_is_mate: bool,
    played_is_mate: bool,
    allows_mate: bool = False,
    phase: Phase,
) -> tuple[str, ...]:
    """Tag a mistake.

    Returns tactical themes where they apply. When no tactic explains the
    mistake, falls back to the game phase so that every puzzle carries at least
    one theme and the theme filter never has an untagged bucket.
    """
    themes: list[str] = []
    missed_mate = best_is_mate and not played_is_mate
    if missed_mate:
        themes.append(THEME_MISSED_MATE)
    if allows_mate:
        themes.append(THEME_ALLOWED_MATE)
    # When a mate was on the board, that is the lesson; the fact that it happened
    # to be a capture is noise.
    if not missed_mate and board.is_capture(best) and exchange_gain(board, best) >= MATERIAL_EDGE:
        themes.append(THEME_MISSED_CAPTURE)
    if _is_fork(board, best):
        themes.append(THEME_MISSED_FORK)
    if _hangs_a_piece(board, played):
        themes.append(THEME_HUNG_PIECE)
    if not themes:
        themes.append(phase)
    return tuple(dict.fromkeys(themes))


__all__ = [
    "ENDGAME_MATERIAL",
    "HUNG_PIECE_EDGE",
    "MATERIAL_EDGE",
    "OPENING_MATERIAL",
    "PIECE_VALUES",
    "classify_time_control",
    "exchange_gain",
    "game_phase",
    "non_pawn_material",
    "themes_for",
]
