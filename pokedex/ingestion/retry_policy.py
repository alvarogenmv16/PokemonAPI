"""Retry decisions for PokeAPI requests (ADR 0005).

Pure logic: these functions only decide. They never make a request, sleep or read
the clock. The HTTP client (http_client.py) acts on what they return.
"""

import random
from collections.abc import Callable

from pokedex.config import RequestPolicy


def is_retryable(status_code: int | None, policy: RequestPolicy) -> bool:
    """Whether a failed request should be tried again.

    status_code: the HTTP status of the response, or None when there was no
        response at all (timeout or connection error).

    Returns True for transient errors (the policy's retryable codes, and None),
    False for everything else.
    """
    if status_code is None:
        return True
    if status_code in policy.retryable_status_codes:
        return True
    return False
    # return status_code is None or status_code in policy.retryable_status_codes


def parse_retry_after(header: str | None) -> float | None:
    """Read the Retry-After header as a number of seconds.

    Returns None when the header is missing or can't be read as seconds
    (text, a negative number, an HTTP date). It never raises.
    """
    if header is None:
        return None
    try:
        seconds = float(header)
    except ValueError:
        return None
    if seconds < 0:
        return None
    return seconds


def backoff_delay(
    failed_attempt: int,
    policy: RequestPolicy,
    retry_after: float | None = None,
    rand: Callable[[], float] = random.random,
) -> float:
    """Seconds to wait before the next attempt.

    failed_attempt: number of the attempt that just failed, starting at 1 for the
        first request. Before jitter, the wait is 1, 2, 4, 8 s with base 1 s.
    retry_after: seconds asked by the server (already parsed), if any. It wins over
        the computed wait.
    rand: returns a number in [0, 1). Injected so tests can make the jitter
        predictable; real runs use random.random.

    The result is never above policy.backoff_cap_s.
    """
    # Path A: the server said how long to wait. Use it as is (no jitter), capped.
    if retry_after is not None:
        return min(retry_after, policy.backoff_cap_s)

    # Path B: compute the wait. 1, 2, 4, 8 s with base 1 s...
    exponential = policy.backoff_base_s * 2 ** (failed_attempt - 1)
    # ...plus a random extra of up to jitter_ratio (50 %) of it...
    jitter = exponential * policy.jitter_ratio * rand()
    # ...and the cap last, so the jitter can't push the wait above it.
    return min(exponential + jitter, policy.backoff_cap_s)
