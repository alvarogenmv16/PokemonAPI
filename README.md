# Pokédex Platform

A learning project in data engineering. It ingests data from [PokeAPI](https://pokeapi.co/) into Databricks, refines it through bronze, silver and gold layers (Delta Lake), and serves it through a FastAPI application that answers questions PokeAPI can't answer by itself: filtered search, move learners, team analysis and similar Pokémon.

- **Plan and progress:** [docs/project-checklist.md](docs/project-checklist.md)
- **Architecture decisions:** [docs/adr/](docs/adr/)

## Repository layout

```
pokedex/            Python package (ingestion, transformations, api)
notebooks/          Databricks entry points and exploration
tests/              pytest tests
data/fixtures/      recorded PokeAPI responses for offline tests
docs/               checklist, design documents and ADRs
```

PokeAPI data is used for learning only and is not redistributed.
