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


# --- backoff_delay ----------------------------------------------------------
# `rand=lambda: 0.0` is a tiny function that always returns 0, so the jitter adds
# nothing and the wait is exactly the exponential value. `lambda: 0.999` gives
# almost the maximum jitter.


@pytest.mark.parametrize(
    "failed_attempt, expected_seconds",
    [
        (1, 1.0),
        (2, 2.0),
        (3, 4.0),
        (4, 8.0),
    ],
)
def test_backoff_doubles_with_each_attempt(failed_attempt, expected_seconds):
    delay = backoff_delay(failed_attempt, POLICY, rand=lambda: 0.0)
    assert delay == expected_seconds


def test_jitter_adds_at_most_half_of_the_wait():
    delay = backoff_delay(3, POLICY, rand=lambda: 0.999)
    assert 4.0 < delay < 4.0 * (1 + POLICY.jitter_ratio)


def test_backoff_never_exceeds_the_cap():
    delay = backoff_delay(20, POLICY, rand=lambda: 0.999)
    assert delay == POLICY.backoff_cap_s


def test_retry_after_is_used_when_given():
    delay = backoff_delay(1, POLICY, retry_after=10.0)
    assert delay == 10.0


def test_retry_after_above_the_cap_is_capped():
    delay = backoff_delay(1, POLICY, retry_after=500.0)
    assert delay == POLICY.backoff_cap_s


def test_retry_after_gets_no_jitter():
    delay = backoff_delay(1, POLICY, retry_after=10.0, rand=lambda: 0.999)
    assert delay == 10.0


def test_backoff_uses_the_policy_base():
    policy = RequestPolicy(backoff_base_s=2.0)
    delay = backoff_delay(1, policy, rand=lambda: 0.0)
    assert delay == 2.0
