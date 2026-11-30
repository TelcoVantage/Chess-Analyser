# blunderdrill

Finds the moments in games you lost where you actually threw something away, and
turns them into a drill you can do on your phone: real board, drag a piece, find
the move you missed.

<p align="center">
  <img src="docs/screenshot.png" alt="The drill page: a position from a lost game, with feedback after answering" width="380">
</p>

Nothing runs on a server. A scheduled job analyses your games with Stockfish and
commits a JSON file; the site is static and reads that file.

## What it does

- Pulls your recent games from **Chess.com** or **Lichess**, or reads a local PGN.
- Looks only at games you **lost**, and only at **your** moves.
- Evaluates each one with Stockfish and keeps the moves that gave something away.
- Tags each position: hung piece, missed fork, missed mate, allowed mate, missed
  capture, plus the game phase and time control.
- Serves them as a drill with **Leitner spaced repetition** — get one wrong and it
  comes back the same day, get it right and it goes further out.
- Tracks accuracy per theme, your current run of correct answers, and which
  mistakes you keep making.

## How the pipeline works

```mermaid
flowchart LR
    A[Chess.com / Lichess / local PGN] --> B[cache]
    B --> C[analyser<br/>python-chess + Stockfish]
    C --> D[data/puzzles.json]
    D --> E[web app<br/>chessground + chess.js]
    E --> F[GitHub Pages]
    G([weekly cron]) --> C
    C -. commits .-> D
```

Once a week, Actions installs Stockfish, runs the analyser, commits
`data/puzzles.json` if anything changed, and redeploys the site. Downloaded games
and the list of games already analysed are cached between runs, so a run only
pays for what is new.

## How it picks a mistake

For every move **you** played in a game you **lost**, the analyser asks Stockfish
for the position's best lines, then compares them with what you actually played.
A position is kept when all of these hold:

| Rule | Default | Flag |
|---|---|---|
| Your move dropped the evaluation by at least this much | 150 cp | `--threshold` |
| You were not already lost before the move | within 600 cp | `--decided` |
| You are not still winning easily after it | within 600 cp | `--decided` |
| The best move must beat the second best by | *not required* | `--clear-best` |

At most three positions per game are kept, the biggest drops first
(`--max-per-game`).

**Every move within 50 cp of the best is recorded as an accepted answer**
(`--accept-within`), and the drill marks any of them correct. This matters more
than it sounds: in a position where six moves are fine and you played a seventh
that hangs a knight, there is no single "best" move to find, but the lesson is
still real.

> **A deliberate change from the original design.** The first version required the
> best move to beat the second best by 100 cp, so that each puzzle had one
> unambiguous answer. Measured on the sample games, that rule threw away almost
> everything worth drilling — walking into mate scored a 10029 cp swing but only a
> 10 cp gap between the top two moves, and hanging a knight scored 442 cp with an
> 11 cp gap. It kept 2 positions out of 5 games, both from the same game. The
> accepted-move list solves the ambiguity problem without discarding the lesson,
> so `--clear-best` now defaults to `0`. Set `--clear-best 100` if you want only
> positions with a single forcing resource.

## Setting it up

1. Push this repository to GitHub (it must be **public** for Pages on a free plan).
2. **Settings → Pages → Source: GitHub Actions.**
3. **Settings → Secrets and variables → Actions → Variables**, add:

   | Variable | Required | Default | Meaning |
   |---|---|---|---|
   | `CHESS_USER` | yes | — | your username on the site below |
   | `CHESS_SOURCE` | no | `chesscom` | `chesscom` or `lichess` |
   | `ANALYSE_SINCE` | no | `7d` | how far back each run looks |
   | `ANALYSE_DEPTH` | no | `14` | Stockfish depth |
   | `ANALYSE_THRESHOLD` | no | `150` | centipawns that count as a mistake |
   | `ANALYSE_MAX_PER_GAME` | no | `3` | cap on puzzles per game |
   | `ANALYSE_THREADS` | no | `1` | engine threads |

4. **Clear out the sample data first.** `data/puzzles.json` ships with five
   positions from the sample games so the site has something to show. Merging
   never removes anything, so unless you delete it those five stay mixed in with
   yours for good:

   ```bash
   git rm data/puzzles.json && git commit -m "Clear the sample puzzles" && git push
   ```

   The analyser writes the file again on its next run.

5. **Actions → Analyse games → Run workflow** to do the first run now rather than
   waiting for Monday.

There are no secrets. Both APIs are public and read-only, and nothing but your
chess username leaves the runner.

## Running it locally

You need Python 3.11+, Node 22+, and Stockfish on your `PATH` (or point
`--engine` / `$BLUNDERDRILL_ENGINE` at the binary).

