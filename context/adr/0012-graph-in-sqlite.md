---
status: accepted
---
# Memory graph lives in SQLite, with graph search

The memory is already a graph. Nodes: `entities`, `persons`, `places`, `documents`, `episodes`, `photos`. Edges: `episode_people`, `episode_photos`, `facts` (subject, predicate, object, with both timelines), and `lineage`. We add no graph database and no generic `edges` table, which would copy facts that already exist.

Reasons: one encrypted file (goal 2) and one deletion sweep; derived data stays rebuildable in one place (goal 3); no new runtime or dependency on Windows; the graph is small (tens of thousands of nodes) and shallow (1 to 3 hops); and edges come from rules and user corrections, never from an LLM (CLAUDE.md §9).

**Graph search is in scope for phase 07** (query pipeline):
- Neighbourhood expansion: after a hit, add the connected people, places, and episodes (join or recursive CTE, depth ≤ 3).
- Hybrid retrieval: FTS5 and vector search find the entry node; SQL walks the edges; ranked lists merge with RRF.
- Fact search: embed a short text form of each fact (`vec_txt_*`) and search it, then follow the edges.

**Candidate for phase 08:** an explore view that draws people, places, and episodes as a clickable graph. It is a view over the same tables.

A separate graph database is reconsidered only with a measured need (millions of nodes, deep paths, or graph algorithms). The rebuild rule makes a later move cheap.

Not verified: how HydraDB and Mem0 build their graphs. Mem0's graph mode (LLM-extracted entities) was recalled from memory and not checked against its docs.
