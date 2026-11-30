/** The drill page: show a position, take an answer, say what was right. */

import 'chessground/assets/chessground.base.css';
import 'chessground/assets/chessground.brown.css';
import 'chessground/assets/chessground.cburnett.css';
import './styles.css';

import type { Move } from 'chess.js';

import { type BoardHandle, createBoard } from './board';
import { formatDate, themeLabel, themeText, titleCase, whyLine } from './format';
import { downloadPgn } from './pgnExport';
import {
  ALL,
  type DateWindow,
  type Filters,
  PuzzleLoadError,
  availablePhases,
  availableThemes,
  availableTimeControls,
  defaultFilters,
  filterPuzzles,
  isCorrectAnswer,
  loadPuzzles,
} from './puzzles';
import {
  type Progress,
  loadFilterState,
  loadProgress,
  recordAnswer,
  resetProgress,
  saveFilterState,
  saveProgress,
} from './store';
import { dueCount, orderForDrill, todayIso } from './srs';
import { installThemeToggle } from './theme';
import type { Puzzle } from './types';

const PROMOTION_GLYPHS: Record<string, { white: string; black: string }> = {
  q: { white: '♕', black: '♛' },
  r: { white: '♖', black: '♜' },
  b: { white: '♗', black: '♝' },
  n: { white: '♘', black: '♞' },
};

function need<T extends Element>(id: string): T {
  const element = document.getElementById(id);
  if (!element) throw new Error(`missing element #${id}`);
  return element as unknown as T;
}

class Drill {
  private all: Puzzle[] = [];
  private queue: Puzzle[] = [];
  private index = 0;
  private answered = false;
  private progress: Progress = loadProgress();
  private filters: Filters = defaultFilters();
  private board: BoardHandle | null = null;
  private readonly today = todayIso();

  private readonly els = {
    prompt: need<HTMLElement>('prompt'),
    promptMeta: need<HTMLElement>('prompt-meta'),
    board: need<HTMLElement>('board'),
    verdict: need<HTMLElement>('verdict'),
    verdictHead: need<HTMLElement>('verdict-head'),
    verdictBest: need<HTMLElement>('verdict-best'),
    verdictPlayed: need<HTMLElement>('verdict-played'),
    verdictWhy: need<HTMLElement>('verdict-why'),
    verdictThemes: need<HTMLElement>('verdict-themes'),
    verdictLink: need<HTMLAnchorElement>('verdict-link'),
    dueCount: need<HTMLElement>('due-count'),
    streak: need<HTMLElement>('streak'),
    setSize: need<HTMLElement>('set-size'),
    generatedAt: need<HTMLElement>('generated-at'),
    notice: need<HTMLElement>('notice'),
    drill: need<HTMLElement>('drill'),
    next: need<HTMLButtonElement>('next'),
    reveal: need<HTMLButtonElement>('reveal'),
    flip: need<HTMLButtonElement>('flip'),
    exportPgn: need<HTMLButtonElement>('export-pgn'),
    resetProgress: need<HTMLButtonElement>('reset-progress'),
    promotion: need<HTMLDialogElement>('promotion'),
    promotionChoices: need<HTMLElement>('promotion-choices'),
    theme: need<HTMLSelectElement>('filter-theme'),
    phase: need<HTMLSelectElement>('filter-phase'),
    time: need<HTMLSelectElement>('filter-time'),
    window: need<HTMLSelectElement>('filter-window'),
  };

  async start(): Promise<void> {
    installThemeToggle(document.getElementById('theme-toggle'));
    this.bindControls();
    try {
      const file = await loadPuzzles();
      this.all = file.puzzles;
      if (file.generated_at) {
        this.els.generatedAt.textContent = `Puzzles last updated ${file.generated_at.slice(0, 10)}.`;
      }
    } catch (error) {
      this.showLoadError(error);
      return;
    }
    if (this.all.length === 0) {
      this.showNotice(
        'No puzzles yet. Run the analyser over some games you lost, commit ' +
          '<code>data/puzzles.json</code>, and this page will fill up.',
      );
      return;
    }
    this.restoreFilters();
    this.populateFilters();
    this.board = createBoard(this.els.board, {
      onAnswer: (uci) => this.handleAnswer(uci),
      askPromotion: (options) => this.askPromotion(options),
    });
    this.rebuildQueue();
  }

