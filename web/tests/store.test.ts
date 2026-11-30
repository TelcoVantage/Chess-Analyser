import { describe, expect, it } from 'vitest';

import {
  PROGRESS_VERSION,
  emptyProgress,
  loadProgress,
  parseProgress,
  recordAnswer,
} from '../src/store';

const TODAY = '2026-11-30';

describe('parseProgress', () => {
  it('starts empty when there is nothing stored', () => {
    expect(parseProgress(null)).toEqual(emptyProgress());
  });

  it('ignores a blob that is not JSON', () => {
    expect(parseProgress('{broken').cards).toEqual({});
  });

  it('ignores a blob from an older version', () => {
    const stale = JSON.stringify({ version: 0, cards: { a: { box: 3, due: TODAY } } });
    expect(parseProgress(stale).cards).toEqual({});
  });

  it('keeps cards it recognises', () => {
    const stored = JSON.stringify({
      version: PROGRESS_VERSION,
      cards: { a: { box: 3, due: '2026-12-05', reviews: 4, correct: 3 } },
      streak: { current: 2, best: 9 },
    });
    const progress = parseProgress(stored);
    expect(progress.cards.a).toEqual({
      box: 3,
      due: '2026-12-05',
      reviews: 4,
      correct: 3,
      lastResult: null,
      lastReviewed: null,
    });
    expect(progress.streak).toEqual({ current: 2, best: 9 });
  });

  it('drops a card that is missing its fields', () => {
    const stored = JSON.stringify({
      version: PROGRESS_VERSION,
      cards: { good: { box: 1, due: TODAY }, bad: { nonsense: true } },
    });
    expect(Object.keys(parseProgress(stored).cards)).toEqual(['good']);
  });

  it('survives localStorage not being there at all', () => {
    // The test environment is plain node, so this is the private-window case.
    expect(loadProgress()).toEqual(expect.objectContaining({ cards: {} }));
  });
});

describe('recordAnswer', () => {
  it('creates a card the first time a position is answered', () => {
    const progress = recordAnswer(emptyProgress(), 'bd_one', 'correct', TODAY);
    expect(progress.cards.bd_one.box).toBe(2);
    expect(progress.cards.bd_one.reviews).toBe(1);
  });

  it('builds up a streak of right answers', () => {
    let progress = emptyProgress();
    progress = recordAnswer(progress, 'a', 'correct', TODAY);
    progress = recordAnswer(progress, 'b', 'correct', TODAY);
    expect(progress.streak).toEqual({ current: 2, best: 2 });
  });

  it('resets the streak on a wrong answer but remembers the best', () => {
    let progress = emptyProgress();
    progress = recordAnswer(progress, 'a', 'correct', TODAY);
    progress = recordAnswer(progress, 'b', 'correct', TODAY);
    progress = recordAnswer(progress, 'c', 'wrong', TODAY);
    expect(progress.streak).toEqual({ current: 0, best: 2 });
  });

  it('counts the answers given today', () => {
    let progress = emptyProgress();
    progress = recordAnswer(progress, 'a', 'correct', TODAY);
    progress = recordAnswer(progress, 'b', 'wrong', TODAY);
    expect(progress.answeredToday).toEqual({ date: TODAY, count: 2 });
  });

  it('starts the daily count again on a new day', () => {
    let progress = recordAnswer(emptyProgress(), 'a', 'correct', TODAY);
    progress = recordAnswer(progress, 'b', 'correct', '2026-12-01');
    expect(progress.answeredToday).toEqual({ date: '2026-12-01', count: 1 });
  });

  it('does not change the record it was given', () => {
    const before = emptyProgress();
    recordAnswer(before, 'a', 'correct', TODAY);
    expect(before.cards).toEqual({});
  });
});
