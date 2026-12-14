// Port: what the app needs from a database. Adapters live in src/core; features see only this.
export type SqlValue = string | number | null;
export type Row = Record<string, SqlValue>;

export interface Database {
  /** Run one parameterised statement and return its rows. SQL text comes from assets/sql. */
  query(sql: string, params?: readonly SqlValue[]): Promise<Row[]>;
  close(): Promise<void>;
}
