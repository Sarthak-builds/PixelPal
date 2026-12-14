import type { Database, Row, SqlValue } from "../../../shared/ports/database.ts";
import type { SqlCatalog } from "../../../shared/ports/sqlCatalog.ts";
import { compareRows, type Mismatch } from "./compareRows.ts";

/** One case exported from Python: which SQL file, its named parameters, and Python's rows. */
export interface ParityCase {
  sql: string;
  params: readonly SqlValue[];
  rows: Row[];
}

export interface ParityReport {
  cases: number;
  matching: number;
  mismatches: { caseIndex: number; problems: Mismatch[] }[];
}

/** Run each case through the database port and compare with the rows Python returned. */
export async function runParity(
  db: Database,
  catalog: SqlCatalog,
  cases: readonly ParityCase[],
): Promise<ParityReport> {
  const report: ParityReport = { cases: cases.length, matching: 0, mismatches: [] };
  for (const [caseIndex, item] of cases.entries()) {
    const actual = await db.query(catalog.get(item.sql), item.params);
    const result = compareRows(item.rows, actual);
    if (result.equal) report.matching += 1;
    else report.mismatches.push({ caseIndex, problems: result.mismatches });
  }
  return report;
}
