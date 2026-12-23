# 0004. Landing zone and bronze format

- **Status:** Accepted
- **Date:** 2026-12-23
- **Stage:** 1
- **Book chapter:** 7 (Ingestion), 6 (Storage)

## Context

Ingestion needs two things:

- A **cache**, so a second run makes no repeated requests (stage 1 exit criterion).
- A **bronze layer** in Delta, inside the `pokedex.bronze` schema (ADR 0003).

Facts:

- Serverless compute is ephemeral (ADR 0002 spike): anything on the compute's local disk disappears between runs. The cache must live in persistent storage.
- A full load is ~3,350 requests, ~30 minutes if sequential, and responses are up to ~350 KB of deeply nested JSON (`moves` → `version_group_details`).
- Every write to a Delta table is a transaction and takes seconds, so writing response by response is slow. Writing in batches means a crash loses the batch not yet written.
- `design.md` decided that bronze is a copy of the source, so filters can change without new requests to PokeAPI (2.1, 2.4), and that idempotency is guaranteed in ingestion (section 5).

## Decision drivers

1. **Survive interruptions:** a crash must not lose responses already received.
2. **No repeated requests** on a second run.
3. **A faithful copy of the source** exists somewhere, so later layers can be rebuilt without PokeAPI.
4. **Simplicity** for a single-person project.

## Considered options

### Cache

| Option | Pros | Cons |
|---|---|---|
| **A. JSON files in a Unity Catalog volume (landing zone)** | Each response is saved as soon as it arrives (1); files are easy to inspect and to copy as test fixtures | Two copies of the data (files and bronze); ~3,400 small files, fine at this scale |
| B. Delta cache table | One table, queryable with SQL | Slow per-response writes, or batches lost on a crash (1) |
| C. Bronze table as the cache | One copy, simplest (4) | Same batch problem as B (1); mixes the source's history with an ingestion optimisation |
| D. Local disk of the compute | — | Ephemeral: the cache disappears between runs (2) |

### Bronze format

| Option | Pros | Cons |
|---|---|---|
| Raw JSON as a string, plus metadata | Bronze is a literal copy of the source (3); never breaks when the source changes | Querying bronze needs JSON parsing in the query |
| **JSON parsed into columns** | Bronze is directly queryable | Bronze is no longer a literal copy; a change in the source can break the write |
| Only the files, read with Auto Loader, no bronze table | Fewer pieces | No keyed table to `MERGE` into, which is the idempotency mechanism |

## Decision

**Landing zone in a volume, and bronze as JSON parsed into columns.**

### Landing zone

- **Location:** a volume `pokedex.bronze.landing`. Raw files are bronze-level data, so they live in the bronze schema.
- **Content:** each response is written as a JSON file as soon as it arrives, under a path derived from the resource and its id (e.g. `pokemon/25.json`).
- **Cache check:** before requesting a URL, ingestion checks whether its file exists. If it does, the request is skipped.
- **Role:** **the landing zone is the faithful copy of the source** (driver 3). If the parsing into bronze has a bug, bronze is rebuilt from the files without calling PokeAPI.
- **Recovery:** a crash only loses the request in flight (driver 1).

### Bronze tables

- **One table per resource:** `pokedex.bronze.pokemon`, `pokemon_species`, `type`, `move`, `generation`.
- **Grain:** one row per resource (e.g. one row per Pokémon), keyed by its PokeAPI `id`.
- **Parse, don't flatten:**
  - Top-level fields become typed columns.
  - Nested fields stay as Spark `struct` and `array` columns.
  - Exploding nested lists (e.g. one row per Pokémon × move × game) is **silver's** job.
  - Bronze does not filter or rename either: filtering and naming conventions belong to silver (`design.md` 2.1, 2.4, 6.3).
- **Metadata columns:** source URL, file path in the landing zone, download time, `x-pokeapi-hash`, `etag`.
- **Writes:** `MERGE` by `id`. Re-running the load updates existing rows and never duplicates them (`design.md` section 5).
- **Code:** the parsing logic lives in a module in `pokedex/ingestion/`. The notebook only calls it (ADR 0002).

### Sub-decision: who defines the columns

| Option | Pros | Cons |
|---|---|---|
| **Inferred schema, with Delta schema evolution enabled** | No schema code for very large, nested JSON; new source fields are added as new columns | The table's shape can change when the source changes |
| Explicit schema written by hand | Stable, predictable bronze; unexpected changes fail loudly | Very long schemas to write; new source fields are silently ignored |

**Chosen: inferred schema, with schema evolution enabled.** The literal copy of the source already lives in the landing zone, so in bronze simplicity comes first. Strict types and data quality tests belong to silver.

## Consequences

- **Positive:**
  - Interruptions are cheap: a re-run continues from the files that already exist.
  - Bronze is directly queryable with SQL.
  - Test fixtures come from copying a few landing files to `data/fixtures/`.
  - Bronze can always be rebuilt from the landing zone.
- **Negative:**
  - Two copies of the raw data (files and bronze tables).
  - Bronze's columns depend on what the source sends. A source change shows up as new columns, which silver must handle.
  - Two steps instead of one: fetch to the landing zone, then load to bronze.
- **If it goes wrong:**
  - If parsing proves fragile, bronze can switch to raw JSON strings with a new ADR. The landing files make that change cheap, with no new requests.
  - If the number of files grew by orders of magnitude, a file-per-response layout would need rethinking. Not expected with PokeAPI.
- **Open (stage 1):** where the run log lives (an operational schema such as `pokedex.ops`, or bronze).