```bash
# analyser
python -m venv .venv && source .venv/bin/activate
pip install -e './analyser[dev,apkg]'

# prove it works on the sample games, which contain deliberate blunders
blunderdrill analyse --pgn analyser/tests/data/sample.pgn --user drillme

# your own games
blunderdrill analyse --source chesscom --user <your-username> --since 30d

# the site, at http://localhost:5173
cd web && npm install && npm run dev
```

Tests and lint:

```bash
ruff check analyser && ruff format --check analyser
pytest analyser/tests -q          # engine-marked tests skip without Stockfish
cd web && npm test && npx tsc --noEmit
```

## The analyser

```
blunderdrill analyse [--source chesscom|lichess --user NAME --since 7d | --pgn FILE]
                     [--depth 14] [--threshold 150] [--clear-best 0]
                     [--accept-within 50] [--decided 600] [--max-per-game 3]
                     [--engine PATH] [--threads 1] [--cache DIR] [--no-cache]
                     [--reanalyse] [--limit-games N] [--out data/puzzles.json]
                     [--dry-run] [--quiet]

blunderdrill export --format pgn|apkg|json --out FILE
                    [--theme T] [--phase P] [--limit N] [--in data/puzzles.json]
```

`--since` takes `7d`, `12h`, `2w`, `all`, or a date like `2026-11-01`.

Every run prints a summary:

```
blunderdrill run summary
------------------------
  source               chesscom (user: ...)
  games seen           4 (4 from cache)
  losses found         3
  games analysed       3  [skipped: 1 not a loss]
  positions looked at  89
  engine searches      126
  puzzles added        7
  puzzles on file      7
  time taken           13.0s

  top mistake themes
    middlegame       5
    allowed mate     1
    hung piece       1
```

## Exports

- **PGN** — `blunderdrill export --format pgn --out puzzles.pgn`, or the
  *Export this set to PGN* button on the drill page, which exports whatever your
  filters currently show. Each puzzle becomes a game with the position set up, the
  move to find as the mainline and the move you played as a variation. Imports
  straight into a Lichess Study.
- **Anki** — `blunderdrill export --format apkg --out blunderdrill.apkg`. Needs
  `pip install 'blunderdrill[apkg]'`. Cards show the position as an SVG board;
  the back gives the move, what you played and why it mattered. Note ids are
  stable, so re-importing updates cards instead of duplicating them.

## Merging

Puzzle ids are a hash of the position and the move you played, with the move
clocks stripped. So:

- Re-running over the same games changes nothing — the file stays byte-identical,
  timestamp included.
- Making **the same mistake again in a later game** lands on the same id and bumps
  `seen_count`, which is what feeds *Mistakes you repeat most*.
- Old puzzles are never dropped. A deeper re-analysis refreshes the evaluation but
  keeps the original sighting.

<p align="center">
  <img src="docs/screenshot-progress.png" alt="The progress page: accuracy by theme, repeated mistakes and Leitner boxes" width="380">
</p>

## Layout

```
analyser/   Python: sources, cache, engine, blunder detection, tagging, exports
web/        TypeScript: chessground board, Leitner scheduling, filters, stats
data/       puzzles.json, the one piece of state the site reads
docs/       screenshots
.github/    weekly analysis, Pages deploy, CI
```

## Worth knowing

- **Your progress lives in `localStorage`**, per browser. It is not synced, and
  clearing site data clears it. Nothing is uploaded anywhere.
- **Engine threads are set to 1 on purpose.** A multi-threaded search is not
  reproducible — the same games gave 5, 7, 5, 5 puzzles across identical runs at
  two threads. Since merging only ever adds, that wobble would slowly fill the
  file with borderline positions.
- **The engine version is recorded per puzzle.** The workflow installs Stockfish
  from apt where available (Ubuntu 24.04 runners carry 17.1) and falls back to the
  official release build otherwise, so evaluations can differ slightly between
  machines running different versions.
- **`chessground` is marked deprecated on npm** — it moved into the Lichess
  monorepo. Version 9.2.1 works fine and is pinned; it is worth revisiting if it
  ever stops building.
- **The analyser sends a plain `blunderdrill/0.1.0` User-Agent.** Chess.com asks
  clients to identify themselves; set `$BLUNDERDRILL_USER_AGENT` if you want to
  add contact details.
- **Variants are skipped** (Chess960, bughouse and the rest) — standard chess only.
- **There is no in-browser engine, on purpose.** Analysing a pasted game on the
  page needs Stockfish compiled to WASM, and every current build wants
  `SharedArrayBuffer`, which needs `Cross-Origin-Opener-Policy` and
  `Cross-Origin-Embedder-Policy` response headers. GitHub Pages cannot set
  response headers. The ways round it are a service worker that forges those
  headers and reloads the page on first visit, or an old single-threaded build —
  either way several megabytes over mobile data for a page whose whole point is
  to open fast on a phone. The analyser already does this work properly on a real
  CPU, so the position stays: analysis happens in CI, the page stays small.

## Licence

MIT. See [LICENSE](LICENSE).
