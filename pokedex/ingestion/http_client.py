"""HTTP client for PokeAPI (ADR 0005).

The only module that talks to PokeAPI. It applies the request policy: pacing,
timeouts, User-Agent and retries. The retry decisions come from retry_policy.py;
this module only acts on them.

Everything that touches the outside world (the HTTP session, sleeping, the clock,
randomness) is passed in when the client is created, so tests replace it with
fakes and run instantly, without network.
"""

import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import requests

from pokedex.config import RequestPolicy
from pokedex.ingestion.retry_policy import backoff_delay, is_retryable, parse_retry_after


@dataclass
class FetchResult:
    """What happened when fetching one URL. fetch.py and the run log read it."""

    url: str
    ok: bool  # True only for a 200 with a readable JSON body
    status_code: int | None  # last HTTP status; None if there was never a response
    body: dict | None = None  # the parsed JSON, when ok
    headers: dict[str, str] = field(default_factory=dict)  # names in lowercase
    attempts: int = 0  # requests made for this URL (1 = no retries)
    error: str | None = None  # short reason when not ok, e.g. "status 404"

    @property
    def retries(self) -> int:
        return max(self.attempts - 1, 0)


class PokeApiClient:
    """Fetches PokeAPI URLs one at a time, following the request policy.

    A class, not a plain function, because the client must remember something
    between calls: when the last request started (for pacing).
    """

    def __init__(
        self,
        policy: RequestPolicy,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        rand: Callable[[], float] = random.random,
    ):
        self.policy = policy
        # A Session reuses the connection to the server between requests: faster,
        # and lighter for the server than opening a new connection every time.
        self.session = session if session is not None else requests.Session()
        self.sleep = sleep
        self.clock = clock
        self.rand = rand
        # Start time of the last request, or None before the first one.
        self._last_request_at: float | None = None

    def _send(self, url: str) -> requests.Response | None:
        """Make ONE request to `url`, with the policy's timeout and User-Agent.

        Returns the response, whatever its status code (200, 404, 503...).
        Returns None when there was no response at all: a timeout or a
        connection error. It never raises for those two.
        """
        try:
            return self.session.get(
                url,
                timeout=self.policy.timeout,
                headers={"User-Agent": self.policy.user_agent},
            )
        except (requests.Timeout, requests.ConnectionError):
            return None

    def _wait_for_pacing(self) -> None:
        """Wait, if needed, so two requests never start closer than
        policy.min_interval_s; then record now as the start of this request.
        """
        raise NotImplementedError  # TODO: step 2

    def get(self, url: str) -> FetchResult:
        """Fetch `url`, retrying transient errors as the policy says.

        Never raises for HTTP or network errors: every outcome, good or bad,
        comes back as a FetchResult.
        """
        raise NotImplementedError  # TODO: step 3
