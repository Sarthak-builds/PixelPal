import test from "node:test";
import assert from "node:assert/strict";
import { compareRows } from "./compareRows.ts";

test("rows are equal when every value matches", () => {
  const r = compareRows([{ id: 1, name: "a" }], [{ id: 1, name: "a" }]);
  assert.equal(r.equal, true);
});

test("floats within tolerance are equal", () => {
  assert.equal(compareRows([{ s: 0.1 + 0.2 }], [{ s: 0.3 }]).equal, true);
});

test("a differing value is reported with its column and no row text", () => {
  const r = compareRows([{ name: "secret-value" }], [{ name: "other-value" }]);
  assert.equal(r.equal, false);
  assert.equal(r.mismatches[0].reason, "column name differs");
  assert.ok(!JSON.stringify(r).includes("secret-value"));
});

test("a different row count is reported", () => {
  const r = compareRows([{ a: 1 }, { a: 2 }], [{ a: 1 }]);
  assert.equal(r.equal, false);
  assert.equal(r.mismatches[0].index, -1);
});

test("a missing column is reported", () => {
  assert.equal(compareRows([{ a: 1, b: 2 }], [{ a: 1 }]).equal, false);
});

test("null equals null but not zero", () => {
  assert.equal(compareRows([{ a: null }], [{ a: null }]).equal, true);
  assert.equal(compareRows([{ a: null }], [{ a: 0 }]).equal, false);
});
