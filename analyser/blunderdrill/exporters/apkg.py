"""Exporting puzzles as an Anki deck (.apkg).

Each card shows the position as an SVG board; the back gives the move to find,
the move that was played, and why it mattered. ``genanki`` is an optional
dependency, so the import failure is turned into a readable message.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import chess
import chess.svg

from blunderdrill.models import Puzzle
from blunderdrill.summary import theme_label

#: Fixed ids, so re-importing an updated deck replaces cards instead of
#: stacking up duplicates alongside the old ones.
MODEL_ID = 1_607_392_319
DECK_ID = 2_059_400_110
DECK_NAME = "blunderdrill"
BOARD_SIZE = 400


class ApkgExportError(RuntimeError):
    """The Anki deck could not be built."""


CARD_CSS = """
.card {
  font-family: -apple-system, system-ui, sans-serif;
  font-size: 18px;
  text-align: center;
  color: #e8e6e3;
  background-color: #1c1b19;
}
.board { margin: 0 auto 12px; max-width: 400px; }
.board img { width: 100%; height: auto; }
.prompt { font-weight: 600; }
.answer { font-size: 26px; font-weight: 700; margin: 10px 0; }
.played { color: #e5796b; }
.why { font-size: 15px; opacity: 0.85; line-height: 1.5; }
.tags { font-size: 13px; opacity: 0.6; margin-top: 10px; }
a { color: #8ab4f8; }
"""

FRONT_TEMPLATE = """
<div class="board">{{Board}}</div>
<div class="prompt">{{SideToMove}} to move — find the best move</div>
"""

BACK_TEMPLATE = """
<div class="board">{{Board}}</div>
<div class="answer">{{BestMove}}</div>
<div class="why">
  You played <span class="played">{{PlayedMove}}</span>.<br>
  {{Why}}
</div>
<div class="tags">{{Themes}} · {{Phase}} · {{TimeControl}}<br>{{GameLink}}</div>
"""


def _why_line(puzzle: Puzzle) -> str:
    if puzzle.best_is_mate and puzzle.mate_in:
        return (
            f"{puzzle.best_move_san} forces mate in {puzzle.mate_in}; "
            f"{puzzle.played_move_san} threw it away."
        )
    before = puzzle.eval_before_cp / 100
    after = puzzle.eval_after_cp / 100
    return (
        f"The evaluation went from {before:+.2f} to {after:+.2f} — "
        f"{puzzle.eval_swing_cp} centipawns given away."
    )


def _board_svg(puzzle: Puzzle) -> str:
    board = chess.Board(puzzle.fen)
    return chess.svg.board(
        board,
        orientation=chess.WHITE if puzzle.side_to_move == "white" else chess.BLACK,
        size=BOARD_SIZE,
        coordinates=True,
    )


def write_apkg(puzzles: list[Puzzle], out_path: Path) -> int:
    """Write an Anki package. Returns the number of cards written."""
    try:
        import genanki
    except ImportError as exc:  # pragma: no cover - depends on the install
        raise ApkgExportError(
            "the apkg export needs genanki: pip install 'blunderdrill[apkg]'"
        ) from exc

    if not puzzles:
        raise ApkgExportError("there are no puzzles to export")

    model = genanki.Model(
        MODEL_ID,
        "blunderdrill position",
        fields=[
            {"name": "PuzzleId"},
            {"name": "Board"},
            {"name": "SideToMove"},
            {"name": "BestMove"},
            {"name": "PlayedMove"},
            {"name": "Why"},
            {"name": "Themes"},
            {"name": "Phase"},
            {"name": "TimeControl"},
            {"name": "GameLink"},
        ],
        templates=[{"name": "Find the move", "qfmt": FRONT_TEMPLATE, "afmt": BACK_TEMPLATE}],
        css=CARD_CSS,
    )
    deck = genanki.Deck(DECK_ID, DECK_NAME)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        media_dir = Path(tmp)
        media_files: list[str] = []
        for puzzle in puzzles:
            svg_name = f"{puzzle.id}.svg"
            svg_path = media_dir / svg_name
            svg_path.write_text(_board_svg(puzzle), encoding="utf-8")
            media_files.append(str(svg_path))
            link = (
                f'<a href="{puzzle.game_url}">{puzzle.date}</a>' if puzzle.game_url else puzzle.date
            )
            deck.add_note(
                genanki.Note(
                    model=model,
                    guid=genanki.guid_for(puzzle.id),
                    fields=[
                        puzzle.id,
                        f'<img src="{svg_name}">',
                        puzzle.side_to_move.capitalize(),
                        puzzle.best_move_san,
                        puzzle.played_move_san,
                        _why_line(puzzle),
                        ", ".join(theme_label(theme) for theme in puzzle.themes),
                        puzzle.phase,
                        puzzle.time_control,
                        link,
                    ],
                    tags=[f"blunderdrill::{theme}" for theme in puzzle.themes],
                )
            )
        package = genanki.Package(deck)
        package.media_files = media_files
        package.write_to_file(str(out_path))
    return len(puzzles)
