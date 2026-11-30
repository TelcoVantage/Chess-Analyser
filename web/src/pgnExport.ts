/** Building a PGN in the browser, so a drill set can go into a Lichess Study. */

import { whyLine } from './format';
import type { Puzzle } from './types';

function header(name: string, value: string): string {
  return `[${name} "${value.replace(/"/g, "'")}"]\n`;
}

export function puzzleToPgn(puzzle: Puzzle): string {
  const findingSide = puzzle.side_to_move === 'white' ? 'White' : 'Black';
  const moveNumber =
    puzzle.side_to_move === 'white' ? `${puzzle.move_number}.` : `${puzzle.move_number}...`;

  let text = '';
  text += header('Event', `blunderdrill: ${puzzle.themes.join(', ')}`);
  text += header('Site', puzzle.game_url ?? 'blunderdrill');
  text += header('Date', puzzle.date.replace(/-/g, '.'));
  text += header('Round', String(puzzle.move_number));
  text += header('White', findingSide === 'White' ? 'Find the best move' : '?');
  text += header('Black', findingSide === 'Black' ? 'Find the best move' : '?');
  text += header('Result', '*');
  text += header('FEN', puzzle.fen);
  text += header('SetUp', '1');
  text += header('Orientation', puzzle.side_to_move);
  text += header('Annotator', 'blunderdrill');
  text += header('PuzzleId', puzzle.id);
  text += '\n';
  text += `{ ${whyLine(puzzle)} } `;
  text += `${moveNumber} ${puzzle.best_move_san} { the move to find } `;
  text += `( ${moveNumber} ${puzzle.played_move_san} { played in the game } ) *\n`;
  return text;
}

export function puzzlesToPgn(puzzles: readonly Puzzle[]): string {
  return puzzles.map(puzzleToPgn).join('\n');
}

/** Hand the file to the browser as a download. */
export function downloadPgn(puzzles: readonly Puzzle[], filename = 'blunderdrill.pgn'): void {
  const blob = new Blob([puzzlesToPgn(puzzles)], { type: 'application/x-chess-pgn' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
