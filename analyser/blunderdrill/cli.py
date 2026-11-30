"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Sequence
from datetime import date as date_cls
from pathlib import Path

from blunderdrill import __version__
from blunderdrill.analysis import GameInfo, find_blunders, parse_game
from blunderdrill.cache import DEFAULT_CACHE_DIR, GameCache
from blunderdrill.config import (
    DEFAULT_ACCEPT_WITHIN_CP,
    DEFAULT_CLEAR_BEST_CP,
    DEFAULT_DECIDED_CP,
    DEFAULT_DEPTH,
    DEFAULT_MAX_PER_GAME,
    DEFAULT_THRESHOLD_CP,
    AnalyseConfig,
)
from blunderdrill.engine import EngineNotFoundError, StockfishEngine, find_engine
from blunderdrill.exporters.pgn import puzzles_to_pgn
from blunderdrill.models import Puzzle
from blunderdrill.sources.base import SourceError, parse_since
from blunderdrill.sources.chesscom import fetch_chesscom
from blunderdrill.sources.lichess import fetch_lichess
from blunderdrill.sources.pgnfile import fetch_pgn_file
from blunderdrill.store import PuzzleFileError, load, merge, write
from blunderdrill.summary import RunStats, format_summary

DEFAULT_OUT = Path("data/puzzles.json")


def repo_root(start: Path | None = None) -> Path:
    """Walk up looking for the repository root, so default paths work anywhere."""
    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists() or (candidate / "data").is_dir():
            return candidate
    return current


