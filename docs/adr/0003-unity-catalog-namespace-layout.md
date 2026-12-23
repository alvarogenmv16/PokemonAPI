# 0003. Unity Catalog namespace layout

- **Status:** Accepted
- **Date:** 2026-12-23
- **Stage:** 0
- **Book chapter:** 3 (Designing Good Data Architecture); data management and security undercurrents (chapter 2)

## Context

Bronze, silver and gold need a place in Unity Catalog, where every table has a three-level name: `catalog.schema.table`. Each layer holds several tables, one per PokeAPI resource or model entity (e.g. `pokemon`, `pokemon_species`, `type`, `move`, `generation` in bronze; `fact_pokemon_stats` and its dimensions in gold).

- **Bronze** stores the raw responses from PokeAPI.
- **Silver** stores the cleaned, typed and normalised tables.
- **Gold** stores the tables the API reads. The API reads **only gold**, so gold is the only layer an outside consumer needs access to (least privilege, chapter 10).
- Volumes (file storage, e.g. for the ingestion cache) also live inside a `catalog.schema`.

**Checked in Free Edition (2026-12-23):** `CREATE CATALOG IF NOT EXISTS pokedex;` works, so all three options are possible.

## Decision drivers

1. **Clarity:** when browsing the catalog, it is obvious which layer a table belongs to.
2. **Permissions per layer:** access can be granted to gold without exposing bronze or silver.
3. **Simplicity:** few objects to create and manage for a single-person project.
4. **What Free Edition allows.**

## Considered options

### Option 1: one catalog, one schema per layer

`pokedex.bronze.pokemon`, `pokedex.silver.pokemon`, `pokedex.gold.fact_pokemon_stats`

- **Pros:** the layer is part of the name and of the catalog tree (1); permissions can be granted per schema, e.g. `SELECT` on `pokedex.gold` only (2); one catalog and three schemas (3); the most common layout for a medallion architecture.
- **Cons:** three schemas to create instead of one; queries that join layers need the full name.

### Option 2: one catalog, one schema, layer as a table prefix

`pokedex.main.bronze_pokemon`, `pokedex.main.silver_pokemon`

- **Pros:** a single schema (3).
- **Cons:** the layer is only a naming convention, nothing enforces it (1); permissions must be granted table by table, so a new gold table is not covered automatically (2); the schema becomes a long flat list.

### Option 3: one catalog per layer

`bronze.pokedex.pokemon`, `silver.pokedex.pokemon`

- **Pros:** strongest isolation between layers (2).
- **Cons:** three catalogs for one small project (3); catalogs are normally used for bigger boundaries (projects, environments such as dev and prod), so this spends that level on something a schema already solves; depends on Free Edition allowing several catalogs (4).

## Decision

I choose **option 1**: a catalog `pokedex` with the schemas `bronze`, `silver` and `gold`.

The layer becomes part of each table's name and of the catalog tree (driver 1), and permissions can be granted per layer: the API only gets `SELECT` on `pokedex.gold` (driver 2). It costs three schemas, which is still simple (driver 3). Option 3 isolates more but uses the catalog level for something a schema already does, and option 2 leaves the layer as a convention nobody enforces.

Naming: catalog, schema and table names in lowercase `snake_case`, because Unity Catalog stores names in lowercase.

## Consequences

- **Positive:**
  - The catalog tree mirrors the architecture: `pokedex` → `bronze` / `silver` / `gold`.
  - Least privilege is easy: grant access per schema, not per table.
  - New tables inherit their layer's permissions automatically.
- **Negative:**
  - Code must use full names (`pokedex.silver.pokemon`). To avoid hard-coding them, the catalog name should be configurable in one place.
  - Where operational objects live (ingestion cache volume, run log table) is still open; decided in stage 1.
- **If it goes wrong:**
  - If Free Edition doesn't allow creating catalogs, use the default catalog with one schema per layer (e.g. `workspace.pokedex_bronze`). It is the same idea one level down.
  - Renaming or moving tables later is cheap while there is little data and few consumers, and gets more expensive once the API reads gold.