  private bindControls(): void {
    this.els.next.addEventListener('click', () => this.advance());
    this.els.reveal.addEventListener('click', () => this.reveal());
    this.els.flip.addEventListener('click', () => this.board?.flip());
    this.els.exportPgn.addEventListener('click', () => {
      if (this.queue.length > 0) downloadPgn(this.queue);
    });
    this.els.resetProgress.addEventListener('click', () => {
      if (!confirm('Clear every box and streak on this device?')) return;
      resetProgress();
      this.progress = loadProgress();
      this.rebuildQueue();
    });
    for (const select of [
      this.els.theme,
      this.els.phase,
      this.els.time,
      this.els.window,
    ]) {
      select.addEventListener('change', () => this.onFilterChange());
    }
  }

  private restoreFilters(): void {
    const stored = loadFilterState();
    this.filters = {
      theme: stored.theme ?? ALL,
      phase: stored.phase ?? ALL,
      timeControl: stored.timeControl ?? ALL,
      window: (stored.window as DateWindow) ?? ALL,
    };
  }

  private populateFilters(): void {
    const fill = (
      select: HTMLSelectElement,
      values: readonly string[],
      anyLabel: string,
      label: (value: string) => string,
      selected: string,
    ): void => {
      select.replaceChildren();
      const any = document.createElement('option');
      any.value = ALL;
      any.textContent = anyLabel;
      select.append(any);
      for (const value of values) {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = label(value);
        select.append(option);
      }
      select.value = values.includes(selected) ? selected : ALL;
    };

    fill(this.els.theme, availableThemes(this.all), 'Every theme', themeLabel, this.filters.theme);
    fill(this.els.phase, availablePhases(this.all), 'Every phase', titleCase, this.filters.phase);
    fill(
      this.els.time,
      availableTimeControls(this.all),
      'Every time control',
      titleCase,
      this.filters.timeControl,
    );
    this.els.window.value = this.filters.window;
  }

  private onFilterChange(): void {
    this.filters = {
      theme: this.els.theme.value,
      phase: this.els.phase.value,
      timeControl: this.els.time.value,
      window: this.els.window.value as DateWindow,
    };
    saveFilterState({ ...this.filters });
    this.rebuildQueue();
  }

  private rebuildQueue(): void {
    const matching = filterPuzzles(this.all, this.filters, this.today);
    const byId = new Map(matching.map((puzzle) => [puzzle.id, puzzle]));
    const order = orderForDrill([...byId.keys()], this.progress.cards, this.today);
    this.queue = order.map((id) => byId.get(id)!).filter(Boolean);
    this.index = 0;
    this.refreshChips();
    if (this.queue.length === 0) {
      this.els.drill.hidden = true;
      this.showNotice('Nothing matches those filters. Try widening them.');
      return;
    }
    this.hideNotice();
    this.els.drill.hidden = false;
    this.present();
  }

  private refreshChips(): void {
    const ids = this.queue.map((puzzle) => puzzle.id);
    this.els.dueCount.textContent = String(
      dueCount(ids, this.progress.cards, this.today),
    );
    this.els.streak.textContent = String(this.progress.streak.current);
    this.els.setSize.textContent = String(this.queue.length);
  }

  private current(): Puzzle | null {
    return this.queue[this.index] ?? null;
  }

  private present(): void {
    const puzzle = this.current();
    if (!puzzle) {
      this.finish();
      return;
    }
    this.answered = false;
    this.els.verdict.hidden = true;
    this.els.verdict.classList.remove('is-correct', 'is-wrong');
    this.els.reveal.disabled = false;
    this.els.next.textContent = 'Skip';
    this.els.prompt.textContent = `${titleCase(puzzle.side_to_move)} to move — find the best move`;

    const card = this.progress.cards[puzzle.id];
    const boxNote = card ? `box ${card.box}` : 'new';
    const repeatNote = puzzle.seen_count > 1 ? ` · seen ${puzzle.seen_count}×` : '';
    this.els.promptMeta.textContent =
      `${formatDate(puzzle.date)} · ${puzzle.time_control} · ${puzzle.phase} · ` +
      `${boxNote}${repeatNote} · ${this.index + 1} of ${this.queue.length}`;

    this.board?.present(puzzle);
  }

