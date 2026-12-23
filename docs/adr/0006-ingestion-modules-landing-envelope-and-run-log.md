# 0006. Ingestion modules, landing file envelope and run log

- **Status:** Accepted
- **Date:** 2026-12-23
- **Stage:** 1
- **Book chapter:** 7 (Ingestion), 2 (undercurrents: data management, DataOps, software engineering)

## Context

ADR 0004 decided the landing zone (one JSON file per response) and the bronze tables. ADR 0005 decided the request policy. Turning both into code leaves three questions open:

1. **How the code in `pokedex/ingestion/` is organised.** The five resources (`pokemon`, `pokemon-species`, `type`, `move`, `generation`) follow exactly the same process: discover the URLs, fetch, save, load to bronze.
2. **Where the response headers go.** Bronze needs `etag`, `x-pokeapi-hash` and the download time as metadata columns (ADR 0004), but a file holding only the response body loses them.
3. **Where the run log lives.** ADR 0004 left it open: an operational schema such as `pokedex.ops`, or bronze.

ADR 0002 requires pure logic to be separated from I/O, so it can be tested with fixtures and without real waits.

## Decision drivers

1. **Testability:** each piece of logic can be tested alone, without network, Spark or real waits (ADR 0002).
2. **No duplicated logic:** the process is written once, and the resource is a parameter.
3. **Survive interruptions:** a crash must never leave a half-written or mismatched file that the cache check takes as valid (ADR 0004).
4. **Separation of concerns:** data about Pokémon and data about the pipeline's own runs are kept apart.
5. **Simplicity** for a single-person project.

## Considered options

### Module organisation

| Option | Pros | Cons |
|---|---|---|
| A. One module `ingestion.py` | Easy to start | Mixes HTTP, files and Spark; hard to test in parts (1); grows into one long file |
| B. One module per resource | Easy to find a resource's code | Five near-identical copies of the same process (2) |
| **C. One module per responsibility** | Each piece is tested alone (1); the process exists once and resources are data (2) | More, smaller files |

### Response headers

| Option | Pros | Cons |
|---|---|---|
| **Envelope: the file holds `metadata` and the untouched `body`** | One file per resource; one atomic write covers everything (3) | The file is not byte-for-byte the response, although the body inside is |
| Sidecar file: `25.json` plus `25.meta.json` | `25.json` is the literal response | Twice the files; two writes that a crash can leave mismatched (3) |
| Metadata in a separate Delta table (manifest) | Literal files | One Delta write per response, the slow path ADR 0004 avoided |

### Run log location

| Option | Pros | Cons |
|---|---|---|
| **A schema `pokedex.ops`** | Operational data apart from domain data (4) | One more schema to create |
| A table in `pokedex.bronze` | Nothing new | Mixes "what PokeAPI says" with "how my run went" (4) |
| JSON files in the volume | No Delta | Hard to query with SQL |

## Decision

**Option C for the modules, an envelope for each landing file, and the run log in `pokedex.ops`.**

### Modules

**P** = pure logic, tested without network or Spark. **I/O** = touches the network, files or Spark.

| Module | Kind | Responsibility |
|---|---|---|
| `pokedex/config.py` | P | All settings in one place: catalog and schema names, volume path, resource list, request policy values (ADR 0005) |
| `ingestion/retry_policy.py` | P | Whether a response or error is retryable, and how long to wait before attempt *n* |
| `ingestion/http_client.py` | I/O | One request to one URL, applying pacing, timeouts, User-Agent and retries. The wait function is injected |
| `ingestion/discovery.py` | P + I/O | Calls each resource's list endpoint and returns `(resource, id, url)`. Extracting the id from a URL is pure |
| `ingestion/landing.py` | P + I/O | The landing path of a resource (pure), whether it exists, and the atomic write of an envelope |
| `ingestion/fetch.py` | I/O | Step 1, the orchestrator: for each URL, skip it if cached, fetch it, save it; circuit breaker; returns the run statistics |
| `ingestion/bronze_load.py` | I/O | Step 2: reads one resource's landing files with Spark, adds the metadata columns and `MERGE`s by `id` |
| `ingestion/run_log.py` | I/O | Writes the run statistics to `pokedex.ops.ingestion_runs` |

- Fetching (step 1) and loading to bronze (step 2) are **independent steps** with their own thin notebooks: `01_fetch_to_landing` and `02_load_bronze`. Step 2 can be re-run without any request.
- **List responses are not cached.** They change when PokeAPI adds resources, and they are one request per resource. Discovery always asks for the current list.

### Landing file envelope

Each file `<resource>/<id>.json` holds:

```json
{
  "metadata": {
    "url": "https://pokeapi.co/api/v2/pokemon/25/",
    "resource": "pokemon",
    "id": 25,
    "fetched_at": "2026-12-23T10:15:00Z",
    "status_code": 200,
    "etag": "...",
    "x_pokeapi_hash": "..."
  },
  "body": { "...": "the response, untouched" }
}
```

- `fetched_at` is in **UTC**, so times compare correctly whatever the compute's timezone.
- `body` is never modified. The landing zone stays the faithful copy of the source (ADR 0004).
- **Atomic write:** the file is written as `<id>.json.tmp` and renamed to `<id>.json` only when complete. A file with its final name is always complete, so the cache check can trust it.
- Only `200` responses are saved. Failures go to the run log, not to the landing zone.

### Run log

- **Schema `pokedex.ops`**, created from code with `CREATE SCHEMA IF NOT EXISTS`, like the layer schemas (ADR 0003). It holds operational data, not a medallion layer.
- **Table `pokedex.ops.ingestion_runs`**, grain: **one row per run and step**.
- Columns: `run_id`, `step` (`fetch` or `load_bronze`), `started_at`, `finished_at`, `status` (`succeeded`, `failed`, `aborted`), counts (`urls_total`, `skipped_cached`, `requests`, `retries`, `failed`, `rows_merged`), and the failed URLs with their status codes.
- The row is written at the end of the step, also when the step fails or the circuit breaker trips.

## Consequences

- **Positive:**
  - Each module can be written and tested on its own, starting with the pure ones.
  - Adding a resource means adding it to the list in `config.py`, not writing new code.
  - A crash never leaves a corrupt file behind a valid name.
  - SQL over `pokedex.ops.ingestion_runs` answers "did the last run work, and how many requests did it make?". This is the evidence for the stage 1 exit criterion (a second run makes 0 requests).
- **Negative:**
  - Eight files for ingestion, plus two notebooks.
  - Landing files are wrapped, so a fixture is an envelope, not a raw PokeAPI response.
  - A fourth schema beyond ADR 0003's three layers.
- **If it goes wrong:**
  - If the compute dies abruptly (not a Python error), the run log row is not written. The landing files are still correct, and the next run continues. If this happens often, write a `running` row at the start and update it at the end.
  - If the module split proves too fine, modules can be merged without changing behaviour. This decision is cheap to reverse.
