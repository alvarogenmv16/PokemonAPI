"""Project settings: names, paths, resources and the request policy.

Every value the pipeline needs that is not logic lives here (ADR 0006), so a change
(a new resource, a slower request pace) is made in one place.

This module is pure: it imports nothing from Spark or the network, so it can be
imported anywhere, including tests and the local API code.

No secrets belong here. Credentials go in environment variables or Databricks
secrets, never in the repository.
"""

from dataclasses import dataclass

# --- Unity Catalog namespace (ADR 0003, ADR 0006) ---------------------------

CATALOG = "pokedex"

BRONZE_SCHEMA = "bronze"
SILVER_SCHEMA = "silver"
GOLD_SCHEMA = "gold"
OPS_SCHEMA = "ops"  # operational data, not a medallion layer (ADR 0006)

# All schemas the pipeline creates with CREATE SCHEMA IF NOT EXISTS.
SCHEMAS = (BRONZE_SCHEMA, SILVER_SCHEMA, GOLD_SCHEMA, OPS_SCHEMA)


def table_name(schema: str, table: str) -> str:
    """Full three-level name of a table, e.g. 'pokedex.bronze.pokemon'."""
    return f"{CATALOG}.{schema}.{table}"


# --- Landing zone (ADR 0004, ADR 0006) --------------------------------------

LANDING_VOLUME = "landing"
# Unity Catalog volumes are mounted under /Volumes/<catalog>/<schema>/<volume>.
LANDING_VOLUME_PATH = f"/Volumes/{CATALOG}/{BRONZE_SCHEMA}/{LANDING_VOLUME}"

# --- Run log (ADR 0006) -----------------------------------------------------

RUN_LOG_TABLE = table_name(OPS_SCHEMA, "ingestion_runs")

# --- Source: PokeAPI ---------------------------------------------------------

API_BASE_URL = "https://pokeapi.co/api/v2"

# Page size for list endpoints (e.g. /pokemon?limit=...&offset=...).
# Large enough to need only a few pages per resource, small enough to keep each
# list response modest.
LIST_PAGE_SIZE = 500


@dataclass(frozen=True)
class Resource:
    """A PokeAPI resource the pipeline ingests.

    `endpoint` is the name in PokeAPI's URLs (may contain hyphens).
    `name` is the snake_case name used for the bronze table and the landing
    folder, because Unity Catalog names are lowercase snake_case (ADR 0003).
    """

    endpoint: str
    name: str

    @property
    def list_url(self) -> str:
        return f"{API_BASE_URL}/{self.endpoint}/"

    @property
    def bronze_table(self) -> str:
        return table_name(BRONZE_SCHEMA, self.name)

    @property
    def landing_dir(self) -> str:
        return f"{LANDING_VOLUME_PATH}/{self.name}"


# The resources defined in stage 0. Adding one here is all it takes to ingest it.
RESOURCES = (
    Resource(endpoint="pokemon", name="pokemon"),
    Resource(endpoint="pokemon-species", name="pokemon_species"),
    Resource(endpoint="type", name="type"),
    Resource(endpoint="move", name="move"),
    Resource(endpoint="generation", name="generation"),
)

# --- Request policy (ADR 0005) ----------------------------------------------


@dataclass(frozen=True)
class RequestPolicy:
    """How PokeAPI is called. Frozen, so no code can change it mid-run.

    Tests build their own instance, e.g. RequestPolicy(min_interval_s=0).
    """

    # Pacing
    min_interval_s: float = 0.1

    # Retries and backoff
    max_attempts: int = 5  # first request + 4 retries
    backoff_base_s: float = 1.0  # waits 1, 2, 4, 8 s (+ jitter)
    backoff_cap_s: float = 60.0  # no single wait is longer, Retry-After included
    jitter_ratio: float = 0.5  # up to +50 % random extra on the computed wait
    retryable_status_codes: frozenset[int] = frozenset({429, 500, 502, 503, 504})

    # Circuit breaker: consecutive URLs failing with transient errors
    breaker_threshold: int = 10

    # Timeouts
    connect_timeout_s: float = 5.0
    read_timeout_s: float = 30.0

    # Client identity: names the project, no personal data
    user_agent: str = "pokedex-platform/0.1 (learning project)"

    @property
    def timeout(self) -> tuple[float, float]:
        """Timeout in the (connect, read) form that `requests` expects."""
        return (self.connect_timeout_s, self.read_timeout_s)


REQUEST_POLICY = RequestPolicy()
