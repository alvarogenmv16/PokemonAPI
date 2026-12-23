# Architecture Decision Records

Each significant architecture decision is recorded here, one file per decision, using [template.md](template.md).

- **File name:** `NNNN-short-title.md`. Numbers are assigned in the order decisions are written, never reused.
- **Decisions are not edited after they are accepted.** If one changes, write a new ADR and mark the old one as *Superseded*.

## Index

| # | Decision | Status |
|---|---|---|
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](0002-development-workflow-and-code-layout.md) | Development workflow and code layout | Accepted |
| [0003](0003-unity-catalog-namespace-layout.md) | Unity Catalog namespace layout | Accepted |
| [0004](0004-landing-zone-and-bronze-format.md) | Landing zone and bronze format | Accepted |
| [0005](0005-request-policy.md) | Request policy | Accepted |
| [0006](0006-ingestion-modules-landing-envelope-and-run-log.md) | Ingestion modules, landing file envelope and run log | Accepted |

## Backlog: decisions to take

Decisions the project will face, grouped by the stage where they must be taken. The options listed are starting points, not a complete list. Model-level questions (grain, forms, learnsets, coverage rules, similarity) live in the open design decisions of `docs/project-checklist.md` and in the phase 0 design document; they get an ADR only if they shape the architecture.

### Stage 0: design

**Record architecture decisions.** ✅ Decided in [0001](0001-record-architecture-decisions.md). How decisions are documented.
- Options: no formal record · Nygard format · MADR format · Y-statements.
- Chapter: 3 (reversible decisions, documenting trade-offs).

**Development workflow and code layout.** ✅ Decided in [0002](0002-development-workflow-and-code-layout.md). Where code is written and run, and how it is organised.
- Options: notebooks only in Databricks · Python package (`src/`) in the repo, imported by thin notebooks · local IDE with Databricks Connect · local Spark for development, Databricks for real runs.
- Key question: how do I run tests on transformation logic without Databricks?
- Chapter: 4 (choosing technologies), software engineering undercurrent.

**Namespace layout in Unity Catalog.** ✅ Decided in [0003](0003-unity-catalog-namespace-layout.md). How bronze, silver and gold are organised.
- Options: one schema per layer (`pokedex.bronze`, `pokedex.silver`, `pokedex.gold`) · one schema with table prefixes · one catalog per layer.
- Chapter: 3, data management undercurrent.

### Stage 1: ingestion

**Cache storage.** ✅ Decided in [0004](0004-landing-zone-and-bronze-format.md). Where cached responses live.
- Options: Unity Catalog Volume (files) · Delta table keyed by URL · the compute's local disk.
- Key question: serverless compute is ephemeral. What survives between runs?
- Chapter: 7.

**Bronze format.** ✅ Decided in [0004](0004-landing-zone-and-bronze-format.md). What exactly is stored in bronze.
- Options: raw JSON as a string column in Delta, plus metadata (URL, fetch time, data version) · JSON files in a Volume read with Auto Loader · JSON parsed into a Spark struct at ingestion.
- Key question: if silver logic has a bug, can I rebuild from bronze without calling PokeAPI again?
- Chapter: 6 and 7.

**Incremental load and idempotency.** How a second run avoids repeating work and duplicating data.
- Options for detecting what to fetch: skip IDs already in bronze · compare `x-pokeapi-hash` and only reload when the data version changes · conditional requests with `etag` · always full refresh.
- Options for writing: append · overwrite · `MERGE` (upsert by key).
- Key question: what is my delivery guarantee (at-most-once, at-least-once, effectively-once) and why?
- Chapter: 7.

**Request pacing.** ✅ Decided in [0005](0005-request-policy.md). How fast PokeAPI is called, and how errors are retried.
- Options: sequential · sequential with a fixed delay · bounded concurrency (a few parallel requests).
- Chapter: 5 and 7.

**Testing strategy.** ⚠️ Partly decided in [0002](0002-development-workflow-and-code-layout.md): data tests run in Databricks with pytest against fixtures; API tests run locally with sample gold data. Still open: what is tested at each layer and how fixtures are recorded.
- Chapter: DataOps undercurrent.

**Orchestration.** How the pipeline runs end to end.
- Options: run notebooks manually · Databricks Jobs with tasks per layer · Lakeflow Declarative Pipelines.
- Chapter: orchestration undercurrent (chapter 2).

### Stage 2: silver

**Storage layout.** Partitioning and clustering of silver tables.
- Options: no partitioning · partition by a column (e.g. generation, version group) · liquid clustering.
- Key question: with this data volume, does partitioning help or hurt (many small files)?
- Chapter: 6.

### Stage 3: gold

**Gold modelling approach.** The shape of the analytical layer.
- Options: star schema only · wide denormalised tables built for serving · star schema plus serving tables derived from it.
- Chapter: 8 and 9.

**History in dimensions.** Whether any dimension keeps history.
- Options: no history (current state only) · SCD type 2 for types and stats (`past_types`, `past_stats`).
- Chapter: 8.

### Stage 4: API core

**How the API reads gold.** The serving path.
- Options: query a Databricks SQL warehouse at request time · export gold to a local file the API reads (DuckDB, SQLite, Parquet) · load gold into memory when the API starts.
- Key questions: latency, cost, freshness, and whether the API can run without Databricks being up.
- Chapter: 9.

**URL design.** How endpoints are shaped.
- Options: query parameters (`/pokemon?type=fire`) · nested resources (`/types/fire/pokemon`) · both.
- Chapter: 9.

### Stage 5: API analytics

**Where analytic logic lives.** For team analysis and similarity.
- Options: precomputed in gold · computed in the API at request time · split (data in gold, combination in the API).
- Key question: what can be precomputed when a team has thousands of possible combinations?
- Chapter: 8 and 9.

### Stage 6: security

**Secrets and configuration.** Where credentials and settings live.
- Options: environment variables and `.env` (ignored by git) · Databricks secrets · both, depending on where the code runs.
- Chapter: 10.
