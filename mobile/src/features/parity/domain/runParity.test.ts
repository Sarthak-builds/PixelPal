import test from "node:test";
import assert from "node:assert/strict";
import { runParity } from "./runParity.ts";
import type { Database, Row } from "../../../shared/ports/database.ts";

class FakeDatabase implements Database {
  private readonly answers: Record<string, Row[]>;
  constructor(answers: Record<string, Row[]>) {
    this.answers = answers;
  }
  async query(sql: string): Promise<Row[]> {
    return this.answers[sql] ?? [];
  }
  async close(): Promise<void> {}
}
const catalog = { get: (name: string) => `sql:${name}` };

test("report counts matching cases when the phone returns the same rows", async () => {
  const db = new FakeDatabase({ "sql:who_with": [{ id: 1 }] });
  const r = await runParity(db, catalog, [{ sql: "who_with", params: [], rows: [{ id: 1 }] }]);
  assert.equal(r.cases, 1);
  assert.equal(r.matching, 1);
  assert.deepEqual(r.mismatches, []);
});

test("report lists a mismatching case with its index", async () => {
  const db = new FakeDatabase({ "sql:a": [{ id: 1 }], "sql:b": [{ id: 9 }] });
  const r = await runParity(db, catalog, [
    { sql: "a", params: [], rows: [{ id: 1 }] },
    { sql: "b", params: [], rows: [{ id: 2 }] },
  ]);
  assert.equal(r.matching, 1);
  assert.equal(r.mismatches[0].caseIndex, 1);
});
