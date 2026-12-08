"""Unit tests for `runtime/guard.py` — the bounded-retry guard for the
operator-supplied user-approval callbacks (Story 3.3 coverage rebalance).

`guarded_call` retries a failing callback up to `max_attempts` times, writing a
visible `[session] user-approval call failed` note to stderr each time, and
raises `UserApprovalError` on final failure — never a silent crash. These tests
cover the happy path, argument pass-through, the retry-then-recover path, and
the final-failure path (including the empty-message edge case).
"""

import pytest

from runtime.guard import UserApprovalError, guarded_call


def test_guarded_call_returns_result_on_success():
    assert guarded_call(lambda: "ok") == "ok"


def test_guarded_call_passes_args_and_kwargs():
    def fn(a, b, *, c):
        return a + b + c

    assert guarded_call(fn, 1, 2, c=3) == 6


def test_guarded_call_retries_then_recovers():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 2:
            raise ValueError("transient")
        return "recovered"

    assert guarded_call(flaky, max_attempts=3) == "recovered"
    assert calls["n"] == 2  # one failure, then success on the retry


def test_guarded_call_raises_after_max_attempts():
    calls = {"n": 0}

    def always_fails():
        calls["n"] += 1
        raise ValueError("boom")

    with pytest.raises(UserApprovalError) as exc:
        guarded_call(always_fails, max_attempts=2)
    assert calls["n"] == 2  # exactly max_attempts tries, no more
    # the error is visible and carries the last failure reason
    assert "boom" in str(exc.value)


def test_guarded_call_falls_back_to_class_name_on_empty_message():
    def empty_error():
        raise RuntimeError()  # str(e) is empty -> the class name is used

    with pytest.raises(UserApprovalError) as exc:
        guarded_call(empty_error, max_attempts=1)
    assert "RuntimeError" in str(exc.value)