def _default_out() -> Path:
    return repo_root() / DEFAULT_OUT


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="blunderdrill",
        description=(
            "Find the big mistakes in games you lost and turn them into drillable puzzles."
        ),
    )
    parser.add_argument("--version", action="version", version=f"blunderdrill {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    analyse = sub.add_parser("analyse", help="analyse games and update puzzles.json")
    source = analyse.add_argument_group("where the games come from")
    source.add_argument(
        "--source",
        choices=("chesscom", "lichess"),
        default=os.environ.get("CHESS_SOURCE", "chesscom"),
        help="online source to fetch from (default: %(default)s)",
    )
    source.add_argument(
        "--user",
        default=os.environ.get("CHESS_USER", ""),
        help="your username on that site; also read from $CHESS_USER",
    )
    source.add_argument(
        "--since", default="7d", help="how far back to look: 7d, 12h, 2w, all, or a date"
    )
    source.add_argument("--pgn", type=Path, help="read games from a local PGN file instead")
    source.add_argument("--limit-games", type=int, help="only look at this many games")

    picking = analyse.add_argument_group("what counts as a mistake")
    picking.add_argument("--depth", type=int, default=DEFAULT_DEPTH, help="engine depth")
    picking.add_argument(
        "--threshold",
        type=int,
        default=DEFAULT_THRESHOLD_CP,
        help="centipawns the move must give away (default: %(default)s)",
    )
    picking.add_argument(
        "--clear-best",
        type=int,
        default=DEFAULT_CLEAR_BEST_CP,
        help=(
            "require the best move to beat the second best by this much; 0 means "
            "do not require it (default: %(default)s). Set 100 to keep only "
            "positions with a single forcing resource."
        ),
    )
    picking.add_argument(
        "--accept-within",
        type=int,
        default=DEFAULT_ACCEPT_WITHIN_CP,
        help=(
            "moves within this many centipawns of the best also count as correct "
            "answers in the drill (default: %(default)s)"
        ),
    )
    picking.add_argument(
        "--decided",
        type=int,
        default=DEFAULT_DECIDED_CP,
        help="skip positions already won or lost by this much (default: %(default)s)",
    )
    picking.add_argument(
        "--max-per-game",
        type=int,
        default=DEFAULT_MAX_PER_GAME,
        help="cap puzzles kept per game (default: %(default)s)",
    )

    engine_group = analyse.add_argument_group("engine and caching")
    engine_group.add_argument("--engine", help="path to the Stockfish binary")
    engine_group.add_argument("--threads", type=int, default=1, help="engine threads")
    engine_group.add_argument(
        "--hash", type=int, default=128, dest="hash_mb", help="engine hash MB"
    )
    engine_group.add_argument(
        "--cache", type=Path, default=DEFAULT_CACHE_DIR, help="cache directory"
    )
    engine_group.add_argument("--no-cache", action="store_true", help="ignore the cache entirely")
    engine_group.add_argument(
        "--reanalyse", action="store_true", help="re-analyse games already looked at"
    )

    output = analyse.add_argument_group("output")
    output.add_argument(
        "--out", type=Path, help="puzzles.json to update (default: data/puzzles.json)"
    )
    output.add_argument("--dry-run", action="store_true", help="analyse but write nothing")
    output.add_argument("--quiet", action="store_true", help="only print the summary")

    export = sub.add_parser("export", help="export existing puzzles in another format")
    export.add_argument(
        "--format", choices=("json", "pgn", "apkg"), default="pgn", help="output format"
    )
    export.add_argument("--in", dest="in_path", type=Path, help="puzzles.json to read")
    export.add_argument("--out", type=Path, required=True, help="file to write")
    export.add_argument("--theme", action="append", help="only this theme (repeatable)")
    export.add_argument("--phase", action="append", help="only this phase (repeatable)")
    export.add_argument("--limit", type=int, help="at most this many puzzles, newest first")
    return parser


def _fetch(args: argparse.Namespace, stats: RunStats) -> list:
    if args.pgn:
        stats.source = f"PGN file {args.pgn}"
        result = fetch_pgn_file(args.pgn)
    else:
        since = parse_since(args.since)
        cache = GameCache(args.cache, args.source, args.user, enabled=not args.no_cache)
        stats.source = args.source
        stats.user = args.user
        fetcher = fetch_chesscom if args.source == "chesscom" else fetch_lichess
        result = fetcher(args.user, since, cache)
    stats.games_seen = len(result.games)
    stats.games_downloaded = result.downloaded
    stats.games_from_cache = result.from_cache
    games = result.games
    games.reverse()  # newest first, so --limit-games keeps the most recent
    if args.limit_games:
        games = games[: args.limit_games]
        stats.games_seen = len(games)
        # The fetch counted every game in the window; report only what is kept.
        stats.games_from_cache = min(stats.games_from_cache, stats.games_seen)
        stats.games_downloaded = min(stats.games_downloaded, stats.games_seen)
    return games


def cmd_analyse(args: argparse.Namespace) -> int:
    started = time.monotonic()
    stats = RunStats()
    out_path = args.out or _default_out()

    try:
        puzzle_file = load(out_path)
    except PuzzleFileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if not args.user:
        print(
            "error: --user is required so the analyser knows which side is you "
            "(or set $CHESS_USER)",
            file=sys.stderr,
        )
        return 2

    try:
        games = _fetch(args, stats)
    except (SourceError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    config = AnalyseConfig(
        depth=args.depth,
        threshold_cp=args.threshold,
        clear_best_cp=args.clear_best,
        accept_within_cp=args.accept_within,
        decided_cp=args.decided,
        max_per_game=args.max_per_game,
        threads=args.threads,
        hash_mb=args.hash_mb,
    )

    try:
        engine_path = find_engine(args.engine)
    except EngineNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    analysis_cache = GameCache(
        args.cache,
        "analysis" if args.pgn else args.source,
        args.user or "local",
        enabled=not args.no_cache,
    )

    found: list[Puzzle] = []
    today = date_cls.today()
    try:
        with StockfishEngine(engine_path, config) as engine:
            if not args.quiet:
                print(f"engine: {engine.name} at depth {config.depth}", file=sys.stderr)
            for index, fetched in enumerate(games, start=1):
                parsed = parse_game(fetched, args.user)
                if isinstance(parsed, str):
                    stats.games_skipped[parsed] += 1
                    continue
                if not parsed.user_lost:
                    stats.games_skipped["not a loss"] += 1
                    continue
                stats.losses += 1
                if not args.reanalyse and analysis_cache.is_analysed(fetched.game_id):
                    stats.games_skipped["already analysed"] += 1
                    continue
                result = find_blunders(engine, parsed, config, today=today)
                stats.games_analysed += 1
                stats.positions_evaluated += result.positions_evaluated
                stats.engine_calls += result.engine_calls
                found.extend(result.puzzles)
                analysis_cache.mark_analysed(fetched.game_id)
                if not args.quiet:
                    _print_progress(index, len(games), parsed, result.puzzles)
    except KeyboardInterrupt:
        print("\ninterrupted; writing what was found so far", file=sys.stderr)

    analysis_cache.save()
    merged = merge(puzzle_file, found)
    stats.puzzles_added = len(merged.added)
    stats.puzzles_repeated = len(merged.repeated)
    stats.puzzles_refreshed = len(merged.refreshed)
    stats.total_puzzles = len(puzzle_file.puzzles)
    stats.record_themes(merged.added)
    stats.elapsed_seconds = time.monotonic() - started

    if args.dry_run:
        print("dry run: puzzles.json not written", file=sys.stderr)
    else:
        write(out_path, puzzle_file, touch_timestamp=merged.changed)
        if not args.quiet:
            print(f"wrote {out_path}", file=sys.stderr)

    print(format_summary(stats))
    return 0


def _print_progress(index: int, total: int, info: GameInfo, puzzles: list[Puzzle]) -> None:
    where = info.game_url or info.game_id
    note = f"{len(puzzles)} puzzle(s)" if puzzles else "nothing worth drilling"
    print(f"  [{index}/{total}] {info.date} {info.time_control}: {note}  {where}", file=sys.stderr)


def cmd_export(args: argparse.Namespace) -> int:
    in_path = args.in_path or _default_out()
    try:
        puzzle_file = load(in_path)
    except PuzzleFileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    puzzles = puzzle_file.sorted_puzzles()
    if args.theme:
        wanted = {theme.lower() for theme in args.theme}
        puzzles = [p for p in puzzles if wanted & {t.lower() for t in p.themes}]
    if args.phase:
        phases = {phase.lower() for phase in args.phase}
        puzzles = [p for p in puzzles if p.phase.lower() in phases]
    if args.limit:
        puzzles = puzzles[: args.limit]
    if not puzzles:
        print("error: no puzzles matched", file=sys.stderr)
        return 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.format == "pgn":
        args.out.write_text(puzzles_to_pgn(puzzles), encoding="utf-8")
    elif args.format == "json":
        args.out.write_text(
            json.dumps([p.to_dict() for p in puzzles], indent=2) + "\n", encoding="utf-8"
        )
    else:
        from blunderdrill.exporters.apkg import ApkgExportError, write_apkg

        try:
            write_apkg(puzzles, args.out)
        except ApkgExportError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    print(f"wrote {len(puzzles)} puzzle(s) to {args.out}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "analyse":
        return cmd_analyse(args)
    return cmd_export(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
