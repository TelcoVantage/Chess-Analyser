/** Chessground plus chess.js: legal drag-and-drop on a real board. */

import { Chess, type Move } from 'chess.js';
import { Chessground } from 'chessground';
import type { Api } from 'chessground/api';
import type { Color, Dests, Key } from 'chessground/types';

import type { Puzzle } from './types';

/** Asks the person which piece to promote to. Resolves to a UCI move, or null if cancelled. */
export type PromotionChooser = (options: readonly Move[]) => Promise<Move | null>;

export interface BoardHandlers {
  onAnswer: (uci: string) => void;
  askPromotion: PromotionChooser;
}

export interface BoardHandle {
  /** Show a puzzle and hand control to the player. */
  present: (puzzle: Puzzle) => void;
  /** Replay a move from the puzzle position, with animation. */
  showMove: (uci: string) => void;
  /** Put the puzzle position back, still locked. */
  restore: () => void;
  flip: () => void;
  destroy: () => void;
}

function legalDests(chess: Chess): Dests {
  const dests = new Map<Key, Key[]>();
  for (const move of chess.moves({ verbose: true }) as Move[]) {
    const from = move.from as Key;
    const to = move.to as Key;
    const existing = dests.get(from);
    if (existing) {
      if (!existing.includes(to)) existing.push(to);
    } else {
      dests.set(from, [to]);
    }
  }
  return dests;
}

export function createBoard(element: HTMLElement, handlers: BoardHandlers): BoardHandle {
  let puzzle: Puzzle | null = null;
  let chess = new Chess();
  let orientation: Color = 'white';

  const ground: Api = Chessground(element, {
    coordinates: true,
    autoCastle: true,
    // Lichess's own default: stops a drag from scrolling the page on a phone.
    blockTouchScroll: true,
    highlight: { lastMove: true, check: true },
    animation: { enabled: true, duration: 220 },
    draggable: { enabled: true, showGhost: true },
    movable: { free: false, showDests: true },
    drawable: { enabled: false },
  });

  function lockedConfig(): Parameters<Api['set']>[0] {
    return {
      movable: { color: undefined, dests: new Map() },
      draggable: { enabled: false },
    };
  }

  function playerConfig(): Parameters<Api['set']>[0] {
    if (!puzzle) return lockedConfig();
    return {
      movable: {
        free: false,
        color: puzzle.side_to_move,
        dests: legalDests(chess),
        showDests: true,
      },
      draggable: { enabled: true },
    };
  }

  async function handleMove(orig: Key, dest: Key): Promise<void> {
    if (!puzzle) return;
    const candidates = (chess.moves({ verbose: true }) as Move[]).filter(
      (move) => move.from === orig && move.to === dest,
    );
    if (candidates.length === 0) {
      ground.set({ fen: puzzle.fen, ...playerConfig() });
      return;
    }

    let chosen: Move | null = candidates[0];
    if (candidates.length > 1 && candidates.every((move) => move.promotion)) {
      chosen = await handlers.askPromotion(candidates);
    }
    if (!chosen) {
      // Cancelled: put the piece back and let them try again.
      ground.set({ fen: puzzle.fen, ...playerConfig() });
      return;
    }

    chess.move({ from: chosen.from, to: chosen.to, promotion: chosen.promotion });
    ground.set({
      fen: chess.fen(),
      lastMove: [chosen.from as Key, chosen.to as Key],
      turnColor: chess.turn() === 'w' ? 'white' : 'black',
      check: chess.isCheck(),
      ...lockedConfig(),
    });
    handlers.onAnswer(chosen.lan);
  }

  ground.set({
    movable: {
      events: {
        after: (orig, dest) => {
          void handleMove(orig, dest);
        },
      },
    },
  });

  return {
    present(next: Puzzle) {
      puzzle = next;
      chess = new Chess(next.fen);
      orientation = next.side_to_move;
      ground.set({
        fen: next.fen,
        orientation,
        turnColor: next.side_to_move,
        lastMove: undefined,
        check: chess.isCheck(),
        ...playerConfig(),
      });
    },
    showMove(uci: string) {
      if (!puzzle) return;
      const replay = new Chess(puzzle.fen);
      const from = uci.slice(0, 2);
      const to = uci.slice(2, 4);
      const promotion = uci.length > 4 ? uci.slice(4, 5) : undefined;
      try {
        replay.move({ from, to, promotion });
      } catch {
        return; // a move that no longer fits the position: leave the board alone
      }
      ground.set({ fen: puzzle.fen, lastMove: undefined, ...lockedConfig() });
      ground.set({
        fen: replay.fen(),
        lastMove: [from as Key, to as Key],
        turnColor: replay.turn() === 'w' ? 'white' : 'black',
        check: replay.isCheck(),
      });
    },
    restore() {
      if (!puzzle) return;
      chess = new Chess(puzzle.fen);
      ground.set({
        fen: puzzle.fen,
        lastMove: undefined,
        turnColor: puzzle.side_to_move,
        check: chess.isCheck(),
        ...lockedConfig(),
      });
    },
    flip() {
      orientation = orientation === 'white' ? 'black' : 'white';
      ground.set({ orientation });
    },
    destroy() {
      ground.destroy();
    },
  };
}
