/**
 * Copy data/puzzles.json into web/public, so Vite serves it in dev and copies it
 * into dist on build. Keeping the real file at the repository root means the
 * analyser and the site share one copy.
 */
import { copyFile, mkdir, writeFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const source = resolve(here, '../../data/puzzles.json');
const target = resolve(here, '../public/data/puzzles.json');

await mkdir(dirname(target), { recursive: true });

if (existsSync(source)) {
  await copyFile(source, target);
  console.log(`sync-data: copied ${source} -> ${target}`);
} else {
  // An empty but valid file keeps the page rendering its "nothing yet" message
  // instead of a load error.
  const empty = { schema_version: 1, generated_at: '', puzzle_count: 0, puzzles: [] };
  await writeFile(target, `${JSON.stringify(empty, null, 2)}\n`);
  console.log(`sync-data: no ${source}; wrote an empty puzzle file instead`);
}
