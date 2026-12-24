"""Tests for pokedex.ingestion.http_client (ADR 0005).

These tests never touch the network. The client receives fakes instead of the
real session, sleep and clock:

- FakeSession returns prepared answers in order, and remembers every call.
- FakeTime replaces both the clock and sleep: sleeping moves its clock forward
  instantly and records how long was "slept".
"""

import pytest
import requests

from pokedex.config import RequestPolicy
from pokedex.ingestion.http_client import PokeApiClient

URL = "https://pokeapi.co/api/v2/pokemon/25/"


# --- Fakes (test helpers, not tests) -----------------------------------------


class FakeResponse:
    """Looks like a requests.Response for what the client uses."""

    def __init__(self, status_code, body=None, headers=None):
        self.status_code = status_code
        self._body = body
        self.headers = headers or {}

    def json(self):
        # Like requests: a body that is not JSON raises a ValueError.
        if self._body is None:
            raise ValueError("response body is not JSON")
        return self._body


class FakeSession:
    """Returns the prepared outcomes one by one, in order.

    An outcome is a FakeResponse, or an exception, which is raised instead,
    e.g. requests.Timeout() to simulate a timeout.
    """

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []  # one dict per call: url, timeout, headers

    def get(self, url, timeout=None, headers=None):
        self.calls.append({"url": url, "timeout": timeout, "headers": headers})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeTime:
    """A clock that only moves when someone sleeps."""

    def __init__(self):
        self.now = 0.0
        self.sleeps = []  # every wait, in seconds, in order

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def make_client(outcomes, policy=None):
    """A client wired to fakes. Returns (client, session, fake_time)."""
    session = FakeSession(outcomes)
    fake_time = FakeTime()
    client = PokeApiClient(
        policy or RequestPolicy(),
        session=session,
        sleep=fake_time.sleep,
        clock=fake_time.clock,
        rand=lambda: 0.0,  # no jitter: waits are exact
    )
    return client, session, fake_time


# --- Step 1: _send ------------------------------------------------------------


def test_send_returns_the_response_whatever_its_status():
    # Arrange: the server answers 404.
    client, session, _ = make_client([FakeResponse(404)])
    # Act
    response = client._send(URL)
    # Assert: a 404 is still a response; deciding what it means is not _send's job.
    assert response.status_code == 404


def test_send_returns_none_on_timeout():
    # Arrange: the fake session will raise a timeout instead of answering.
    client, _, _ = make_client([requests.Timeout()])
    # Act
    response = client._send(URL)
    # Assert
    assert response is None


def test_send_returns_none_on_connection_error():
    client, _, _ = make_client([requests.ConnectionError()])
    response = client._send(URL)
    assert response is None


def test_send_uses_the_policy_timeout():
    client, session, _ = make_client([FakeResponse(200, body={})])
    client._send(URL)
    # session.calls[0] is what the client passed in its first (and only) request.
    assert session.calls[0]["timeout"] == RequestPolicy().timeout


def test_send_identifies_itself_with_the_policy_user_agent():
    client, session, _ = make_client([FakeResponse(200, body={})])
    client._send(URL)
    assert session.calls[0]["headers"]["User-Agent"] == RequestPolicy().user_agent
