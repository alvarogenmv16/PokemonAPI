# 0002. Development workflow and code layout

- **Status:** Accepted
- **Date:** 2026-12-02
- **Stage:** 0
- **Book chapter:** 4 (Choosing Technologies); software engineering and DataOps undercurrents (chapter 2)

## Context

The project has two kinds of code:

- **Data code:** ingestion from PokeAPI and the bronze → silver → gold transformations, written with Python and PySpark and stored as Delta tables.
- **API code:** a FastAPI application that serves gold data.

Constraints and facts:

- Databricks Free Edition only offers **serverless compute**. Its Python environment is ephemeral: packages installed with `%pip` disappear when the session ends.
- The API will run **outside Databricks**, so the repository will contain regular Python code in any case.
- The project checklist requires **tests that don't need the network** (recorded fixtures instead of calls to PokeAPI) and data quality tests in silver.
- Development happens on **Windows**, where running Spark locally needs Java and, to write files, extra Hadoop utilities (`winutils`).

### Spike (2026-12-02)

Before deciding, a throwaway spike checked how a notebook in a Databricks Git folder imports and tests repository code:

- The Git folder adds the **repository root** and the **notebook's own folder** to `sys.path` automatically.
- A module under `src/` could only be imported after adding `src/` to `sys.path` by hand.
- `pytest` is **not preinstalled**; `%pip install pytest` works but restarts the Python interpreter.
- `pytest.main(...)` runs inside the notebook and sees the notebook's `sys.path`. A test against the module passed.
- `%autoreload 2` picks up changes to `.py` files without restarting.
- Serverless runs **Python 3.12**.

## Decision drivers

1. **Offline testability:** tests must run without calling PokeAPI.
2. **Fast feedback:** short time between changing a line and seeing whether it works.
3. **Low setup complexity:** few installs, credentials and versions to keep aligned.
4. **Fidelity:** what is tested behaves like what runs for real.
5. **Learning value:** close to how real teams work.

## Considered options

### Option A: notebooks only in Databricks

All code lives in notebook cells inside the Git folder.

- **Pros:** no local setup (3); maximum fidelity (4); comfortable for exploring data.
- **Cons:** logic in cells can't be imported by pytest, so testing is hard (1); `.ipynb` diffs are noisy (metadata, outputs); code split between notebooks and the API's regular Python.

### Option B: Python package with thin notebooks, local Spark for tests

Logic in `.py` modules; notebooks only call them; tests run locally with PySpark installed on the laptop.

- **Pros:** everything testable offline (1); standard practice (5); clean diffs.
- **Cons:** local Spark on Windows adds friction (3); the local PySpark version can differ from the Databricks runtime (4); every change needs a push and a pull to reach Databricks (2).

### Option C: local IDE with Databricks Connect

Code is written in VS Code and Spark operations run remotely on Databricks serverless.

- **Pros:** no local Spark or Java (3); real Databricks Spark (4); IDE debugging and a fast loop (2).
- **Cons:** Spark tests need the network and Databricks to be available (1); needs a Databricks token on the laptop and a matching library version; support and limits in Free Edition unverified.

### Option D: Python package separating pure logic from Spark I/O

The structure of option B plus a design principle: keep pure logic (no side effects) apart from the input/output code that talks to PokeAPI or Delta. Much of the project's logic doesn't need Spark (HTTP client, cache, retries, type effectiveness, team analysis, similarity).

- **Pros:** most code is tested quickly against fixtures (1, 2); Spark is only needed where it is really used (3); teaches a reusable design principle (5).
- **Cons:** requires discipline to keep logic out of notebooks and to keep I/O apart from computation; Delta writes can only be tested in Databricks (4, partially).

## Decision

I choose **option D**, with a clear split of where each kind of code is developed and run:

- **Data code lives and runs in Databricks.** Ingestion and transformations are `.py` modules in the repository, edited and run through the Databricks Git folder. Notebooks are thin entry points that import those modules, plus separate exploration notebooks. No business logic lives in notebook cells.
- **Data tests run in Databricks** with pytest launched from a notebook, against recorded fixtures. They don't call PokeAPI, which meets the "no network" requirement (1). There is no local Spark (3).
- **API code lives and runs locally** in VS Code. API tests use small sample gold data, so they need neither Databricks nor the network.
- **Gold contract:** the gold tables, columns and types the API reads are defined explicitly. The API's sample data follows that contract. Changing a gold table means updating the contract and the sample data, so breakage is visible instead of silent.
- **GitHub is the single source of truth for code.** The Git folder and the local folder are two copies of the same repository: pull before working on either side, commit and push when done.

### Sub-decision: package at the repository root (no `src/` layout)

The package `pokedex/` sits at the repository root, next to `docs/` and `notebooks/`.

| Option | Pros | Cons |
|---|---|---|
| `src/` layout + `sys.path` set by hand in each notebook | Standard layout for published packages | Repeated boilerplate; fragile, because the relative path depends on how deep the notebook is |
| `src/` layout + install the package (`pyproject.toml`, `%pip install -e`) | The textbook approach | More setup; must be reinstalled every session (ephemeral environment) |
| **Package at the root** | Imports work with no extra code, because the Git folder already puts the root on `sys.path` (spike) | Loses the `src/` layout's protection against packaging mistakes |

The `src/` layout's benefit is catching packaging errors before publishing a library. This project is an application and publishes nothing, so that benefit doesn't apply, while its cost (path boilerplate in every notebook) would. Locally, pytest is pointed at the root with one line of configuration.

### Sub-decision: dependencies in `requirements.txt`

Python dependencies (e.g. `pytest`) are listed in a `requirements.txt` at the repository root and installed with `%pip install -r` in the **first cell** of each notebook that needs them. It goes first because `%pip` restarts the interpreter and anything defined before it is lost.

| Option | Pros | Cons |
|---|---|---|
| `%pip install <package>` in each notebook | Explicit | Versions scattered across notebooks |
| Serverless **Environment** panel | Installs automatically | Dependencies hidden in workspace settings, not in git |
| **`requirements.txt` + `%pip install -r`** | Versioned in git, one place, reviewable | One more file to maintain |

### Initial layout

```
pokedex/
    ingestion/        # HTTP client, cache, retries, bronze writer
    transformations/  # silver and gold logic
    api/              # FastAPI app (developed locally)
notebooks/            # thin entry points and exploration
tests/
data/fixtures/        # recorded PokeAPI responses for tests
requirements.txt
```

The layout may evolve; the rule that does not change is that logic lives in `pokedex/`, not in notebooks.

## Consequences

- **Positive:**
  - No local Spark or Java on Windows.
  - Pure logic is testable with pytest against fixtures.
  - One codebase in one repository for data and API.
  - Clean diffs and code that is easy to review.
- **Negative:**
  - Data tests need a Databricks session. They are offline from PokeAPI, but not from Databricks.
  - Delta reads and writes can only be tested in Databricks.
  - Editing in the browser is less comfortable than in an IDE.
  - Notebooks that run pytest need some boilerplate: `%pip install -r requirements.txt`, `sys.dont_write_bytecode = True` and `-p no:cacheprovider`, so no cache folders end up in the repository.
  - The local environment must use **Python 3.12** to match serverless.
  - Any change to a gold table that the API reads requires updating the contract and the API's sample data.
- **If it goes wrong:**
  - If the feedback loop in Databricks is too slow, add Databricks Connect for development (a new ADR) without changing the layout.
  - If logic starts leaking into notebooks, the warning sign is code that can't be reached from a test.
  - Moving to a `src/` layout later is cheap while the codebase is small, and more expensive as notebooks multiply.
