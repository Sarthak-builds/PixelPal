import type { Row, SqlValue } from "../../../shared/ports/database.ts";

export interface Mismatch {
  index: number;
  reason: string;
}

export interface Comparison {
  equal: boolean;
  mismatches: Mismatch[];
}

const FLOAT_TOLERANCE = 1e-6; // float columns can differ in the last digits between runtimes

function sameValue(a: SqlValue, b: SqlValue): boolean {
  if (typeof a === "number" && typeof b === "number") {
    return Math.abs(a - b) <= FLOAT_TOLERANCE * Math.max(1, Math.abs(a), Math.abs(b));
  }
  return a === b;
}

/** Compare Python's rows with the phone's rows, in order. Row text is never put in a reason. */
export function compareRows(expected: readonly Row[], actual: readonly Row[]): Comparison {
  const mismatches: Mismatch[] = [];
  if (expected.length !== actual.length) {
    mismatches.push({ index: -1, reason: `row count ${actual.length}, expected ${expected.length}` });
  }
  const shared = Math.min(expected.length, actual.length);
  for (let i = 0; i < shared; i++) {
    const keys = new Set([...Object.keys(expected[i]), ...Object.keys(actual[i])]);
    for (const key of keys) {
      if (!(key in actual[i]) || !(key in expected[i])) {
        mismatches.push({ index: i, reason: `column ${key} is missing on one side` });
      } else if (!sameValue(expected[i][key], actual[i][key])) {
        mismatches.push({ index: i, reason: `column ${key} differs` });
      }
    }
  }
  return { equal: mismatches.length === 0, mismatches };
}
