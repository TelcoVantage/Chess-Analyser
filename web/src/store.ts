/**
 * Progress kept in localStorage.
 *
 * Every read and write is guarded: a private window, cleared site data or a
 * blocked origin all make localStorage throw, and the drill still has to work.
 */

import { type CardState, type Result, newCard, review, todayIso } from './srs';

const PROGRESS_KEY = 'blunderdrill.progress.v1';
const THEME_KEY = 'blunderdrill.theme.v1';
const FILTERS_KEY = 'blunderdrill.filters.v1';
export const PROGRESS_VERSION = 1;

export interface Streak {
  current: number;
  best: number;
}

export interface Progress {
  version: number;
  cards: Record<string, CardState>;
  streak: Streak;
  answeredToday: { date: string; count: number };
}

export function emptyProgress(): Progress {
  return {
    version: PROGRESS_VERSION,
    cards: {},
    streak: { current: 0, best: 0 },
    answeredToday: { date: todayIso(), count: 0 },
  };
}

function isCard(value: unknown): value is CardState {
  if (typeof value !== 'object' || value === null) return false;
  const card = value as Partial<CardState>;
  return typeof card.box === 'number' && typeof card.due === 'string';
}

/** Accept only what we recognise, so a stale or hand-edited blob cannot break the page. */
export function parseProgress(raw: string | null): Progress {
  if (!raw) return emptyProgress();
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return emptyProgress();
  }
  if (typeof parsed !== 'object' || parsed === null) return emptyProgress();
  const candidate = parsed as Partial<Progress>;
  if (candidate.version !== PROGRESS_VERSION) return emptyProgress();

  const cards: Record<string, CardState> = {};
  for (const [id, card] of Object.entries(candidate.cards ?? {})) {
    if (isCard(card)) {
      cards[id] = {
        box: card.box,
        due: card.due,
        reviews: card.reviews ?? 0,
        correct: card.correct ?? 0,
        lastResult: card.lastResult ?? null,
        lastReviewed: card.lastReviewed ?? null,
      };
    }
  }
  const base = emptyProgress();
  return {
    version: PROGRESS_VERSION,
    cards,
    streak: {
      current: candidate.streak?.current ?? 0,
      best: candidate.streak?.best ?? 0,
    },
    answeredToday: candidate.answeredToday ?? base.answeredToday,
  };
}

export function loadProgress(): Progress {
  try {
    return parseProgress(localStorage.getItem(PROGRESS_KEY));
  } catch {
    return emptyProgress();
  }
}

export function saveProgress(progress: Progress): void {
  try {
    localStorage.setItem(PROGRESS_KEY, JSON.stringify(progress));
  } catch {
    /* Nothing to do: the drill works, it just will not be remembered. */
  }
}

export function resetProgress(): void {
  try {
    localStorage.removeItem(PROGRESS_KEY);
  } catch {
    /* ignore */
  }
}

/** Fold one answer into the progress record. Pure, so it is easy to test. */
export function recordAnswer(
  progress: Progress,
  puzzleId: string,
  result: Result,
  today: string,
): Progress {
  const existing = progress.cards[puzzleId] ?? newCard(today);
  const current = result === 'correct' ? progress.streak.current + 1 : 0;
  const answered =
    progress.answeredToday.date === today
      ? { date: today, count: progress.answeredToday.count + 1 }
      : { date: today, count: 1 };
  return {
    version: PROGRESS_VERSION,
    cards: { ...progress.cards, [puzzleId]: review(existing, result, today) },
    streak: { current, best: Math.max(current, progress.streak.best) },
    answeredToday: answered,
  };
}

export type Theme = 'light' | 'dark' | 'system';

export function loadTheme(): Theme {
  try {
    const stored = localStorage.getItem(THEME_KEY);
    if (stored === 'light' || stored === 'dark' || stored === 'system') return stored;
  } catch {
    /* ignore */
  }
  return 'system';
}

export function saveTheme(theme: Theme): void {
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    /* ignore */
  }
}

/** Remember the chosen filters, so the phone opens where it was left. */
export function loadFilterState(): Record<string, string> {
  try {
    const raw = localStorage.getItem(FILTERS_KEY);
    if (!raw) return {};
    const parsed: unknown = JSON.parse(raw);
    if (typeof parsed !== 'object' || parsed === null) return {};
    const out: Record<string, string> = {};
    for (const [key, value] of Object.entries(parsed)) {
      if (typeof value === 'string') out[key] = value;
    }
    return out;
  } catch {
    return {};
  }
}

export function saveFilterState(filters: Record<string, string>): void {
  try {
    localStorage.setItem(FILTERS_KEY, JSON.stringify(filters));
  } catch {
    /* ignore */
  }
}
