import { describe, expect, it } from 'vitest';

import { evalText, swingText, themeLabel, themeText, whyLine } from '../src/format';
import { puzzleToPgn, puzzlesToPgn } from '../src/pgnExport';
import { makePuzzle } from './fixtures';

describe('labels', () => {
  it('spells out a known theme', () => {
    expect(themeLabel('hung-piece')).toBe('Hung piece');
    expect(themeLabel('allowed-mate')).toBe('Allowed mate');
  });

  it('makes something readable out of an unknown theme', () => {
    expect(themeLabel('some-new-thing')).toBe('Some new thing');
  });

  it('joins a puzzle’s themes', () => {
    const puzzle = makePuzzle({ themes: ['missed-mate', 'endgame'] });
    expect(themeText(puzzle)).toBe('Missed mate · Endgame');
  });
});

describe('evaluations', () => {
  it('shows a positive score with a sign', () => {
    expect(evalText(26)).toBe('+0.26');
  });

  it('shows a negative score', () => {
    expect(evalText(-436)).toBe('-4.36');
  });

  it('describes a mate score rather than printing it', () => {
    expect(evalText(9_999)).toBe('mate for you');
    expect(evalText(-9_999)).toBe('mate against you');
  });

  it('reports a swing in pawns', () => {
    expect(swingText(makePuzzle({ eval_swing_cp: 451 }))).toBe('4.5 pawns');
  });

  it('describes a missed mate instead of counting pawns', () => {
    expect(swingText(makePuzzle({ best_is_mate: true }))).toBe('a forced mate');
  });
});

describe('why line', () => {
  it('explains an ordinary blunder', () => {
    const line = whyLine(makePuzzle());
    expect(line).toContain('Ng5 gave away 4.5 pawns');
    expect(line).toContain('+0.15 down to -4.36');
  });

  it('mentions that more than one move was good enough', () => {
    expect(whyLine(makePuzzle())).toContain('2 moves were good enough here');
  });

  it('says nothing about alternatives when there is only one answer', () => {
    const only = makePuzzle({ accepted_moves: [{ uci: 'd2d3', san: 'd3' }] });
    expect(whyLine(only)).not.toContain('good enough here');
  });

  it('explains a missed mate', () => {
    const puzzle = makePuzzle({
      best_is_mate: true,
      mate_in: 2,
      best_move_san: 'Qxf7#',
    });
    expect(whyLine(puzzle)).toContain('Qxf7# forces mate in 2');
  });

  it('explains walking into mate', () => {
    const puzzle = makePuzzle({ allows_mate: true });
    expect(whyLine(puzzle)).toContain('Ng5 walks into a forced mate');
  });
});

describe('pgn export', () => {
  it('writes a setup position and both moves', () => {
    const text = puzzleToPgn(makePuzzle());
    expect(text).toContain('[SetUp "1"]');
    expect(text).toContain(`[FEN "${makePuzzle().fen}"]`);
    expect(text).toContain('4. d3 { the move to find }');
    expect(text).toContain('( 4. Ng5 { played in the game } )');
  });

  it('numbers a black move with an ellipsis', () => {
    const puzzle = makePuzzle({
      side_to_move: 'black',
      move_number: 14,
      best_move_san: 'Nf6',
    });
    expect(puzzleToPgn(puzzle)).toContain('14... Nf6 { the move to find }');
  });

  it('names the side that has to find the move', () => {
    const puzzle = makePuzzle({ side_to_move: 'black' });
    expect(puzzleToPgn(puzzle)).toContain('[Black "Find the best move"]');
    expect(puzzleToPgn(puzzle)).toContain('[White "?"]');
  });

  it('does not let a quote in a header break the file', () => {
    const puzzle = makePuzzle({ game_url: 'https://x/"evil"' });
    expect(puzzleToPgn(puzzle)).toContain("[Site \"https://x/'evil'\"]");
  });

  it('separates several puzzles', () => {
    const text = puzzlesToPgn([makePuzzle({ id: 'a' }), makePuzzle({ id: 'b' })]);
    expect(text.match(/\[Event /g)).toHaveLength(2);
  });
});
