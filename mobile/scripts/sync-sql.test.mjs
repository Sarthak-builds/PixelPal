import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, unlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { check, sync } from './sync-sql.mjs';

const SOURCE_FILES = {
  'schema/0001_init.sql': 'CREATE TABLE photos (id INTEGER);\n',
  'queries/timeline.sql': 'SELECT id FROM photos;\n',
  'internal/vacuum.sql': 'VACUUM;\n',
};

function tempDir(t, prefix) {
  const dir = mkdtempSync(path.join(tmpdir(), prefix));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  return dir;
}

function makeSource(t) {
  const root = tempDir(t, 'sync-sql-src-');
  for (const [rel, text] of Object.entries(SOURCE_FILES)) {
    mkdirSync(path.dirname(path.join(root, rel)), { recursive: true });
    writeFileSync(path.join(root, rel), text);
  }
  return root;
}

function targetPath(t) {
  return path.join(tempDir(t, 'sync-sql-dst-'), 'assets-sql');
}

test('test_sync_copies_every_sql_file', (t) => {
  const src = makeSource(t);
  const dst = targetPath(t);
  sync(src, dst);
  for (const rel of Object.keys(SOURCE_FILES)) {
    assert.ok(existsSync(path.join(dst, rel)), `missing ${rel}`);
  }
  assert.ok(existsSync(path.join(dst, 'MANIFEST.json')));
});

test('test_sync_removes_a_file_that_was_deleted_in_source', (t) => {
  const src = makeSource(t);
  const dst = targetPath(t);
  sync(src, dst);
  unlinkSync(path.join(src, 'queries/timeline.sql'));
  sync(src, dst);
  assert.equal(existsSync(path.join(dst, 'queries/timeline.sql')), false);
});

test('test_copies_are_byte_identical', (t) => {
  const src = makeSource(t);
  const dst = targetPath(t);
  sync(src, dst);
  for (const rel of Object.keys(SOURCE_FILES)) {
    const a = readFileSync(path.join(src, rel));
    const b = readFileSync(path.join(dst, rel));
    assert.ok(a.equals(b), `${rel} differs from source`);
  }
});

test('test_check_fails_when_a_file_differs', (t) => {
  const src = makeSource(t);
  const dst = targetPath(t);
  sync(src, dst);
  writeFileSync(path.join(dst, 'internal/vacuum.sql'), 'VACUUM; -- edited\n');
  const result = check(src, dst);
  assert.equal(result.ok, false);
  assert.deepEqual(result.differing, ['internal/vacuum.sql']);
});

test('test_check_fails_when_target_is_missing', (t) => {
  const src = makeSource(t);
  const result = check(src, targetPath(t));
  assert.equal(result.ok, false);
  assert.equal(result.missing, true);
});

test('test_check_passes_when_in_sync', (t) => {
  const src = makeSource(t);
  const dst = targetPath(t);
  sync(src, dst);
  assert.equal(check(src, dst).ok, true);
});
