"""Tests for pokedex.ingestion.retry_policy (ADR 0005).

How a test works:
- pytest runs every function whose name starts with `test_`.
- Inside, `assert <condition>` checks one expectation. If it is False, the test fails
  and pytest shows both values.
- Each test follows three steps: Arrange (prepare inputs), Act (call the function),
  Assert (check the result).
"""

import pytest

from pokedex.config import RequestPolicy
from pokedex.ingestion.retry_policy import backoff_delay, is_retryable, parse_retry_after

# One policy for all tests, built here instead of using config.REQUEST_POLICY,
# so a change in the real config can't silently change what the tests check.
POLICY = RequestPolicy()


# --- Example 1: the simplest test -------------------------------------------


def test_404_is_not_retried():
    # Arrange: nothing to prepare beyond POLICY.
    # Act
    result = is_retryable(404, POLICY)
    # Assert
    assert result is False


# --- Example 2: one test, many inputs (parametrize) -------------------------
# pytest runs this function once per tuple in the list, and reports each one
# separately, e.g. test_transient_errors_are_retried[429].


@pytest.mark.parametrize("status_code", [429, 500, 502, 503, 504])
def test_transient_errors_are_retried(status_code):
    assert is_retryable(status_code, POLICY) is True


# --- Example 3: making randomness predictable -------------------------------
# `rand=lambda: 0.0` is a tiny function that always returns 0, so the jitter adds
# nothing and the wait is exactly the exponential value.


@pytest.mark.parametrize(
    "failed_attempt, expected_seconds",
    [
        (1, 1.0),
        (2, 2.0),
    ],
)
def test_backoff_doubles_with_each_attempt(failed_attempt, expected_seconds):
    delay = backoff_delay(failed_attempt, POLICY, rand=lambda: 0.0)
    assert delay == expected_seconds


# --- is_retryable ------------------------------------------------------------


def test_no_response_is_retried():
    result = is_retryable(None, POLICY)
    assert result is True


@pytest.mark.parametrize("status_code", [400, 403])
def test_permanent_errors_are_not_retried(status_code):
    assert is_retryable(status_code, POLICY) is False


def test_200_is_not_retried():
    assert is_retryable(200, POLICY) is False


# --- parse_retry_after -------------------------------------------------------


def test_retry_after_in_seconds_is_read_as_a_number():
    assert parse_retry_after("10") == 10.0


def test_zero_is_a_valid_retry_after():
    # Boundary test: negatives are rejected, so 0 sits right on the edge of the rule.
    assert parse_retry_after("0") == 0.0


def test_missing_retry_after_gives_none():
    assert parse_retry_after(None) is None


@pytest.mark.parametrize(
    "header",
    [
        "abc",  # text
        "-5",  # a number, but negative
        "Wed, 21 Oct 2026 07:28:00 GMT",  # an HTTP date, valid in HTTP but not read here
    ],
)
def test_unreadable_retry_after_gives_none(header):
    assert parse_retry_after(header) is None


# --- Your turn: backoff_delay ------------------------------------------------
# Write the tests below one by one. Run them after each one: a new test should
# fail first (red), then pass once the code is written (green).
#
# [ ] add attempts 3 and 4 (4 s and 8 s) to example 3
# [ ] with rand returning 0.999, attempt 3 waits more than 4 s but no more than
#     4 s + your maximum jitter
# [ ] attempt 20 waits exactly the cap (60 s), even with the maximum jitter
# [ ] retry_after=10 gives 10 s
# [ ] retry_after=500 gives the cap (60 s)
# [ ] a policy with backoff_base_s=2.0 gives 2 s on attempt 1
#     (hint: RequestPolicy(backoff_base_s=2.0))
