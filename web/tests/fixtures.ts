import type { Puzzle } from '../src/types';

export function makePuzzle(overrides: Partial<Puzzle> = {}): Puzzle {
  return {
    id: 'bd_one',
    fen: 'r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4',
    side_to_move: 'white',
    best_move_uci: 'd2d3',
    best_move_san: 'd3',
    accepted_moves: [
      { uci: 'd2d3', san: 'd3' },
      { uci: 'b1c3', san: 'Nc3' },
    ],
    played_move_uci: 'f3g5',
    played_move_san: 'Ng5',
    eval_before_cp: 15,
    eval_after_cp: -436,
    eval_swing_cp: 451,
    best_is_mate: false,
    mate_in: null,
    allows_mate: false,
    themes: ['hung-piece'],
    phase: 'opening',
    time_control: 'rapid',
    source: 'chesscom',
    game_id: 'g1',
    game_url: 'https://example.test/game/1',
    date: '2026-11-25',
    ply: 6,
    move_number: 4,
    depth: 14,
    engine: 'Stockfish 17.1',
    first_seen: '2026-11-30',
    last_seen: '2026-11-30',
    seen_count: 1,
    occurrences: [{ game_id: 'g1', date: '2026-11-25', game_url: null }],
    ...overrides,
  };
}
