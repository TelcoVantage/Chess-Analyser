/** The shape of data/puzzles.json, as written by the analyser. */

export type Phase = 'opening' | 'middlegame' | 'endgame';
export type Side = 'white' | 'black';

export interface MoveOption {
  uci: string;
  san: string;
}

export interface Occurrence {
  game_id: string;
  date: string;
  game_url: string | null;
}

export interface Puzzle {
  id: string;
  fen: string;
  side_to_move: Side;
  best_move_uci: string;
  best_move_san: string;
  /** Every move the analyser rated within a whisker of the best one. */
  accepted_moves: MoveOption[];
  played_move_uci: string;
  played_move_san: string;
  eval_before_cp: number;
  eval_after_cp: number;
  eval_swing_cp: number;
  best_is_mate: boolean;
  mate_in: number | null;
  allows_mate: boolean;
  themes: string[];
  phase: Phase;
  time_control: string;
  source: string;
  game_id: string;
  game_url: string | null;
  date: string;
  ply: number;
  move_number: number;
  depth: number;
  engine: string;
  first_seen: string;
  last_seen: string;
  seen_count: number;
  occurrences: Occurrence[];
}

export interface PuzzleFile {
  schema_version: number;
  generated_at: string;
  puzzle_count: number;
  puzzles: Puzzle[];
}
