/** Loading data/puzzles.json and narrowing it down with the filters. */

import { addDays } from './srs';
import type { Puzzle, PuzzleFile } from './types';

export const DEFAULT_PUZZLES_URL = './data/puzzles.json';

/** The schema this build understands. A newer file is reported rather than guessed at. */
export const SUPPORTED_SCHEMA = 1;

export class PuzzleLoadError extends Error {}

export async function loadPuzzles(url: string = DEFAULT_PUZZLES_URL): Promise<PuzzleFile> {
  let response: Response;
  try {
    response = await fetch(url, { cache: 'no-cache' });
  } catch (cause) {
    throw new PuzzleLoadError(`Could not reach ${url}.`, { cause });
  }
  if (!response.ok) {
    throw new PuzzleLoadError(`${url} came back as ${response.status}.`);
  }
  let parsed: unknown;
  try {
    parsed = await response.json();
  } catch (cause) {
    throw new PuzzleLoadError(`${url} is not valid JSON.`, { cause });
  }
  const file = parsed as Partial<PuzzleFile>;
  if (!Array.isArray(file.puzzles)) {
    throw new PuzzleLoadError(`${url} does not look like a blunderdrill puzzle file.`);
  }
  if ((file.schema_version ?? SUPPORTED_SCHEMA) > SUPPORTED_SCHEMA) {
    throw new PuzzleLoadError(
      `${url} uses schema version ${file.schema_version}, newer than this page understands.`,
    );
  }
  return {
    schema_version: file.schema_version ?? SUPPORTED_SCHEMA,
    generated_at: file.generated_at ?? '',
    puzzle_count: file.puzzles.length,
    puzzles: file.puzzles,
  };
}

export type DateWindow = 'all' | '7' | '30' | '90';

export interface Filters {
  theme: string;
  phase: string;
  timeControl: string;
  window: DateWindow;
}

export const ALL = 'all';

export function defaultFilters(): Filters {
  return { theme: ALL, phase: ALL, timeControl: ALL, window: ALL };
}

export function filterPuzzles(
  puzzles: readonly Puzzle[],
  filters: Filters,
  today: string,
): Puzzle[] {
  const cutoff =
    filters.window === ALL ? null : addDays(today, -Number(filters.window));
  return puzzles.filter((puzzle) => {
    if (filters.theme !== ALL && !puzzle.themes.includes(filters.theme)) return false;
    if (filters.phase !== ALL && puzzle.phase !== filters.phase) return false;
    if (filters.timeControl !== ALL && puzzle.time_control !== filters.timeControl) {
      return false;
    }
    if (cutoff && puzzle.date < cutoff) return false;
    return true;
  });
}

function distinct(values: readonly string[]): string[] {
  return [...new Set(values)].sort();
}

export function availableThemes(puzzles: readonly Puzzle[]): string[] {
  return distinct(puzzles.flatMap((puzzle) => puzzle.themes));
}

export function availablePhases(puzzles: readonly Puzzle[]): string[] {
  return distinct(puzzles.map((puzzle) => puzzle.phase));
}

export function availableTimeControls(puzzles: readonly Puzzle[]): string[] {
  return distinct(puzzles.map((puzzle) => puzzle.time_control));
}

/** Does this move count as a right answer? */
export function isCorrectAnswer(puzzle: Puzzle, uci: string): boolean {
  return puzzle.accepted_moves.some((move) => move.uci === uci);
}