  private handleAnswer(uci: string): void {
    const puzzle = this.current();
    if (!puzzle || this.answered) return;
    this.answered = true;

    const correct = isCorrectAnswer(puzzle, uci);
    this.progress = recordAnswer(
      this.progress,
      puzzle.id,
      correct ? 'correct' : 'wrong',
      this.today,
    );
    saveProgress(this.progress);

    const played = puzzle.accepted_moves.find((move) => move.uci === uci);
    this.els.verdict.hidden = false;
    this.els.verdict.classList.toggle('is-correct', correct);
    this.els.verdict.classList.toggle('is-wrong', !correct);
    this.els.verdictHead.textContent = correct
      ? played && played.uci !== puzzle.best_move_uci
        ? `Correct — ${played.san} is good enough here`
        : 'Correct'
      : 'Not this time';
    this.els.verdictBest.textContent = puzzle.best_move_san;
    this.els.verdictPlayed.textContent = puzzle.played_move_san;
    this.els.verdictWhy.textContent = whyLine(puzzle);
    this.els.verdictThemes.textContent = themeText(puzzle);

    if (puzzle.game_url) {
      this.els.verdictLink.href = puzzle.game_url;
      this.els.verdictLink.hidden = false;
    } else {
      this.els.verdictLink.hidden = true;
    }

    this.els.next.textContent = 'Next';
    this.els.reveal.disabled = false;
    if (!correct) {
      // Show the move that was there, after a beat so the wrong move is seen first.
      window.setTimeout(() => this.board?.showMove(puzzle.best_move_uci), 700);
    }
    this.refreshChips();
  }

  private reveal(): void {
    const puzzle = this.current();
    if (!puzzle) return;
    if (!this.answered) {
      // Asking to be shown counts as getting it wrong.
      this.answered = true;
      this.progress = recordAnswer(this.progress, puzzle.id, 'wrong', this.today);
      saveProgress(this.progress);
      this.els.verdict.hidden = false;
      this.els.verdict.classList.add('is-wrong');
      this.els.verdictHead.textContent = 'Shown';
      this.els.verdictBest.textContent = puzzle.best_move_san;
      this.els.verdictPlayed.textContent = puzzle.played_move_san;
      this.els.verdictWhy.textContent = whyLine(puzzle);
      this.els.verdictThemes.textContent = themeText(puzzle);
      this.els.verdictLink.hidden = !puzzle.game_url;
      if (puzzle.game_url) this.els.verdictLink.href = puzzle.game_url;
      this.els.next.textContent = 'Next';
      this.refreshChips();
    }
    this.board?.showMove(puzzle.best_move_uci);
  }

  private advance(): void {
    this.index += 1;
    if (this.index >= this.queue.length) {
      this.finish();
      return;
    }
    this.present();
  }

  private finish(): void {
    this.els.drill.hidden = true;
    const due = dueCount(
      this.queue.map((puzzle) => puzzle.id),
      this.progress.cards,
      this.today,
    );
    const message =
      due > 0
        ? `That is the set. ${due} position${due === 1 ? '' : 's'} are still due — go round again?`
        : 'That is everything due today. Come back tomorrow, or widen the filters.';
    this.showNotice(message, { again: true });
  }

  private askPromotion(options: readonly Move[]): Promise<Move | null> {
    const side = options[0]?.color === 'w' ? 'white' : 'black';
    return new Promise((resolve) => {
      this.els.promotionChoices.replaceChildren();
      const close = (choice: Move | null): void => {
        this.els.promotion.close();
        resolve(choice);
      };
      for (const option of options) {
        const button = document.createElement('button');
        button.type = 'button';
        const glyphs = PROMOTION_GLYPHS[option.promotion ?? 'q'];
        button.textContent = glyphs ? glyphs[side] : (option.promotion ?? '?');
        button.setAttribute('aria-label', option.san);
        button.addEventListener('click', () => close(option));
        this.els.promotionChoices.append(button);
      }
      this.els.promotion.addEventListener('cancel', () => close(null), { once: true });
      this.els.promotion.showModal();
    });
  }

  private showNotice(html: string, options: { again?: boolean } = {}): void {
    this.els.notice.hidden = false;
    this.els.notice.classList.remove('is-error');
    this.els.notice.innerHTML = `<p>${html}</p>`;
    if (options.again) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'primary-button';
      button.textContent = 'Go round again';
      button.addEventListener('click', () => this.rebuildQueue());
      this.els.notice.append(button);
    }
  }

  private hideNotice(): void {
    this.els.notice.hidden = true;
  }

  private showLoadError(error: unknown): void {
    const detail =
      error instanceof PuzzleLoadError
        ? error.message
        : 'Could not load data/puzzles.json.';
    this.els.drill.hidden = true;
    this.els.notice.hidden = false;
    this.els.notice.classList.add('is-error');
    this.els.notice.innerHTML =
      `<p><strong>${detail}</strong></p>` +
      '<p class="hint">Running locally? <code>npm run dev</code> copies the file in. ' +
      'On GitHub Pages it is published alongside the site by the deploy workflow.</p>';
  }
}

void new Drill().start();
