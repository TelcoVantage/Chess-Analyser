/** The progress page: how the drilling is going, and what keeps coming back. */

import './styles.css';

import { formatDate, percent, themeLabel, themeText } from './format';
import { PuzzleLoadError, loadPuzzles } from './puzzles';
import { MAX_BOX, dueCount, todayIso } from './srs';
import { type Progress, loadProgress } from './store';
import { installThemeToggle } from './theme';
import type { Puzzle } from './types';

interface Tally {
  reviews: number;
  correct: number;
  puzzles: number;
}

function need<T extends Element>(id: string): T {
  const element = document.getElementById(id);
  if (!element) throw new Error(`missing element #${id}`);
  return element as unknown as T;
}

export function tallyByTheme(
  puzzles: readonly Puzzle[],
  progress: Progress,
): Map<string, Tally> {
  const tallies = new Map<string, Tally>();
  for (const puzzle of puzzles) {
    const card = progress.cards[puzzle.id];
    for (const theme of puzzle.themes) {
      const tally = tallies.get(theme) ?? { reviews: 0, correct: 0, puzzles: 0 };
      tally.puzzles += 1;
      tally.reviews += card?.reviews ?? 0;
      tally.correct += card?.correct ?? 0;
      tallies.set(theme, tally);
    }
  }
  return tallies;
}

export function boxCounts(
  puzzles: readonly Puzzle[],
  progress: Progress,
): number[] {
  const counts = new Array<number>(MAX_BOX).fill(0);
  for (const puzzle of puzzles) {
    const card = progress.cards[puzzle.id];
    const box = card ? Math.min(Math.max(card.box, 1), MAX_BOX) : 1;
    counts[box - 1] += 1;
  }
  return counts;
}

function barRow(
  label: string,
  value: string,
  fraction: number,
  tone: '' | 'is-good' | 'is-bad' = '',
): HTMLElement {
  const row = document.createElement('div');
  row.className = 'bar-row';

  const name = document.createElement('span');
  name.className = 'bar-label';
  name.textContent = label;

  const amount = document.createElement('span');
  amount.className = 'bar-value';
  amount.textContent = value;

  const track = document.createElement('div');
  track.className = 'bar-track';
  const fill = document.createElement('div');
  fill.className = `bar-fill ${tone}`.trim();
  fill.style.width = `${Math.round(Math.min(Math.max(fraction, 0), 1) * 100)}%`;
  track.append(fill);

  row.append(name, amount, track);
  return row;
}

function renderThemes(target: HTMLElement, puzzles: readonly Puzzle[], progress: Progress): void {
  const tallies = [...tallyByTheme(puzzles, progress).entries()].sort((left, right) => {
    const leftRate = left[1].reviews ? left[1].correct / left[1].reviews : 2;
    const rightRate = right[1].reviews ? right[1].correct / right[1].reviews : 2;
    return leftRate - rightRate;
  });
  target.replaceChildren();
  for (const [theme, tally] of tallies) {
    if (tally.reviews === 0) {
      target.append(
        barRow(themeLabel(theme), `${tally.puzzles} not drilled yet`, 0),
      );
      continue;
    }
    const rate = tally.correct / tally.reviews;
    target.append(
      barRow(
        themeLabel(theme),
        `${percent(rate)} of ${tally.reviews}`,
        rate,
        rate >= 0.7 ? 'is-good' : 'is-bad',
      ),
    );
  }
}

function renderRepeats(target: HTMLElement, puzzles: readonly Puzzle[]): void {
  const repeats = puzzles
    .filter((puzzle) => puzzle.seen_count > 1)
    .sort((left, right) => right.seen_count - left.seen_count)
    .slice(0, 10);

  target.replaceChildren();
  if (repeats.length === 0) {
    const empty = document.createElement('p');
    empty.className = 'hint';
    empty.textContent =
      'No repeats yet. Once the same mistake turns up in a second game, it lands here.';
    target.replaceWith(empty);
    return;
  }
  for (const puzzle of repeats) {
    const item = document.createElement('li');
    const move = document.createElement('span');
    move.className = 'repeat-move';
    move.textContent = `${puzzle.played_move_san} instead of ${puzzle.best_move_san}`;
    const meta = document.createElement('span');
    meta.className = 'repeat-meta';
    meta.textContent =
      `${puzzle.seen_count} times · ${themeText(puzzle)} · ` +
      `first ${formatDate(puzzle.first_seen)}, last ${formatDate(puzzle.last_seen)}`;
    item.append(move, meta);
    target.append(item);
  }
}

function renderBoxes(target: HTMLElement, puzzles: readonly Puzzle[], progress: Progress): void {
  const counts = boxCounts(puzzles, progress);
  const total = Math.max(puzzles.length, 1);
  target.replaceChildren();
  counts.forEach((count, offset) => {
    target.append(barRow(`Box ${offset + 1}`, `${count}`, count / total));
  });
}

async function main(): Promise<void> {
  installThemeToggle(document.getElementById('theme-toggle'));
  const progress = loadProgress();
  const today = todayIso();
  const notice = need<HTMLElement>('notice');

  let puzzles: Puzzle[];
  try {
    puzzles = (await loadPuzzles()).puzzles;
  } catch (error) {
    notice.hidden = false;
    notice.classList.add('is-error');
    notice.textContent =
      error instanceof PuzzleLoadError ? error.message : 'Could not load data/puzzles.json.';
    return;
  }

  const cards = Object.values(progress.cards);
  const reviews = cards.reduce((sum, card) => sum + card.reviews, 0);
  const correct = cards.reduce((sum, card) => sum + card.correct, 0);

  need<HTMLElement>('due-count').textContent = String(
    dueCount(puzzles.map((puzzle) => puzzle.id), progress.cards, today),
  );
  need<HTMLElement>('streak').textContent = String(progress.streak.current);
  need<HTMLElement>('best-streak').textContent = String(progress.streak.best);
  need<HTMLElement>('accuracy').textContent = reviews ? percent(correct / reviews) : '—';

  if (puzzles.length === 0) {
    notice.hidden = false;
    notice.textContent = 'No puzzles yet — run the analyser first.';
    return;
  }

  renderThemes(need<HTMLElement>('theme-table'), puzzles, progress);
  renderRepeats(need<HTMLElement>('repeats'), puzzles);
  renderBoxes(need<HTMLElement>('box-table'), puzzles, progress);
}

void main();
