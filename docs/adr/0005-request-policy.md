# 0005. Request policy

- **Status:** Accepted
- **Date:** 2026-12-23
- **Stage:** 1
- **Book chapter:** 7 (Ingestion), 5 (Data generation in source systems)

## Context

Ingestion calls PokeAPI over HTTP and saves each response to the landing zone (ADR 0004). The client needs rules for how fast it calls, which errors it retries, how long it waits and when it gives up.

Facts (connectivity test, 2026-12-02):

- A request takes ~0.5 s. Responses are up to ~350 KB.
- PokeAPI is served from a CDN (`cache-control: max-age=86400`) and sends **no rate-limit headers**, so the client cannot read its allowed pace from the responses.
- A full load is ~3,350 requests. Thanks to the landing zone cache, only the first load (and URLs that failed before) make requests.
- PokeAPI is a free community service. The project rules require a polite client: cache, back off on `429`/`5xx`, never hammer the API.
- `design.md` section 4 already says what happens with each failure type. This ADR sets the parameters and the mechanism.

## Decision drivers

1. **Respect the source:** never add load the source did not ask for, and slow down when it signals trouble.
2. **Resilience:** a transient failure must not stop the load; a permanent one must not be retried forever.
3. **Observability:** the run log must be able to count requests, retries and failures.
4. **Testability:** the retry logic must be testable offline and without real waits (ADR 0002).
5. **Simplicity** for a single-person project.

## Considered options

### Pacing

| Option | First load | Pros | Cons |
|---|---|---|---|
| Sequential | ~30 min | Simplest, most polite | No control knob if the source pushes back |
| **Sequential with a configurable minimum interval** | ~35 min | The pace is an explicit parameter; a `429` is fixed by changing a value, not code | Slightly slower |
| Bounded concurrency (e.g. 4 workers) | ~8 min | Fast | More load on the source; threads and write ordering add complexity; the speed is only used once |

### Backoff between retries

| Option | Pros | Cons |
|---|---|---|
| Fixed wait | Simple | Keeps the same pressure on a source that is struggling |
| Exponential | Gives the source more room on each attempt | Many clients that failed together retry together |
| **Exponential with jitter, capped, honouring `Retry-After`** | Standard practice; the source's own instruction wins | Waits are less predictable |

### After the last attempt

| Option | Pros | Cons |
|---|---|---|
| Abort the whole run | No failure goes unnoticed | One bad URL stops the whole load |
| Mark the URL as failed and continue | The rest of the load advances | If the source is down, every URL is tried with all its retries |
| **Continue, with a circuit breaker** | Isolated failures are skipped; a general outage stops the run early | One more rule |

### Implementation

| Option | Pros | Cons |
|---|---|---|
| **Own retry loop** (~30 lines) | Full understanding; easy to count retries for the run log; the wait function can be injected so tests do not sleep | More code to maintain |
| `urllib3.Retry` with an `HTTPAdapter` | Battle-tested; handles `Retry-After` itself | A black box: hard to count retries per URL |
| `tenacity` | Very flexible | An extra dependency for a small problem |

## Decision

**A sequential client with a minimum interval, exponential backoff with jitter for transient errors, a circuit breaker, explicit timeouts, and an own retry loop.**

### Pacing

- One request at a time.
- A **minimum interval of 0.1 s** between the start of two requests. It is a configuration parameter.
- URLs already in the landing zone are skipped **before** pacing applies, so a cached run makes no requests and waits for nothing.

### Which errors are retried

| Response | Kind | Action |
|---|---|---|
| `200` | Success | Save to the landing zone |
| `429` | Transient | Retry with backoff |
| `500`, `502`, `503`, `504` | Transient | Retry with backoff |
| Timeout, connection error | Transient | Retry with backoff |
| `404` | Permanent | Do not retry. Record it and continue |
| Other `4xx` | Permanent | Do not retry. Record it and continue |

### Backoff

- **Attempts:** at most **5 per URL** (the first request plus 4 retries).
- **Wait before retry *n*:** `base × 2^(n−1)` with **base 1 s** (1, 2, 4, 8 s), plus a random jitter, and never more than the **cap of 60 s**. That is ~15 s of waiting before a URL is given up.
- **`Retry-After`:** if a response carries it, its value is used instead of the computed wait, still limited by the cap.

### After the last attempt

- The URL is **recorded as failed** in the run log and the run continues. No file is written for it, so the next run retries it automatically (ADR 0004 cache check).
- **Circuit breaker:** after **10 consecutive URLs that fail with transient errors**, the run stops. Several failures in a row point to the source or the network, not to one URL. Permanent errors (`404`, other `4xx`) are about one URL, so they do not count towards the breaker.

### Timeouts

- **Connect timeout: 5 s**, how long to wait for the server to accept the connection.
- **Read timeout: 30 s**, how long to wait for the data, since responses can be hundreds of KB.
- Every request has both. Without a timeout, a request can hang forever and the run with it.

### Client identity

- Every request sends a `User-Agent` that names the project, e.g. `pokedex-platform/0.1 (learning project)`.
- It contains **no personal data** (no name, no email).

### Implementation

- **An own retry loop** in a module in `pokedex/ingestion/`. The decision of whether to retry and how long to wait is pure logic, separate from the HTTP call (ADR 0002, functional core).
- The **wait function is injected**, so tests replace it and run instantly.
- All values above (interval, base, cap, attempts, breaker threshold, timeouts, User-Agent) live in **one configuration object**, not scattered through the code.
- The client reports, per run: requests made, retries, URLs failed and their status codes. These feed the run log.
- Tests use recorded fixtures and fake responses. They never call PokeAPI.

## Consequences

- **Positive:**
  - The load is polite by default, and the pace can be slowed by changing one value.
  - A transient failure costs a few seconds; a permanent one costs one request.
  - Interrupted or partly failed runs heal themselves on the next run, through the landing zone cache.
  - The retry logic is unit-tested without network or real waits.
- **Negative:**
  - The first load takes ~35 minutes.
  - The retry loop is project code to maintain, instead of a library.
  - Retries and jitter make a run's duration less predictable.
- **If it goes wrong:**
  - If the source starts answering `429` often, raise the minimum interval. No code change is needed.
  - If the circuit breaker trips, the run stops with the files received so far. Re-running later continues from them.
  - If the own loop proves buggy or hard to maintain, it can be replaced by `urllib3.Retry` or `tenacity` with a new ADR. The configuration values stay the same.
