import { describe, expect, it } from 'vitest';

import {
  ALL,
  availablePhases,
  availableThemes,
  availableTimeControls,
  defaultFilters,
  filterPuzzles,
  isCorrectAnswer,
} from '../src/puzzles';
import { makePuzzle } from './fixtures';

const TODAY = '2026-11-30';

const SET = [
  makePuzzle({ id: 'a', themes: ['hung-piece'], phase: 'opening', time_control: 'blitz', date: '2026-11-29' }),
  makePuzzle({ id: 'b', themes: ['missed-mate', 'endgame'], phase: 'endgame', time_control: 'rapid', date: '2026-10-01' }),
  makePuzzle({ id: 'c', themes: ['hung-piece', 'missed-fork'], phase: 'middlegame', time_control: 'blitz', date: '2026-11-01' }),
];

describe('filters', () => {
  it('keeps everything by default', () => {
    expect(filterPuzzles(SET, defaultFilters(), TODAY)).toHaveLength(3);
  });

  it('narrows to one theme, matching any of a puzzle’s themes', () => {
    const result = filterPuzzles(SET, { ...defaultFilters(), theme: 'hung-piece' }, TODAY);
    expect(result.map((p) => p.id)).toEqual(['a', 'c']);
  });

  it('narrows by phase', () => {
    const result = filterPuzzles(SET, { ...defaultFilters(), phase: 'endgame' }, TODAY);
    expect(result.map((p) => p.id)).toEqual(['b']);
  });

  it('narrows by time control', () => {
    const result = filterPuzzles(SET, { ...defaultFilters(), timeControl: 'blitz' }, TODAY);
    expect(result.map((p) => p.id)).toEqual(['a', 'c']);
  });

  it('narrows by date window', () => {
    const result = filterPuzzles(SET, { ...defaultFilters(), window: '7' }, TODAY);
    expect(result.map((p) => p.id)).toEqual(['a']);
  });

  it('combines filters', () => {
    const result = filterPuzzles(
      SET,
      { theme: 'hung-piece', phase: 'opening', timeControl: 'blitz', window: '7' },
      TODAY,
    );
    expect(result.map((p) => p.id)).toEqual(['a']);
  });

  it('can come back empty', () => {
    const result = filterPuzzles(
      SET,
      { ...defaultFilters(), theme: 'missed-mate', phase: 'opening' },
      TODAY,
    );
    expect(result).toEqual([]);
  });
});

describe('filter choices', () => {
  it('lists every theme once, sorted', () => {
    expect(availableThemes(SET)).toEqual([
      'endgame',
      'hung-piece',
      'missed-fork',
      'missed-mate',
    ]);
  });

  it('lists the phases present', () => {
    expect(availablePhases(SET)).toEqual(['endgame', 'middlegame', 'opening']);
  });

  it('lists the time controls present', () => {
    expect(availableTimeControls(SET)).toEqual(['blitz', 'rapid']);
  });

  it('uses "all" as the catch-all value', () => {
    expect(defaultFilters()).toEqual({
      theme: ALL,
      phase: ALL,
      timeControl: ALL,
      window: ALL,
    });
  });
});

describe('marking an answer', () => {
  const puzzle = makePuzzle();

  it('accepts the best move', () => {
    expect(isCorrectAnswer(puzzle, 'd2d3')).toBe(true);
  });

  it('accepts another move the engine rated just as highly', () => {
    expect(isCorrectAnswer(puzzle, 'b1c3')).toBe(true);
  });

  it('rejects the move that was actually played', () => {
    expect(isCorrectAnswer(puzzle, 'f3g5')).toBe(false);
  });

  it('rejects anything else', () => {
    expect(isCorrectAnswer(puzzle, 'a2a4')).toBe(false);
  });

  it('matches on the full uci, promotion included', () => {
    const promo = makePuzzle({ accepted_moves: [{ uci: 'b7b8q', san: 'b8=Q' }] });
    expect(isCorrectAnswer(promo, 'b7b8q')).toBe(true);
    expect(isCorrectAnswer(promo, 'b7b8n')).toBe(false);
  });
});
