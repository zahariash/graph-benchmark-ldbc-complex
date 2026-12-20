# Relate

This section describes how to run the LDBC SNB Interactive complex queries on [Relate](https://github.com/relatedb/relate), an embedded property-graph engine written in Rust that speaks Cypher 25. Relate keeps the whole graph in memory and persists it as a write-ahead log plus Parquet checkpoints in a store directory. See [results](../README.md#relate) for saved benchmark output.

## Setup

Relate is embedded: it runs inside the Python process, with no server. The [`relate-db`](https://pypi.org/project/relate-db/) Python package is part of the project dependencies; run `uv sync --frozen` from the repository root.

The scripts are configured via environment variables:

- `RELATE_DB_PATH` (optional, defaults to `relate/ldbc_snb_sf1.relate`, a directory)
- `QUERY_TIMEOUT_SECONDS` (optional, defaults to `10`)

## Build graph

`build_graph.py` deletes any existing store at `RELATE_DB_PATH`, creates a range index on `ID` for each node label, then loads the CSV files in `../csv` in `UNWIND` batches like the Neo4j loader, with `CREATE` and `MATCH` instead of `MERGE`. Edges look up both endpoints through the `ID` indexes. Dates stay the CSV's ISO strings, as in Neo4j. After loading it builds range indexes on `Place.name`, `Tag.name`, `Tagclass.name`, `Organisation.name`, `Person.firstName`, `Person.lastName` and `Comment.length` (the set used in graph-benchmark-ldbc; the Neo4j loader here only adds unique constraints on `ID`), prints the node and relationship counts and closes the store, which writes a final checkpoint.

The store is opened with the `snapshot` durability mode (`RELATE_DURABILITY_MODE`), which skips the per-statement WAL barrier: only completed checkpoints are durable, which is enough for a graph that is rebuilt from the CSVs.

```sh
uv run build_graph.py
```

Loading takes about 20 minutes with a peak RSS of about 9.7 GiB, and the store takes 395 MiB on disk. Opening it loads the whole graph into memory in about 27 seconds (about 9.3 GiB RSS); the benchmark opens it once per session, outside the timed rounds.

## Execute queries

`query.py` runs Neo4j's IC1–IC14 Cypher text and parameters from [`../neo4j/query.py`](../neo4j/query.py) unchanged, on a read-only connection (`relate.connect(path, read_only=True)`). Run them all once and print the results:

```sh
uv run query.py
```

`QUERY_TIMEOUT_SECONDS` is applied with `Connection.statement_timeout`; a statement that runs longer fails with `TimeoutError`.

Two queries fail on Relate 1.7.0:

- **IC13** fails with `ShortestPathCommonEndNodes: The shortest path algorithm does not work when the start and end nodes are the same.`, although the two people differ. Testing the `shortestPath` variable with `IS NULL`, as IC13's `CASE path IS NULL WHEN true THEN -1 ELSE length(path) END` does, raises it, also on a five-node chain. Returning `coalesce(length(path), -1) AS shortestPathLength` instead passes the golden-answer check in 1–3 ms.
- **IC14** exceeds the 10-second limit, and also a 180-second one. The `allShortestPaths` search takes about 10 ms (58 paths of length 4); the time goes into the path weights, where each per-step pattern comprehension that filters on `startNode(r).ID` and `endNode(r).ID` takes about 5 seconds. With 58 paths, 4 steps and 2 comprehensions per step, that is about 460 evaluations, or roughly 40 minutes.

### Alternative IC14 syntax

For two distinct people, the query below returns the same rows (it passes the same golden-answer check) in about 1.1 s on Relate; for one person both times, `range(0, length(path) - 1)` is empty and it returns no rows. It binds each pair of adjacent people on the path directly and counts replies in each direction with `size()` of a pattern comprehension. It isn't used in the saved results, which keep every engine on the official text where it can run. lance-csr's [alternative IC14](../lance_csr/README.md#alternative-ic14-syntax) looks up each step with `{ID: nodes(path)[i]}`, which relies on `nodes()` yielding IDs; on Relate it yields nodes (`InvalidPropertyType`), so this version binds them directly.

```cypher
MATCH path = allShortestPaths((person1:Person {ID: $person1Id})-[:knows*0..]-(person2:Person {ID: $person2Id}))
UNWIND range(0, length(path) - 1) AS i
WITH path, nodes(path)[i] AS a, nodes(path)[i + 1] AS b
WITH path,
     size([(a)<-[:commentHasCreator]-(:Comment)-[:replyOfPost]->(:Post)-[:postHasCreator]->(b) | 1])
   + size([(b)<-[:commentHasCreator]-(:Comment)-[:replyOfPost]->(:Post)-[:postHasCreator]->(a) | 1]) AS postReplies,
     size([(a)<-[:commentHasCreator]-(:Comment)-[:replyOfComment]->(:Comment)-[:commentHasCreator]->(b) | 1])
   + size([(b)<-[:commentHasCreator]-(:Comment)-[:replyOfComment]->(:Comment)-[:commentHasCreator]->(a) | 1]) AS commentReplies
RETURN [n IN nodes(path) | n.ID] AS personIdsInPath,
       sum(postReplies * 1.0 + commentReplies * 0.5) AS pathWeight
ORDER BY pathWeight DESC
```

### Run benchmark

From the repository root, `./run_benchmarks.sh` runs every engine with the settings in the [root README](../README.md#benchmark-settings) and writes the output to `results/`. To run just this engine:

```sh
uv run --frozen pytest benchmark_query.py --benchmark-min-rounds=5 --benchmark-disable-gc
```

Each test checks its result against the golden answer in `../expected/`.
