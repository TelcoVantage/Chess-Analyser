import { describe, expect, it } from 'vitest';

import {
  BOX_INTERVALS_DAYS,
  type CardState,
  FIRST_BOX,
  MAX_BOX,
  accuracy,
  addDays,
  daysBetween,
  dueCount,
  intervalForBox,
  isDue,
  newCard,
  orderForDrill,
  review,
  todayIso,
} from '../src/srs';

const TODAY = '2026-11-30';

function card(overrides: Partial<CardState> = {}): CardState {
  return { ...newCard(TODAY), ...overrides };
}

describe('dates', () => {
  it('reads today from the local clock', () => {
    expect(todayIso(new Date(2026, 10, 30, 23, 30))).toBe('2026-11-30');
  });

  it('adds days across a month boundary', () => {
    expect(addDays('2026-11-28', 7)).toBe('2026-12-05');
  });

  it('subtracts days', () => {
    expect(addDays('2026-12-05', -7)).toBe('2026-11-28');
  });

  it('adds days across a year boundary', () => {
    expect(addDays('2026-12-28', 7)).toBe('2027-01-04');
  });

  it('handles a leap day', () => {
    expect(addDays('2028-02-28', 1)).toBe('2028-02-29');
  });

  it('is unaffected by a daylight saving change', () => {
    // The UK clocks go back on 25 October 2026.
    expect(addDays('2026-10-24', 3)).toBe('2026-10-27');
    expect(daysBetween('2026-10-24', '2026-10-27')).toBe(3);
  });

  it('measures the gap between two days', () => {
    expect(daysBetween('2026-11-30', '2026-12-07')).toBe(7);
    expect(daysBetween('2026-12-07', '2026-11-30')).toBe(-7);
  });
});

describe('boxes', () => {
  it('starts a new position in box one, due straight away', () => {
    const fresh = newCard(TODAY);
    expect(fresh.box).toBe(FIRST_BOX);
    expect(fresh.due).toBe(TODAY);
    expect(isDue(fresh, TODAY)).toBe(true);
  });

  it('has an interval for every box', () => {
    expect(BOX_INTERVALS_DAYS).toHaveLength(MAX_BOX);
  });

  it('clamps an out-of-range box to a real interval', () => {
    expect(intervalForBox(0)).toBe(BOX_INTERVALS_DAYS[0]);
    expect(intervalForBox(99)).toBe(BOX_INTERVALS_DAYS[MAX_BOX - 1]);
  });

  it('moves a right answer up a box and pushes it out', () => {
    const answered = review(card(), 'correct', TODAY);
    expect(answered.box).toBe(2);
    expect(answered.due).toBe(addDays(TODAY, 1));
    expect(isDue(answered, TODAY)).toBe(false);
  });

  it('pushes each further right answer out further', () => {
    let state = card();
    const dues: string[] = [];
    for (let step = 0; step < MAX_BOX; step += 1) {
      state = review(state, 'correct', TODAY);
      dues.push(state.due);
    }
    expect(state.box).toBe(MAX_BOX);
    expect(dues).toEqual([
      addDays(TODAY, 1),
      addDays(TODAY, 3),
      addDays(TODAY, 7),
      addDays(TODAY, 21),
      addDays(TODAY, 21),
    ]);
  });

  it('does not climb past the last box', () => {
    const topped = review(card({ box: MAX_BOX }), 'correct', TODAY);
    expect(topped.box).toBe(MAX_BOX);
  });

  it('sends a wrong answer back to box one, due the same day', () => {
    const slipped = review(card({ box: 4 }), 'wrong', TODAY);
    expect(slipped.box).toBe(FIRST_BOX);
    expect(slipped.due).toBe(TODAY);
    expect(isDue(slipped, TODAY)).toBe(true);
  });

  it('counts reviews and right answers', () => {
    let state = card();
    state = review(state, 'correct', TODAY);
    state = review(state, 'wrong', TODAY);
    state = review(state, 'correct', TODAY);
    expect(state.reviews).toBe(3);
    expect(state.correct).toBe(2);
    expect(state.lastResult).toBe('correct');
    expect(state.lastReviewed).toBe(TODAY);
  });

  it('treats a position due earlier as still due', () => {
    expect(isDue(card({ due: '2026-11-01' }), TODAY)).toBe(true);
  });
});

describe('due today', () => {
  it('counts a position never seen', () => {
    expect(dueCount(['a'], {}, TODAY)).toBe(1);
  });

  it('does not count one scheduled for later', () => {
    const cards = { a: card({ due: addDays(TODAY, 3) }) };
    expect(dueCount(['a'], cards, TODAY)).toBe(0);
  });

  it('counts one that has come round again', () => {
    const cards = { a: card({ due: '2026-11-20' }) };
    expect(dueCount(['a'], cards, TODAY)).toBe(1);
  });

  it('adds up a mixed set', () => {
    const cards = {
      a: card({ due: TODAY }),
      b: card({ due: addDays(TODAY, 5) }),
      c: card({ due: '2026-01-01' }),
    };
    expect(dueCount(['a', 'b', 'c', 'never-seen'], cards, TODAY)).toBe(3);
  });

  it('is zero for an empty set', () => {
    expect(dueCount([], {}, TODAY)).toBe(0);
  });
});

describe('drill order', () => {
  it('puts positions never seen first', () => {
    const cards = { seen: card({ due: TODAY }) };
    expect(orderForDrill(['seen', 'fresh'], cards, TODAY)[0]).toBe('fresh');
  });

  it('puts the most overdue before the rest', () => {
    const cards = {
      slightly: card({ due: '2026-11-29' }),
      badly: card({ due: '2026-10-01' }),
    };
    expect(orderForDrill(['slightly', 'badly'], cards, TODAY)).toEqual([
      'badly',
      'slightly',
    ]);
  });

  it('breaks a tie by putting the lower box first', () => {
    const cards = {
      high: card({ due: TODAY, box: 4 }),
      low: card({ due: TODAY, box: 1 }),
    };
    expect(orderForDrill(['high', 'low'], cards, TODAY)).toEqual(['low', 'high']);
  });

  it('keeps every position in the set', () => {
    const ids = ['a', 'b', 'c'];
    expect(orderForDrill(ids, {}, TODAY).sort()).toEqual(ids);
  });

  it('does not change the set it was given', () => {
    const ids = ['b', 'a'];
    orderForDrill(ids, {}, TODAY);
    expect(ids).toEqual(['b', 'a']);
  });
});

describe('accuracy', () => {
  it('is unknown before any answer', () => {
    expect(accuracy(card())).toBeNull();
    expect(accuracy(undefined)).toBeNull();
  });

  it('is the share of right answers', () => {
    expect(accuracy(card({ reviews: 4, correct: 3 }))).toBe(0.75);
  });
});
