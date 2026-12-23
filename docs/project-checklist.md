# Project checklist: Pokédex Platform

Single document to track progress. Tick a box when it is truly done, not when it has been attempted. If a box can't be ticked, write the blocker down in the log section.

Reference book: *Fundamentals of Data Engineering*, Joe Reis & Matt Housley (O'Reilly). Use a legitimate edition. Chapter numbering may vary between editions.

## 1. Project information

**Goal:** a data platform that ingests PokeAPI data into Databricks, refines it through bronze, silver and gold layers, and serves it through an API that answers questions PokeAPI can't answer by itself. I must be able to explain every decision without AI.

**Why this API exists:** PokeAPI serves one resource per request. It can't filter by attribute, can't join entities (Pokémon × moves × types) in a single query, and can't aggregate or compute derived data. Answering "which Water-type Pokémon learn Ice Beam?" or "what are my team's shared weaknesses?" would take hundreds of requests plus custom logic. This project precomputes that work in Databricks and serves the answers.

**Products:**

- **P4 — Responsible ingestion:** cache, retries, incremental load, run log.
- **P1 — Analytical Pokédex:** bronze, silver, gold and data quality tests.
- **P2 — Pokédex API:** FastAPI endpoints served from gold (see section 2).

**Stack:** Python, PySpark and Delta Lake on Databricks Free Edition (or local), Spark SQL, FastAPI.

**Pace:** 7 weeks, 10 hours per week (about 70 hours).

**Rules:**

- [ ] I write the core ingestion and model code. The AI reviews it afterwards.
- [ ] Every significant change gets a 5-line note: what it does, why, what happens if it fails.
- [ ] Architecture decisions are recorded in `docs/adr/`.
- [ ] PokeAPI data is used for learning only and is not redistributed.

**Start date:** 02/12/2026
**Planned end date:** ____________

## 2. API scope

The questions the API answers. They drive the design of the gold tables, not the other way round (chapter 8).

| # | Capability | What it answers | Data it needs from gold |
|---|---|---|---|
| A1 | **Catalogue: lists** | List all Pokémon, all types, all generations. List Pokémon by type and by generation (full list, paginated). | Pokémon with their types and generation |
| A2 | **Pokémon detail** | Everything about one Pokémon: stats, types, generation, ranking within its type. | Stats, types, generation, rankings |
| A3 | **Search with filters** | Pokémon matching several criteria at once (type, generation, minimum stats), sorted by a stat. | Same as A1/A2, shaped for filtering |
| A4 | **Move learners** | Which Pokémon can learn a given move, optionally filtered by type. | Learnsets (Pokémon × move) and move details |
| A5 | **Team analysis** | For a team of up to 6 Pokémon: weaknesses and resistances by type (including dual types), types the team is weak to as a whole, and offensive coverage from the damaging moves its members can learn. | Type effectiveness matrix, Pokémon types, learnsets, move types and damage class |
| A6 | **Similar Pokémon** | Pokémon that could fill the same role as a given one, based on their stats (and possibly types). | Stat profile per Pokémon, a role/similarity definition |

### Open design decisions

Answer these in stage 0 (design document) or in an ADR when the stage reaches them. They are learning points: write down the options and why I chose one.

- [ ] **Which Pokémon count?** Only default forms, or also alternate forms (megas, regional forms)? It changes the grain and every count.
- [ ] **Learnsets across games:** a Pokémon learns different moves in different games (version groups). Which one(s) does "can learn" mean?
- [ ] **Coverage rules:** which moves count for coverage (only damaging moves? does STAB, same-type attack bonus, matter?)
- [ ] **Type chart by generation:** type effectiveness changed over generations (e.g. Fairy appeared in gen 6). Use the current chart only?
- [ ] **Similarity definition:** what does "same role" mean, and how is it measured (raw stats, stat proportions, a derived role label, types)?
- [ ] **URL design:** filters as query parameters (`/pokemon?type=fire`) or nested resources (`/types/fire/pokemon`), or both?
- [ ] **How the API reads gold:** query Databricks directly at request time, or export gold to a local store the API reads (e.g. DuckDB/SQLite)? (Stage 4, chapter 9.)

## 3. Book chapters

Tick each chapter once it has been read and its control questions answered without AI.

| Read | Chapter | Level | What I must learn | Where it applies |
|---|---|---|---|---|
| [ ] | 1. Data Engineering Described | Essential | Define my role and which tasks add value | Overall framing |
| [ ] | 2. The Data Engineering Lifecycle | Essential | Place each decision in a lifecycle stage and in the undercurrents | Stages 0–6 |
| [ ] | 3. Designing Good Data Architecture | Essential | Weigh trade-offs between cost, complexity and maintainability | Stage 0 (design) |
| [ ] | 4. Choosing Technologies | Essential | Justify each tool with criteria, not hype | ADRs and architecture |
| [ ] | 5. Source Systems | Essential | Understand a source's limits, guarantees and behaviour | Stage 0 and ingestion |
| [ ] | 6. Storage | Essential | Choose format and partitioning based on the query pattern | Stage 2 (silver) |
| [ ] | 7. Ingestion | Essential | Idempotency, retries, incremental loads and delivery guarantees | Stage 1 (P4) |
| [ ] | 8. Queries, Modeling, and Transformation | Essential | Grain, dimensions, keys and transformation design | Stage 3 (gold) |
| [ ] | 9. Serving Data | Essential | Design the output for its consumer | Stages 4–5 (API) |
| [ ] | 10. Security and Privacy | Essential | Least privilege, data classification and access control | Stage 6 |
| [ ] | 11. The Future of Data Engineering | Optional | Context for deciding what to learn next | Closing |

**Undercurrents from chapter 2** (review at every stage):

- [ ] Security: who accesses what, and where credentials live.
- [ ] Data management: catalogue, lineage and quality.
- [ ] DataOps: testing, automation and monitoring.
- [ ] Data architecture: decisions that last over time.
- [ ] Orchestration: dependencies, retries and scheduling.
- [ ] Software engineering: maintainable code, tests and version control.

## 4. Project stages

### Stage 0: reading and design (week 1)

**Goal:** understand the problem before writing code.

- [X] Read chapters 1 to 5.
- [X] Complete the stage 0 sections of `docs/design.md`, without AI.
- [X] Explore the PokeAPI resources the API scope needs (`pokemon`, `pokemon-species`, `type`, `move`, `generation`) and estimate how many requests a full load takes.
- [X] Make a test request to PokeAPI from Databricks and record the result.
- [X] Answer the open design decisions that affect the model (forms, learnsets across games, type chart).
- [X] Define the grain of `fact_pokemon_stats` and write down why.
- [X] List at least five expected failures and what the system does in each case.
- [X] Create `docs/adr/0002-*.md` with the main technology choice.

**Exit criterion:** I can explain the grain of the fact table, which PokeAPI resources I ingest and why, and what happens if the load runs twice.

### Stage 1: responsible ingestion, P4 (week 2)

**Goal:** fetch data without repeating requests or overloading the source.

- [X] Read chapter 7.
- [ ] Implement a local cache keyed by URL.
- [ ] Implement retries with increasing backoff for 429 and 5xx, following the request policy (ADR 0005).
- [ ] Implement incremental load by identifier.
- [ ] Ingest the resources defined in stage 0: Pokémon, species, types, moves and generations.
- [ ] Save each raw response as a file in the landing zone volume (ADR 0004).
- [ ] Load the landing files into the bronze Delta tables, parsed into columns, with `MERGE` by id.
- [ ] Log per run: total requests, requests avoided by cache, errors and duration.
- [ ] Record responses in `data/fixtures/` and write tests that don't need the network.
- [ ] Check that a second run doesn't repeat requests.

**Exit criterion:** the second run makes no repeated requests, and I can explain my delivery guarantee.

**Risks:** the source blocks me. If that happens, work from the fixtures. Moves add many requests: ingest them last so a block doesn't stop the rest.

### Stage 2: normalised silver, P1 (week 3)

**Goal:** turn the raw JSON into clean, typed tables.

- [ ] Read chapter 6.
- [ ] Normalise species, Pokémon, stats, types and generations.
- [ ] Normalise moves (type, power, damage class) and learnsets (Pokémon × move × how it is learned × game).
- [ ] Normalise type damage relations (attacking type × defending type → multiplier).
- [ ] Remove duplicates and define keys.
- [ ] Write key uniqueness tests.
- [ ] Write null tests for required fields.
- [ ] Write tests for valid relationships between tables.
- [ ] Justify the chosen format and partitioning (learnsets is the largest table: start there).

**Exit criterion:** all tests pass and I can justify the format and partitioning.

**Risks:** mixing cleaning with business logic. Keep them separate. Learnsets come as deeply nested JSON: flatten them step by step and test each step.

### Stage 3: gold, P1 (week 4)

**Goal:** build the tables the API needs, starting from the questions in section 2.

- [ ] Read chapter 8.
- [ ] Create `fact_pokemon_stats` with the grain defined in stage 0.
- [ ] Create type, generation and species dimensions.
- [ ] Create the type effectiveness matrix (supports A5).
- [ ] Create the learnset table the API reads (supports A4 and A5).
- [ ] Compute rankings within type (supports A2 and A3).
- [ ] Compute the stat profile or features for similarity (supports A6).
- [ ] Map each gold table to the capabilities (A1–A6) it serves. No gold table without a consumer.
- [ ] Decide whether any dimension needs history and justify it in an ADR.
- [ ] Write three validation queries with expected results.
- [ ] Verify that the grain doesn't produce duplicates in joins.

**Exit criterion:** I can explain why the grain is what it is, what would change if I modified it, and which endpoint each gold table serves.

**Risks:** choosing the grain for convenience instead of for the business question. Building gold tables nobody consumes.

### Stage 4: API core, P2 (week 5)

**Goal:** expose the catalogue to a real consumer.

- [ ] Read chapter 9.
- [ ] Decide how the API reads gold and record it in an ADR.
- [ ] Decide the URL design and record it in an ADR.
- [ ] A1: list endpoints (Pokémon, types, generations, Pokémon by type, Pokémon by generation) with pagination.
- [ ] A2: `GET /pokemon/{name}` with stats, types, generation and ranking within its type.
- [ ] A3: search with combined filters and sorting.
- [ ] A4: move learners, optionally filtered by type.
- [ ] Validate inputs and return clear errors (unknown name, unknown type, invalid filter).
- [ ] Define response models with explicit types.
- [ ] Test every endpoint with test gold data.

**Exit criterion:** these endpoints serve from gold, and I can explain what format I would give an analyst versus an application.

**Risks:** exposing internal tables without a response contract.

### Stage 5: API analytics, P2 (week 6)

**Goal:** the endpoints that justify the API.

- [ ] A5: team analysis with defensive weaknesses and resistances (dual types included), shared weaknesses and offensive coverage from learnable moves.
- [ ] A6: similar Pokémon that could fill the same role.
- [ ] Decide which logic is precomputed in gold and which runs at request time, and justify it.
- [ ] Test with known cases (e.g. a dual type with a ×4 weakness, a type with an immunity, a team with no coverage against a type).

**Exit criterion:** I can explain, for each analytic endpoint, where its logic lives (gold or API) and why.

**Risks:** analysis logic duplicated between Databricks and the API. Keep one source of truth.

### Stage 6: security, quality and closing (week 7)

**Goal:** leave the project documented and reviewed.

- [ ] Read chapter 10 and, for context, chapter 11.
- [ ] Review which data is sensitive and how access is controlled.
- [ ] Review credentials: none in the code or the repository.
- [ ] Write the architecture README with a diagram.
- [ ] Write a note on known failures and limitations.
- [ ] Do a critical code review with AI, using the AI as a reviewer.
- [ ] Tick the definition of done in `docs/01-definition-of-done.md`.

**Exit criterion:** every item in the definition of done is ticked.

### Stage 7: operations (after closing)

- [ ] Reprocess a range (backfill) without duplicating data.
- [ ] Check data freshness and define an alert.
- [ ] Document what to do when a load fails.

**Exit criterion:** I can explain how to handle a failed load without looking anything up.

## 5. Weekly plan at a glance

| Week | Stage | Deliverable | Done |
|---|---|---|---|
| 1 | Design | `design.md` (stage 0 sections) complete and one PokeAPI response in bronze | [ ] |
| 2 | Ingestion (P4) | All resources in bronze, second run without repeated requests, run log | [ ] |
| 3 | Silver (P1) | Silver tables, learnsets and type relations included, with green tests | [ ] |
| 4 | Gold (P1) | Gold tables mapped to A1–A6, `fact_pokemon_stats` with documented grain | [ ] |
| 5 | API core (P2) | A1–A4 serving from gold, with tests | [ ] |
| 6 | API analytics (P2) | A5 and A6 working, with tests | [ ] |
| 7 | Closing | Architecture README and ticked definition of done | [ ] |

**Cut rule:** if a week doesn't meet its deliverable, cut secondary scope, not the deliverable. Cut order if needed: A6 first, then A3, then the coverage part of A5.

## 6. Definition of done

### P4: responsible ingestion

- [ ] Local cache keyed by URL.
- [ ] Retries with increasing backoff and a maximum number of attempts.
- [ ] Incremental load by identifier.
- [ ] Run log with metrics.
- [ ] Tests with recorded responses.
- [ ] I can explain my delivery guarantee and why.

### P1: analytical Pokédex

- [ ] Raw responses in the landing zone, and bronze Delta tables parsed from them.
- [ ] Silver normalised, without duplicates and with correct types.
- [ ] Gold with `fact_pokemon_stats`, dimensions, type matrix and learnsets.
- [ ] Uniqueness, null and relationship tests.
- [ ] I can explain the grain of the fact table without AI.
- [ ] I can explain without AI what happens if I run the load twice.

### P2: Pokédex API

- [ ] A1–A6 working and tested.
- [ ] Typed response models and clear errors.
- [ ] I can explain why each endpoint is worth having compared with calling PokeAPI directly.

## 7. Control questions

Answer these without AI before closing each stage:

- [ ] What decision did I make in this stage, and why?
- [ ] What happens if this stage fails halfway?
- [ ] Which chapter explains the main concept, and what does it give me?

## 8. Out of scope

Not done, even if ideas come up. Write them in the extras section and revisit them after closing.

- Custom user interface.
- Real-time ingestion.
- User authentication on the API.
- Sources other than PokeAPI.

## 9. Extras

_Ideas to revisit after closing._

- Derived role label per Pokémon (e.g. physical sweeper, special wall) as a business rule in gold.
- Evolution chains with stat gains per evolution.
- History of type and stat changes across generations (`past_types`, `past_stats`), modelled as SCD type 2.
- Aggregated stats by generation and type (power creep across generations).
- Search by name in any language (e.g. "Dracaufeu" → Charizard).

## 10. Log

_Blockers, decisions and notes, newest first._

### 2026-12-23 — Unity Catalog layout and stage 0 model decisions

**Decisions**

- [ADR 0003](adr/0003-unity-catalog-namespace-layout.md) accepted: catalog `pokedex` with one schema per layer (`bronze`, `silver`, `gold`). `CREATE CATALOG` works in Free Edition; the catalog is created. The schemas will be created from code with `CREATE SCHEMA IF NOT EXISTS`.
- [design.md](design.md) stage 0 sections completed (with AI help, see the note in the document):
  - Scope: default forms plus regional forms.
  - Learnsets: the latest game each Pokémon appears in.
  - Type chart: the latest one.
  - The 3 extra types (`stellar`, `unknown`, `shadow`) are removed in silver.
  - Grain: one row per Pokémon in scope.
  - Idempotency: guaranteed in ingestion (cache + `MERGE` by key).

**Pending**

- Answer the stage 0 control questions without AI before closing the stage.

### 2026-12-02 — Spike: importing and testing repository code from Databricks

Throwaway spike to check option D of ADR 0002 before accepting it.

**Facts**

- The Git folder adds the repository root and the notebook's folder to `sys.path` automatically.
- A package under `src/` only imports after adding `src/` to `sys.path` by hand.
- `pytest` is not preinstalled on serverless; `%pip install` works but restarts the interpreter, so it must be the first cell.
- `pytest.main(...)` runs inside the notebook and the test passed.
- `%autoreload 2` picks up changes to `.py` files without restarting.
- Serverless runs Python 3.12, and its Python environment is ephemeral.

**Decisions** (recorded in [ADR 0002](adr/0002-development-workflow-and-code-layout.md))

- Package `pokedex/` at the repository root, no `src/` layout.
- Dependencies in `requirements.txt`, installed with `%pip install -r` in the first cell.
- Python 3.12 locally, to match serverless.

### 2026-12-02 — PokeAPI connectivity test from Databricks

Notebook: `notebooks/Exploration.ipynb` (Databricks Git folder, serverless compute).

**Facts**

- Databricks serverless can reach PokeAPI: `GET /pokemon/pikachu` → 200 in ~0.5 s, ~350 KB of JSON (mostly `moves`).
- Volume of a full load: `pokemon` 1351, `pokemon-species` 1025, `type` 21, `move` 938, `generation` 9 → ~3,350 detail requests, ~30 min if sequential.
- The source allows caching for 24 h (`cache-control: max-age=86400`) and is served from a CDN (`cf-cache-status: HIT`).
- No rate-limit headers: the limit is unknown, so retries with backoff on 429 are needed anyway.
- Each response has an `etag` (enables conditional requests, `304 Not Modified`) and `x-pokeapi-hash` / `x-pokeapi-deploy-date` (data version).

**Implications / open points**

- The main risk (no outbound network from Databricks) is ruled out: ingestion can run in Databricks.
- 1351 Pokémon vs 1025 species → 326 alternate forms. Decide the grain of `fact_pokemon_stats` (species or variant).
- 21 types vs 18 playable ones → decide whether to filter the special types and in which layer.
- Stat names use hyphens (`special-attack`) → column naming convention in silver.
- Store `x-pokeapi-hash` in the run log: useful for incremental loads and lineage.
