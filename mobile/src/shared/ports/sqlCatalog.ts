// Port: finds SQL text by name. The text comes from the repo `sql/` folder (single source of
// truth) through assets/sql, so no SQL lives in TypeScript.
export interface SqlCatalog {
  get(name: string): string;
}
