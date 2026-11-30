/** Turning puzzle records into the words shown on the page. */

import type { Puzzle } from './types';

const THEME_LABELS: Record<string, string> = {
  'hung-piece': 'Hung piece',
  'missed-fork': 'Missed fork',
  'missed-mate': 'Missed mate',
  'allowed-mate': 'Allowed mate',
  'missed-capture': 'Missed capture',
  opening: 'Opening',
  middlegame: 'Middlegame',
  endgame: 'Endgame',
};

/** Evaluations at or beyond this are mate scores, not real numbers. */
const MATE_SCORE_FLOOR = 9_000;

export function themeLabel(slug: string): string {
  return THEME_LABELS[slug] ?? slug.replace(/-/g, ' ').replace(/^./, (c) => c.toUpperCase());
}

export function titleCase(value: string): string {
  return value.replace(/^./, (c) => c.toUpperCase());
}

/** A centipawn score as a pawn count, or `#` notation when it is a mate score. */
export function evalText(centipawns: number): string {
  if (centipawns >= MATE_SCORE_FLOOR) return 'mate for you';
  if (centipawns <= -MATE_SCORE_FLOOR) return 'mate against you';
  return (centipawns / 100).toFixed(2).replace(/^(?=\d)/, '+');
}

/** How much the move cost, in pawns, with mate scores described rather than counted. */
export function swingText(puzzle: Puzzle): string {
  if (puzzle.best_is_mate) return 'a forced mate';
  if (puzzle.allows_mate) return 'the game';
  return `${(puzzle.eval_swing_cp / 100).toFixed(1)} pawns`;
}

/** The single line explaining why this position is here. */
export function whyLine(puzzle: Puzzle): string {
  const accepted = puzzle.accepted_moves.length;
  const alternatives =
    accepted > 1 ? ` (${accepted} moves were good enough here)` : '';
  if (puzzle.best_is_mate && puzzle.mate_in) {
    return (
      `${puzzle.best_move_san} forces mate in ${puzzle.mate_in}. ` +
      `${puzzle.played_move_san} let the game carry on${alternatives}.`
    );
  }
  if (puzzle.allows_mate) {
    return (
      `${puzzle.played_move_san} walks into a forced mate. ` +
      `${puzzle.best_move_san} held the position${alternatives}.`
    );
  }
  return (
    `${puzzle.played_move_san} gave away ${swingText(puzzle)} — ` +
    `${evalText(puzzle.eval_before_cp)} down to ${evalText(puzzle.eval_after_cp)}` +
    `${alternatives}.`
  );
}

export function themeText(puzzle: Puzzle): string {
  return puzzle.themes.map(themeLabel).join(' · ');
}

export function formatDate(iso: string): string {
  const [year, month, day] = iso.split('-').map(Number);
  if (!year || !month || !day) return iso;
  return new Date(Date.UTC(year, month - 1, day)).toLocaleDateString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  });
}

export function percent(value: number): string {
  return `${Math.round(value * 100)}%`;
}
