# Design

Design decisions about the data model and the pipeline's behaviour.

Architecture decisions (tools, layout, storage, serving) go in `docs/adr/`. This document covers the model: what the data means, what a row represents and how the pipeline behaves when things go wrong.

For each decision: the options I see, which API capabilities (A1–A6, see `project-checklist.md` section 2) each option affects, my decision and why.

> **Note:** the project rule is that this document is written without AI. On 2026-12-23 I asked the AI to complete the stage 0 sections to move forward. Before closing stage 0, I must be able to explain every decision here without reading it.

---

## 1. Questions the system answers

The data is consumed by anyone who wants to build a Pokémon team from scratch and needs information about types, moves and how Pokémon compare.

The questions that drive the model:

- **Which Pokémon exist, and what are they like?** (A1 lists, A2 detail, A3 search) Needs one clean record per Pokémon with its types, generation and stats.
- **Who can learn a move?** (A4) Needs learnsets: Pokémon × move, plus each move's type and damage class.
- **How good is a team, defensively and offensively?** (A5) Needs everything above plus the type effectiveness matrix.
- **Which Pokémon could replace another?** (A6) Needs comparable stat profiles.

**The hardest question is A5.** It combines almost every decision in section 2: which Pokémon exist (2.1), which moves they learn (2.2), how types interact (2.3) and which types exist (2.4). A mistake in any of them shows up there.

## 2. Model decisions needed now (stage 0)

### 2.1 Which Pokémon count?

PokeAPI has 1351 `pokemon` and 1025 `pokemon-species`: 326 alternate forms (megas, regional forms, gigantamax, battle forms, appliance forms…).

- **Options:**
  - Only the default form of each species.
  - Default forms plus regional forms.
  - All forms.
- **Capabilities affected (A1–A6) and how:** each regional form counts as a Pokémon of its own, shown with its region as a prefix (e.g. Ninetales and Alolan Ninetales).
  - **A1/A3:** counts and lists. With regional forms there are two Ninetales; without them, one.
  - **A2:** a regional form has its own detail page, because its types and stats differ.
  - **A5:** types change the analysis: Ninetales is Fire, Alolan Ninetales is Ice/Fairy, with very different weaknesses.
  - **A6:** a regional form can be "similar" to Pokémon its base form isn't.
- **Decision:** default forms and their regional forms. Everything else is excluded:
  - Megas and gigantamax.
  - Battle-only forms (e.g. Aegislash Blade).
  - Other alternate forms, such as Rotom's appliance forms.
  - **Rule in the data:**
    - Keep a `pokemon` if `pokemon.is_default = true` (one per species).
    - Also keep it if its form name starts with a region: `alola`, `galar`, `hisui` or `paldea` (e.g. `ninetales-alola`, `tauros-paldea-combat-breed`).
    - Exclude every other `pokemon`.
    - `pokemon-form.is_default` is **not** the right field: it is `true` for every form within its own variant, including megas.
  - **Layer:** bronze ingests everything as it comes from PokeAPI; silver applies the filter and cleans the filtered data.
