/**
 * Leitner-box scheduling.
 *
 * Five boxes. A right answer moves a position up a box and pushes it further
 * out; a wrong answer drops it straight back to box one, which is due the same
 * day, so mistakes come round again in the current session.
 *
 * Dates are plain `YYYY-MM-DD` strings. Day arithmetic is done in UTC on a
 * date-only value, so clock changes cannot shift a due date, while "today" is
 * read from the local clock, which is the day the person thinks they are in.
 */

export type Result = 'correct' | 'wrong';

export const BOX_INTERVALS_DAYS = [0, 1, 3, 7, 21] as const;
export const MAX_BOX = BOX_INTERVALS_DAYS.length;
export const FIRST_BOX = 1;

export interface CardState {
  /** 1 to MAX_BOX. */
  box: number;
  /** The first day this position should be shown again. */
  due: string;
  reviews: number;
  correct: number;
  lastResult: Result | null;
  lastReviewed: string | null;
}

export function todayIso(now: Date = new Date()): string {
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

export function addDays(iso: string, days: number): string {
  const [year, month, day] = iso.split('-').map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

export function daysBetween(from: string, to: string): number {
  const parse = (iso: string): number => {
    const [year, month, day] = iso.split('-').map(Number);
    return Date.UTC(year, month - 1, day);
  };
  return Math.round((parse(to) - parse(from)) / 86_400_000);
}

export function intervalForBox(box: number): number {
  const clamped = Math.min(Math.max(box, FIRST_BOX), MAX_BOX);
  return BOX_INTERVALS_DAYS[clamped - 1];
}

/** A position never drilled before: box one, due straight away. */
export function newCard(today: string): CardState {
  return {
    box: FIRST_BOX,
    due: today,
    reviews: 0,
    correct: 0,
    lastResult: null,
    lastReviewed: null,
  };
}

export function review(card: CardState, result: Result, today: string): CardState {
  const box = result === 'correct' ? Math.min(card.box + 1, MAX_BOX) : FIRST_BOX;
  return {
    box,
    due: addDays(today, intervalForBox(box)),
    reviews: card.reviews + 1,
    correct: card.correct + (result === 'correct' ? 1 : 0),
    lastResult: result,
    lastReviewed: today,
  };
}

export function isDue(card: CardState, today: string): boolean {
  return card.due <= today;
}

/** How many of these positions are waiting today, counting ones never seen. */
export function dueCount(
  ids: readonly string[],
  cards: Readonly<Record<string, CardState>>,
  today: string,
): number {
  let total = 0;
  for (const id of ids) {
    const card = cards[id];
    if (!card || isDue(card, today)) total += 1;
  }
  return total;
}

/**
 * Order positions for drilling: never-seen first, then the most overdue, then
 * the lowest box, so the ones being got wrong keep coming back.
 */
export function orderForDrill(
  ids: readonly string[],
  cards: Readonly<Record<string, CardState>>,
  today: string,
): string[] {
  const score = (id: string): [number, number, number] => {
    const card = cards[id];
    if (!card) return [0, 0, FIRST_BOX];
    return [1, -daysBetween(card.due, today), card.box];
  };
  return [...ids].sort((left, right) => {
    const a = score(left);
    const b = score(right);
    return a[0] - b[0] || a[1] - b[1] || a[2] - b[2];
  });
}

export function accuracy(card: CardState | undefined): number | null {
  if (!card || card.reviews === 0) return null;
  return card.correct / card.reviews;
}
