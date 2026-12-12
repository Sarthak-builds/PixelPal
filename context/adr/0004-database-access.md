---
status: accepted
---
# Database access: plain SQL, one writer, forward-only migrations

We use no ORM. SQL lives in `sql/`, is parameterised, and is called through a thin Python wrapper. Pydantic models sit at the boundaries. Reason: the core tables are `vec0` and FTS5 virtual tables, which an ORM cannot model. The SQL must stay visible for the deletion sweep and for learning.

Considered and rejected: Drizzle and Prisma (TypeScript/Node, we have one Python runtime); SQLAlchemy Core, ORM and SQLModel (extra dependency, no SQLCipher support by default, raw SQL needed anyway for vec0 and FTS5).

Writes: one writer thread takes writes from a queue. WAL mode. Each reader opens its own connection.

Migrations: numbered forward-only files `sql/schema/NNNN_*.sql`. `schema_migrations` stores version, time, and checksum. Applied files are never edited and have no down-migration. A migration of a derived table means drop, rebuild, and replay corrections.