- **Why:**
  - **Forms:** regional forms are normal, permanent Pokémon with their own types and stats, so they belong in a team. Megas and gigantamax are temporary battle transformations, and only one can be used per battle. Mixing them in would produce teams and comparisons that can't exist in a game.
  - **Bronze is a copy of the source, not of what I need today.** If I change my mind (e.g. include Rotom's forms), only silver changes and bronze is reused, with no new requests to PokeAPI. The cost is ~326 extra requests in the first load, about 3 minutes, cached afterwards.

### 2.2 Learnsets across games

A Pokémon learns different moves in different games (`version_group_details` inside `moves`).

- **Options:**
  - The learnset of the latest game overall.
  - The learnset of the latest game **each Pokémon appears in**.
  - A fixed generation's learnsets.
- **Capabilities affected (A1–A6) and how:**
  - **A4:** who appears as a learner of a move.
  - **A5:** offensive coverage comes from the moves each team member can learn.
- **Decision:** for each Pokémon, the learnset of the **latest game it appears in**. Games are ordered with the `order` field of the `version-group` resource.
- **Why:**
  - **Against "the latest game overall":** many Pokémon don't appear in the newest games, so they would have no moves and would disappear from A4 and from coverage in A5.
  - **For "latest per Pokémon":** every Pokémon keeps its most recent moves. Newer games give more varied moves, so "weak" Pokémon have a better chance of fitting into a team.
  - **Accepted trade-off:** two Pokémon's learnsets may come from different games.

### 2.3 Type chart by generation

Type effectiveness changed over generations (e.g. Fairy appeared in gen 6, and Steel stopped resisting Ghost and Dark).

- **Options:**
  - The latest generation's type chart.
  - An older chart.
- **Capabilities affected (A1–A6) and how:** the chart doesn't change which Pokémon exist; it changes the **damage multipliers**.
  - **A5:** defensive weaknesses and resistances, and offensive coverage, are computed with these multipliers.
  - For example, with an old chart Dragon has no Fairy weakness and Fairy attacks don't exist.
- **Decision:** the latest generation's type chart (the current `damage_relations` of the `type` resource).
- **Why:** consistency with the rest of the data.
  - The Pokémon's `types` field in PokeAPI holds their **current** types; e.g. Clefairy is Fairy, and older types are in `past_types`.
  - Learnsets are also the latest ones (2.2).
  - An older chart would mix current types and moves with old rules, and Fairy-type Pokémon couldn't be evaluated at all.

### 2.4 Special types

`type` returns 21 types, but 18 are playable.

- **Which are the extra ones?**
  - `stellar` (id 19): a Terastal type from gen 9, which no Pokémon has as its own type.
  - `unknown` (id 10001) and `shadow` (id 10002): not part of the main games' type chart.
- **Decision:** the three extra types are **removed from the model**. From silver onwards they don't exist, so neither gold nor the API ever show them.
- **Do I filter them? In which layer, and why there?**
  - They are kept in **bronze** (a copy of the source, as in 2.1) and removed in **silver**. The silver type table keeps only types that at least one Pokémon in scope has.
  - That rule leaves exactly the 18 playable types without a hard-coded list.
- **Why:**
  - With the three extra types, `GET /types` (A1) would show types a user can never use.
  - The A5 matrix would compute weaknesses against types that never attack.
  - Filtering in silver, not in bronze, keeps the decision reversible without new requests.

## 3. Grain of `fact_pokemon_stats`

- **Grain:** one row represents **one Pokémon in scope** (a default form or a regional form, as defined in 2.1), with its base stats.
- **Why this grain (which question in A1–A6 needs it):**
  - A2 shows one Pokémon's stats and its ranking within its type.
  - A3 filters and sorts Pokémon by stats.
  - A6 compares one Pokémon's stat profile with others.
  - All three ask about *a Pokémon*, so one row per Pokémon answers them directly.
- **What would change with a finer or coarser grain:**
  - **Coarser (one row per species):** regional forms would be lost or mixed with their base form, which breaks decision 2.1 (two Ninetales with different stats can't share a row).
  - **Finer (one row per Pokémon × stat):** easy to add a new stat or average one stat across Pokémon. But filtering by several stats at once (A3: "speed > 100 and attack > 120") needs pivots or self-joins.
  - **Finer (one row per Pokémon × generation, using `past_stats`):** a historical model, which is out of scope (extras: SCD type 2).
- **Natural key (what makes a row unique):** the PokeAPI `pokemon` id. Regional forms have their own ids (≥ 10001), so the id is unique per row.
- **Join warning:** types are many-to-many (a Pokémon can have two). If the fact is joined directly with types, dual-type Pokémon appear twice. Types go in a separate table (Pokémon × type, a *bridge table*). Rankings within a type must be computed with that in mind (stage 3: "verify that the grain doesn't produce duplicates in joins").

## 4. Expected failures

Walk the pipeline step by step: request to PokeAPI → response → write to bronze → run interrupted → run again.

| # | Step | What fails | How I find out | What the system does |
|---|---|---|---|---|
| 1 | Request to PokeAPI | Too many requests (rate limit) | HTTP status `429` | Waits with exponential backoff and retries, up to a maximum number of attempts. If they run out, the URL is marked as failed in the run log and the run continues with the next one |
| 2 | Request to PokeAPI | Server error or no response | HTTP status `5xx`, or a timeout / connection exception | Same retry policy as `429`. These errors are usually temporary |
| 3 | Response | The resource doesn't exist | HTTP status `404` | No retry: a `404` won't fix itself. Logged as failed and skipped |
| 4 | Response | Unexpected format: invalid JSON, or required fields missing (`id`, `name`) | JSON parse error, or a check of required fields | Not written to bronze. Logged as failed with its URL, to investigate |
| 5 | Write to bronze | The Delta write fails (session lost, Databricks error), or the data doesn't match the table's format | Exception raised by the write | Delta writes are atomic: either the whole batch is written or nothing is. The responses are still in the cache, so the next run writes them without new requests |
| 6 | Run interrupted | The run stops halfway (crash, session timeout) | The run log has a start but no end, or the status is still "running" | What was written stays in bronze. The next run only requests what is missing (see section 5) |
| 7 | Run again | The full load is repeated | The run log shows 0 new requests | Nothing is requested again and nothing is duplicated (see section 5) |

## 5. Running the load twice

**Idempotency is guaranteed in ingestion, not in silver.** Running the load twice leaves the same result as running it once:

- **No repeated requests:**
  - Before requesting a URL, ingestion checks the cache.
  - If the response is already there, it is reused.
  - If the resource's id is already in bronze, it is skipped.
  - A second run in a row makes **0 requests**.
- **No duplicated rows:**
  - Writes to bronze use the resource's key (resource name + id).
  - A write either inserts new keys or updates existing ones (`MERGE`, an *upsert*); it never appends a copy.
- **If the first run stopped halfway:** the second run only requests the ids that are missing, and continues where the first one stopped.
- **Delivery guarantee:**
  - A request may be repeated if a run fails between receiving a response and recording it: *at-least-once* requests.
  - Writes by key make the final result in bronze *effectively once*: each resource appears exactly once.
- **Silver deduplication** stays as a safety net and a data quality test, not as the mechanism that guarantees correctness.
- **Refreshing data on purpose** (e.g. when `x-pokeapi-hash` changes) is a separate, explicit mode, decided in stage 1.

## 6. Model decisions for later stages

Not needed in stage 0, but noted here so they are answered in this document when their stage arrives.

### 6.1 Coverage rules (stage 5, A5)

Which moves count for offensive coverage: only damaging moves? Does STAB (same-type attack bonus) matter? Does power matter?

- **Options:**
- **Decision:**
- **Why:**

### 6.2 Similarity definition (stage 5, A6)

What does "could fill the same role" mean, and how is it measured (raw stats, stat proportions, a role label, types)?

- **Options:**
- **Decision:**
- **Why:**

### 6.3 Naming conventions in silver (stage 2)

PokeAPI uses hyphens (`special-attack`). Which convention do column and value names follow in silver and gold?

- **Decision:**
- **Why:**
