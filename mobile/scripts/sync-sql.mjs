// Copies the repo sql/ folder (single source of truth) into mobile/assets/sql
// so the app ships the same SQL as the Python side. Copies stay byte-identical
// so the drift check can compare hashes without any header edits.
import { createHash } from 'node:crypto';
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  readFileSync,
  readdirSync,
  rmSync,
  writeFileSync,
} from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const SUB_DIRS = ['schema', 'queries', 'internal'];

function walk(root, dir) {
  const abs = path.join(root, dir);
  if (!existsSync(abs)) return [];
  return readdirSync(abs, { withFileTypes: true }).flatMap((entry) => {
    const rel = `${dir}/${entry.name}`;
    if (entry.isDirectory()) return walk(root, rel);
    return entry.name.endsWith('.sql') ? [rel] : [];
  });
}

// Relative POSIX paths, so keys match on Windows and in MANIFEST.json.
export function listSql(root) {
  return SUB_DIRS.flatMap((dir) => walk(root, dir));
}

function sha256(buffer) {
  return createHash('sha256').update(buffer).digest('hex');
}

export function hashFiles(root, rels) {
  return Object.fromEntries(
    rels.map((rel) => [rel, sha256(readFileSync(path.join(root, rel)))]),
  );
}

// Paths whose hash is missing on one side or differs between the two maps.
export function diff(a, b) {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  return [...keys].filter((key) => a[key] !== b[key]).sort();
}

function writeManifest(dst, rels, hashes) {
  const files = rels.map((rel) => ({ path: rel, sha256: hashes[rel] }));
  writeFileSync(path.join(dst, 'MANIFEST.json'), `${JSON.stringify({ files }, null, 2)}\n`);
}

// Returns the number of files copied. Cleans the target first so deleted files go away.
export function sync(src, dst) {
  rmSync(dst, { recursive: true, force: true });
  const rels = listSql(src).sort();
  for (const rel of rels) {
    const target = path.join(dst, rel);
    mkdirSync(path.dirname(target), { recursive: true });
    copyFileSync(path.join(src, rel), target);
  }
  writeManifest(dst, rels, hashFiles(dst, rels));
  return rels.length;
}

export function check(src, dst) {
  if (!existsSync(dst)) return { ok: false, missing: true, differing: [] };
  const differing = diff(
    hashFiles(src, listSql(src)),
    hashFiles(dst, listSql(dst)),
  );
  return { ok: differing.length === 0, missing: false, differing };
}

const here = path.dirname(fileURLToPath(import.meta.url));
const SRC = path.resolve(here, '../../sql');
const DST = path.resolve(here, '../assets/sql');

function runCheck() {
  const result = check(SRC, DST);
  if (result.ok) return 0;
  const reason = result.missing
    ? `target missing: ${DST}`
    : `differs: ${result.differing.join(', ')}`;
  process.stderr.write(`sql drift, ${reason}. Run npm run sync:sql\n`);
  return 1;
}

function runSync() {
  const count = sync(SRC, DST);
  process.stdout.write(`copied ${count} sql files to ${DST}\n`);
  return 0;
}

export function main(argv) {
  return argv.includes('--check') ? runCheck() : runSync();
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = main(process.argv.slice(2));
}
