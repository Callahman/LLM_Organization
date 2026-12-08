"""Offline tests for the real backend (runtime/llm_api.py).

``httpx`` is imported lazily inside ``invoke``, so a fake ``httpx`` module is
injected into ``sys.modules`` — no network and no real dependency needed.
"""

from __future__ import annotations

import json
import sys
import types

import pytest

from runtime.llm import Reasoning, StubBackend
from runtime.llm_api import (
    TOOL_NAME,
    OpenAIBackend,
    OpenAIOutputError,
    make_backend,
)


# --- fakes ------------------------------------------------------------------

def _role():
    return types.SimpleNamespace(
        id="leader",
        output_schema={
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "confidence": {"type": "number"},
            },
            "required": ["summary", "confidence"],
        },
    )


def _reply_to_sse_lines(reply):
    """Convert a non-streaming reply to SSE lines (one data chunk + [DONE]).

    The backend now reads a *streaming* response, so the fake reply (in the
    non-streaming ``message`` shape) is re-shaped into a single ``delta`` chunk
    enough to exercise the accumulation + _parse path without a real server.
    """
    choices = reply.get("choices") or []
    if choices:
        choice = dict(choices[0])
        if "message" in choice:
            choice["delta"] = choice.pop("message")
        reply = dict(reply, choices=[choice])
    return ["data: " + json.dumps(reply), "data: [DONE]"]


def _install_fake_httpx(monkeypatch, reply):
    """Inject a fake httpx module whose stream records the request and yields
    the reply as a single SSE chunk. Returns the recorded request."""
    seen = {}
    sse_lines = _reply_to_sse_lines(reply)

    def stream(method, url, headers=None, json=None, timeout=None):
        seen["method"] = method
        seen["url"] = url
        seen["headers"] = headers
        seen["payload"] = json
        seen["timeout"] = timeout
        resp = types.SimpleNamespace(
            raise_for_status=lambda: None,
            iter_lines=lambda: iter(sse_lines),
        )

        class _Ctx:
            def __enter__(self):
                return resp
            def __exit__(self, *a):
                return False
        return _Ctx()

    mod = types.ModuleType("httpx")
    mod.stream = stream
    mod.Timeout = lambda **kw: kw  # fake httpx.Timeout (invoke passes connect/read/...)
    mod.TimeoutException = type("TimeoutException", (Exception,), {})
    mod.HTTPError = type("HTTPError", (Exception,), {})
    monkeypatch.setitem(sys.modules, "httpx", mod)
    return seen


def _tool_reply(args: dict) -> dict:
    return {
        "choices": [
            {
                "message": {
                    "content": None,
                    "tool_calls": [
                        {
                            "function": {
                                "name": TOOL_NAME,
                                "arguments": json.dumps(args),
                            }
                        }
                    ],
                }
            }
        ]
    }


def _content_reply(content: str) -> dict:
    return {"choices": [{"message": {"content": content, "tool_calls": None}}]}


# --- request shape (tools mode, the default) --------------------------------

def test_tools_mode_sends_forced_tool(monkeypatch):
    seen = _install_fake_httpx(
        monkeypatch, _tool_reply({"summary": "s", "confidence": 0.9}))
    backend = OpenAIBackend(model="m", base_url="http://localhost:5001/v1")
    out = backend.invoke(_role(), "ctx")
    payload = seen["payload"]
    assert "response_format" not in payload
    assert payload["tools"][0]["type"] == "function"
    assert payload["tools"][0]["function"]["name"] == TOOL_NAME
    # the role's output schema is offered as the tool's parameters
    assert payload["tools"][0]["function"]["parameters"]["required"] == [
        "summary", "confidence"]
    assert payload["tool_choice"] == {
        "type": "function", "function": {"name": TOOL_NAME}}
    assert seen["url"] == "http://localhost:5001/v1/chat/completions"
    assert out == {"summary": "s", "confidence": 0.9}


def test_tools_mode_missing_schema_degrades_to_empty_object(monkeypatch):
    seen = _install_fake_httpx(monkeypatch, _tool_reply({}))
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    role = types.SimpleNamespace(id="leader")  # no output_schema attribute
    backend.invoke(role, "ctx")
    params = seen["payload"]["tools"][0]["function"]["parameters"]
    assert params == {"type": "object"}


# --- streaming (the rewrite) ---------------------------------------------------

def test_streaming_request_sends_stream_true(monkeypatch):
    seen = _install_fake_httpx(
        monkeypatch, _tool_reply({"summary": "s", "confidence": 0.9}))
    backend = OpenAIBackend(model="m", base_url="http://localhost:5001/v1")
    backend.invoke(_role(), "ctx")
    assert seen["payload"]["stream"] is True


def test_phase_threaded_to_tool_calls_row(monkeypatch):
    """A0: the phase (from the call site) is carried to the tool_calls row via
    the on_call callback (so the dashboard can segment calls by phase); the
    error_type is None on a successful call."""
    _install_fake_httpx(
        monkeypatch, _tool_reply({"summary": "s", "confidence": 0.9}))
    stats = []
    backend = OpenAIBackend(model="m", base_url="http://localhost:5001/v1")
    backend.on_call = stats.append
    backend.invoke(_role(), "ctx", phase=4)
    assert stats[0]["phase"] == 4
    assert stats[0]["error_type"] is None


def test_reasoning_streamed_before_tool_call_is_handled(monkeypatch):
    # The model streams reasoning_content (its chain-of-thought) first, then
    # the forced tool call. The rewrite must read the reasoning (to advance the
    # stream) and still assemble the tool call's arguments into the envelope.
    reply = {"choices": [{"message": {
        "content": None,
        "reasoning_content": "The user wants a summary; let me produce one.",
        "tool_calls": [
            {"function": {"name": TOOL_NAME,
                          "arguments": '{"summary": "s", "confidence": 0.7}'}}
        ],
    }}]}
    _install_fake_httpx(monkeypatch, reply)
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    out = backend.invoke(_role(), "ctx")
    assert out == {"summary": "s", "confidence": 0.7}


def test_on_stream_fires_per_chunk_for_each_kind(monkeypatch):
    # The model streams reasoning_content (thinking), content (reply), and
    # tool_calls (tool call). The on_stream callback must fire for each kind,
    # with (stream_id, role_id, model, kind, text) — the source for the
    # dashboard's live "model stream" window.
    reply = {"choices": [{"message": {
        "content": "plain reply",
        "reasoning_content": "The user wants a summary; let me produce one.",
        "tool_calls": [
            {"function": {"name": TOOL_NAME,
                          "arguments": '{"summary": "s", "confidence": 0.7}'}}
        ],
    }}]}
    _install_fake_httpx(monkeypatch, reply)
    backend = OpenAIBackend(model="qwen", base_url="http://x/v1")
    calls = []
    backend.on_stream = lambda sid, rid, model, kind, text, label, reasoning: \
        calls.append((sid, rid, model, kind, text, label, reasoning))
    backend.invoke(_role(), "ctx")
    kinds = [c[3] for c in calls]
    assert "thinking" in kinds
    assert "content" in kinds
    assert "tool_call" in kinds
    # each call has (stream_id, role_id, model, kind, text, label, reasoning)
    for sid, rid, model, kind, text, label, reasoning in calls:
        assert sid  # non-empty stream_id
        assert rid == "leader"  # the role's id
        assert model == "qwen"  # the model
        assert text  # non-empty text
        assert label  # the role's full label (id at minimum)
        assert reasoning in ("HIGH", "MEDIUM", "LOW")  # the level used


def test_role_label_composes_id_subarchitype_personality_department():
    # Change 3: the role's label = id (always) · sub_architype (if set) ·
    # (personality) (if set) · department (if set) — empty parts skipped. The
    # model name is NOT part of the label (all roles share the same backbone).
    from runtime.llm_api import _role_label
    head = types.SimpleNamespace(
        id="head_analytics", sub_architype="head_of_analytics",
        personality="Pragmatist", department="analytics")
    assert _role_label(head) == ("head_analytics · head_of_analytics · "
                                 "(Pragmatist) · analytics")
    # Empty parts are skipped (a bare IC with no sub_architype/personality).
    ic = types.SimpleNamespace(id="ic1", sub_architype="",
                               personality="", department="analytics")
    assert _role_label(ic) == "ic1 · analytics"


# --- bounded timeout retries ---------------------------------------------------

def _install_failing_httpx(monkeypatch, fail_times, reply):
    """Inject a fake httpx whose stream raises a ReadTimeout for the first
    `fail_times` attempts, then yields `reply` as a single SSE chunk. Returns a
    dict with the attempt count and the ReadTimeout class (for assertions)."""
    import time as _time
    monkeypatch.setattr(_time, "sleep", lambda s: None)  # no real backoff
    sse_lines = _reply_to_sse_lines(reply)
    mod = types.ModuleType("httpx")
    mod.Timeout = lambda **kw: kw
    mod.TimeoutException = type("TimeoutException", (Exception,), {})
    ReadTimeout = type("ReadTimeout", (mod.TimeoutException,), {})
    mod.HTTPError = type("HTTPError", (Exception,), {})
    calls = {"n": 0}

    def stream(method, url, headers=None, json=None, timeout=None):
        calls["n"] += 1
        if calls["n"] <= fail_times:
            raise ReadTimeout("simulated idle timeout")
        resp = types.SimpleNamespace(
            raise_for_status=lambda: None,
            iter_lines=lambda: iter(sse_lines),
        )

        class _Ctx:
            def __enter__(self):
                return resp
            def __exit__(self, *a):
                return False
        return _Ctx()

    mod.stream = stream
    monkeypatch.setitem(sys.modules, "httpx", mod)
    return {"calls": calls, "ReadTimeout": ReadTimeout}


def test_timeout_is_retried_then_succeeds(monkeypatch):
    # The first attempt times out (a ReadTimeout), the second succeeds. The
    # backend must retry the whole request (bounded) and return the reply.
    fake = _install_failing_httpx(
        monkeypatch, fail_times=1,
        reply=_tool_reply({"summary": "s", "confidence": 0.9}))
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    out = backend.invoke(_role(), "ctx")
    assert out == {"summary": "s", "confidence": 0.9}
    assert fake["calls"]["n"] == 2  # one timeout + one success


def test_timeout_exhausts_retries_then_raises(monkeypatch):
    # Every attempt times out. After max_retries retries (default 3 -> 4 total
    # attempts), the timeout is re-raised (a visible failure, never silent).
    fake = _install_failing_httpx(
        monkeypatch, fail_times=99,
        reply=_tool_reply({"summary": "s", "confidence": 0.9}))
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    with pytest.raises(fake["ReadTimeout"]):
        backend.invoke(_role(), "ctx")
    assert fake["calls"]["n"] == 4  # 1 + 3 retries


def test_timeout_retry_respects_max_retries_zero(monkeypatch):
    # max_retries=0 disables retries: a single timeout is raised immediately.
    fake = _install_failing_httpx(
        monkeypatch, fail_times=99,
        reply=_tool_reply({"summary": "s", "confidence": 0.9}))
    backend = OpenAIBackend(model="m", base_url="http://x/v1", max_retries=0)
    with pytest.raises(fake["ReadTimeout"]):
        backend.invoke(_role(), "ctx")
    assert fake["calls"]["n"] == 1  # no retries


# --- truncated output (the rewrite) --------------------------------------------

def _install_truncating_httpx(monkeypatch, trunc_times, good_reply,
                              finish_reason="length"):
    """Inject a fake httpx whose stream returns a TRUNCATED submit_output
    call (the JSON cut off mid-string, an unterminated string) for the first
    `trunc_times` attempts, then `good_reply`. The truncated reply's final
    chunk carries `finish_reason` (default "length"; pass "" to exercise the
    heuristic path where the server reports no finish_reason). Returns the
    attempt count."""
    import time as _time
    monkeypatch.setattr(_time, "sleep", lambda s: None)  # no real backoff
    mod = types.ModuleType("httpx")
    mod.Timeout = lambda **kw: kw
    mod.TimeoutException = type("TimeoutException", (Exception,), {})
    mod.HTTPError = type("HTTPError", (Exception,), {})
    calls = {"n": 0}

    def _sse_truncated():
        # A truncated submit_output call: the JSON is cut off mid-string
        # (unterminated), and the final chunk reports finish_reason.
        truncated_args = '{"summary": "Stood up the fleet'  # no closing quote
        chunks = [
            {"choices": [{"delta": {
                "tool_calls": [{"function": {"name": TOOL_NAME,
                                             "arguments": truncated_args}}]}}]},
        ]
        if finish_reason:
            chunks.append({"choices": [{"delta": {},
                                        "finish_reason": finish_reason}]})
        else:
            chunks.append({"choices": [{"delta": {}}]})
        lines = ["data: " + json.dumps(c) for c in chunks]
        lines.append("data: [DONE]")
        return lines

    def stream(method, url, headers=None, json=None, timeout=None):
        calls["n"] += 1
        lines = (_sse_truncated() if calls["n"] <= trunc_times
                 else _reply_to_sse_lines(good_reply))
        resp = types.SimpleNamespace(
            raise_for_status=lambda: None,
            iter_lines=lambda: iter(lines),
        )

        class _Ctx:
            def __enter__(self):
                return resp
            def __exit__(self, *a):
                return False
        return _Ctx()

    mod.stream = stream
    monkeypatch.setitem(sys.modules, "httpx", mod)
    return {"calls": calls}


def test_truncated_output_is_retried_then_succeeds(monkeypatch):
    # The first attempt returns a truncated submit_output call (the generation
    # budget was exhausted mid-JSON, finish_reason="length"); the second
    # succeeds. The backend must retry the whole request (bounded) and return
    # the good reply — a truncation is transient, unlike a malformed shape.
    fake = _install_truncating_httpx(
        monkeypatch, trunc_times=1,
        good_reply=_tool_reply({"summary": "s", "confidence": 0.9}))
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    out = backend.invoke(_role(), "ctx")
    assert out == {"summary": "s", "confidence": 0.9}
    assert fake["calls"]["n"] == 2  # one truncation + one success


def test_truncation_exhausts_retries_then_raises(monkeypatch):
    # Every attempt returns a truncated output. After max_retries retries
    # (default 3 -> 4 total attempts), the OpenAIOutputError is re-raised
    # (a visible failure, never silent) — and it is flagged truncated.
    fake = _install_truncating_httpx(
        monkeypatch, trunc_times=99,
        good_reply=_tool_reply({"summary": "s", "confidence": 0.9}))
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    with pytest.raises(OpenAIOutputError) as exc:
        backend.invoke(_role(), "ctx")
    assert fake["calls"]["n"] == 4  # 1 + 3 retries
    assert exc.value.truncated is True


def test_truncation_heuristic_without_finish_reason(monkeypatch):
    # A server that does NOT report finish_reason: a truncation is still
    # detected by the heuristic (a truncation-shaped parse failure on a
    # plausible, unbalanced JSON prefix) and retried.
    fake = _install_truncating_httpx(
        monkeypatch, trunc_times=1,
        good_reply=_tool_reply({"summary": "s", "confidence": 0.9}),
        finish_reason="")
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    out = backend.invoke(_role(), "ctx")
    assert out == {"summary": "s", "confidence": 0.9}
    assert fake["calls"]["n"] == 2


def test_malformed_shape_is_not_retried(monkeypatch):
    # A parse failure that is a *malformed shape* the model chose (garbage that
    # is not a plausible JSON prefix) is NOT a truncation and is NOT retried —
    # it is raised immediately and flagged truncated=False.
    reply = {"choices": [{"message": {
        "content": None,
        "tool_calls": [
            {"function": {"name": TOOL_NAME, "arguments": "{not json"}}],
    }}]}
    _install_fake_httpx(monkeypatch, reply)
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    with pytest.raises(OpenAIOutputError) as exc:
        backend.invoke(_role(), "ctx")
    assert exc.value.truncated is False


# --- reasoning level (thinking steering) ----------------------------------------

def test_low_reasoning_directs_no_thinking(monkeypatch):
    # LOW (routine work) steers the model to answer directly with no extended
    # chain-of-thought: the system message carries the directive and the
    # request carries the chat-template switch that actually suppresses the
    # thinking (the thinking is what eats the generation budget and truncates
    # the submit_output JSON).
    #
    # This used to assert a `/no_think` marker in the user message. That marker
    # is inert on Qwen4-35B-A3B (defect D14) — probed against the live server
    # on 2026-12-07 it was ignored in the user message (appended or prepended)
    # and in the system message. `chat_template_kwargs.enable_thinking=False`
    # was verified to work in the repo's real payload shape (tools mode +
    # stream=True): reasoning_content disappears and the forced submit_output
    # call still lands.
    seen = _install_fake_httpx(
        monkeypatch, _tool_reply({"summary": "s", "confidence": 0.9}))
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    backend.invoke(_role(), "ctx", reasoning=Reasoning.LOW)
    payload = seen["payload"]
    messages = payload["messages"]
    system = next(m for m in messages if m["role"] == "system")
    user = next(m for m in messages if m["role"] == "user")
    assert "chain-of-thought" in system["content"]  # the no-thinking directive
    # The chat-template switch is what suppresses thinking now.
    assert payload.get("chat_template_kwargs") == {"enable_thinking": False}
    # The inert marker is gone from the user message.
    assert "/no_think" not in user["content"]


def test_high_reasoning_thinks_fully(monkeypatch):
    # HIGH (complex work) thinks fully: no no-thinking directive and no
    # thinking-suppression switch (the model's chain-of-thought is wanted).
    seen = _install_fake_httpx(
        monkeypatch, _tool_reply({"summary": "s", "confidence": 0.9}))
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    backend.invoke(_role(), "ctx", reasoning=Reasoning.HIGH)
    payload = seen["payload"]
    messages = payload["messages"]
    system = next(m for m in messages if m["role"] == "system")
    user = next(m for m in messages if m["role"] == "user")
    assert "chain-of-thought" not in system["content"]
    assert "chat_template_kwargs" not in payload
    assert "/no_think" not in user["content"]


def test_medium_reasoning_keeps_thinking_on(monkeypatch):
    # MEDIUM asks for *brief* reasoning, not none: the directive is present but
    # the thinking-suppression switch is NOT sent (the model still thinks).
    seen = _install_fake_httpx(
        monkeypatch, _tool_reply({"summary": "s", "confidence": 0.9}))
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    backend.invoke(_role(), "ctx", reasoning=Reasoning.MEDIUM)
    payload = seen["payload"]
    system = next(m for m in payload["messages"] if m["role"] == "system")
    assert "brief" in system["content"]
    assert "chat_template_kwargs" not in payload


# --- legacy json mode ---------------------------------------------------------

def test_json_mode_keeps_legacy_request(monkeypatch):
    seen = _install_fake_httpx(
        monkeypatch,
        _content_reply('{"summary": "s", "confidence": 0.5}'))
    backend = OpenAIBackend(model="m", base_url="http://x/v1",
                            structured="json")
    out = backend.invoke(_role(), "ctx")
    payload = seen["payload"]
    assert payload["response_format"] == {"type": "json_object"}
    assert "tools" not in payload
    assert "tool_choice" not in payload
    assert out["summary"] == "s"


# --- reply parsing -------------------------------------------------------------

def test_tool_arguments_parsed(monkeypatch):
    _install_fake_httpx(
        monkeypatch,
        _tool_reply({"summary": "s", "findings": [], "confidence": 1.0}))
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    out = backend.invoke(_role(), "ctx")
    assert out["findings"] == []
    assert out["confidence"] == 1.0


def test_fallback_to_json_content_when_tool_ignored(monkeypatch):
    _install_fake_httpx(
        monkeypatch, _content_reply('{"summary": "s", "confidence": 0.2}'))
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    out = backend.invoke(_role(), "ctx")
    assert out["confidence"] == 0.2


def test_non_json_content_recovers_valid_envelope(monkeypatch):
    # Fix 1: the model answered in pure prose (no tool call, no JSON) — a
    # valid envelope is recovered (the prose as the bounded `summary`,
    # confidence 0.0 + an `error` marker) instead of a crash.
    _install_fake_httpx(monkeypatch, _content_reply("I cannot comply."))
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    out = backend.invoke(_role(), "ctx")
    assert out["summary"] == "I cannot comply."
    assert out["confidence"] == 0.0
    assert out["error"] == "prose_not_tool_call"


def test_malformed_tool_arguments_raise_visible(monkeypatch):
    reply = {"choices": [{"message": {
        "content": None,
        "tool_calls": [
            {"function": {"name": TOOL_NAME, "arguments": "{not json"}}],
    }}]}
    _install_fake_httpx(monkeypatch, reply)
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    with pytest.raises(OpenAIOutputError):
        backend.invoke(_role(), "ctx")


def test_no_tool_call_and_no_content_recovers_empty_envelope(monkeypatch):
    # Fix 1: no tool call and no content — an empty valid envelope is
    # recovered (empty `summary`, confidence 0.0 + an `error` marker) instead
    # of a crash.
    _install_fake_httpx(monkeypatch, _content_reply(""))
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    out = backend.invoke(_role(), "ctx")
    assert out["summary"] == ""
    assert out["confidence"] == 0.0
    assert out["error"] == "prose_not_tool_call"


def test_prose_recovery_is_reported(monkeypatch):
    # Fix 3: a prose recovery is recorded in the audit trail as a distinct
    # `prose_recovered` event (via on_call), with a distinct `error_type`, so
    # the dashboard's errors chart can show the count of prose recoveries per
    # run ("noisier than normal" is measurable).
    _install_fake_httpx(monkeypatch, _content_reply("Closed: the schema change."))
    rows = []
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    backend.on_call = rows.append
    out = backend.invoke(_role(), "ctx")
    assert out["error"] == "prose_not_tool_call"
    assert any(r.get("outcome") == "prose_recovered" for r in rows)
    assert any(r.get("error_type") == "prose_recovered" for r in rows)


# --- the Phase-4 failure: a placeholder tool call + the real one -----------------
# A model quirk (observed on Qwen3 via KoboldCpp jinja tools, retained as
# defensive handling) is to call the forced tool TWICE in one reply — a
# placeholder/dummy call followed by the real one. The
# two shapes it arrives in: (a) TWO tool calls with separate streaming `index`
# values, or (b) ONE tool call whose arguments string is TWO concatenated JSON
# documents (the "Extra data" case). The parser must return the LAST parseable
# envelope (the model's final answer) in both.


def _two_tool_reply(args_first: dict, args_second: dict) -> dict:
    """A reply with TWO submit_output tool calls (streaming `index` 0 and 1) —
    the placeholder-then-real pattern."""
    return {
        "choices": [
            {
                "message": {
                    "content": None,
                    "tool_calls": [
                        {
                            "index": 0,
                            "function": {
                                "name": TOOL_NAME,
                                "arguments": json.dumps(args_first),
                            },
                        },
                        {
                            "index": 1,
                            "function": {
                                "name": TOOL_NAME,
                                "arguments": json.dumps(args_second),
                            },
                        },
                    ],
                }
            }
        ]
    }


def test_multiple_tool_calls_last_wins(monkeypatch):
    """TWO submit_output tool calls in one reply (separate streaming `index`
    values): the accumulation must keep them DISTINCT (an index-blind
    concatenation merged them into one "Extra data" string that crashed the
    run) and the parser must return the LAST parseable envelope (the model's
    final answer), not the placeholder."""
    _install_fake_httpx(
        monkeypatch,
        _two_tool_reply(
            {"summary": "placeholder", "confidence": 0},
            {"summary": "Explore directory", "confidence": 0.5},
        ),
    )
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    out = backend.invoke(_role(), "ctx")
    assert out == {"summary": "Explore directory", "confidence": 0.5}


def test_concatenated_json_documents_last_wins(monkeypatch):
    """The EXACT crash shape from the Phase-4 failure: ONE submit_output tool
    call whose arguments string is TWO concatenated JSON documents (a
    placeholder + the real one merged — the "Extra data" case). The parser
    must recover and return the LAST object (the model's final answer)."""
    args = ('{"summary":"placeholder","confidence":0}'
            '{"summary":"Explore directory","confidence":0.5}')
    reply = {"choices": [{"message": {
        "content": None,
        "tool_calls": [
            {"function": {"name": TOOL_NAME, "arguments": args}},
        ],
    }}]}
    _install_fake_httpx(monkeypatch, reply)
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    out = backend.invoke(_role(), "ctx")
    assert out == {"summary": "Explore directory", "confidence": 0.5}


def test_concatenated_documents_truncated_second_is_truncation():
    """A complete first document + a TRUNCATED second document: the
    sequential parse dies mid-value on the trailing document — the error must
    be flagged truncated=True (the bounded retry loop treats it as
    transient)."""
    raw = ('{"summary":"placeholder","confidence":0}'
           '{"summary":"Explor')  # cut off mid-string
    value, err = OpenAIBackend._parse_tool_args(raw, "")
    assert value is None
    assert err is not None
    assert err.truncated is True


def test_recover_tool_call_prefers_last_object():
    """A model quirk can write TWO bare JSON objects in the content (a
    placeholder + the real one) — the text-shape recovery must prefer the
    LAST one (the model's final answer)."""
    content = ('placeholder {"summary": "placeholder", "confidence": 0} '
               'real {"summary": "done", "confidence": 0.7}')
    out = OpenAIBackend._recover_tool_call(content)
    assert out == {"summary": "done", "confidence": 0.7}


def test_system_prompt_warns_against_placeholder_calls(monkeypatch):
    """The system prompt (and the tool description) must forbid placeholder /
    dummy tool calls — the model quirk that triggered the Phase-4 failure."""
    seen = _install_fake_httpx(
        monkeypatch, _tool_reply({"summary": "s", "confidence": 0.9}))
    backend = OpenAIBackend(model="m", base_url="http://x/v1")
    backend.invoke(_role(), "ctx")
    system = seen["payload"]["messages"][0]["content"]
    assert "placeholder" in system
    tool_desc = seen["payload"]["tools"][0]["function"]["description"]
    assert "placeholder" in tool_desc


# --- make_backend env selection -------------------------------------------------

def test_make_backend_selects_api(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "api")
    monkeypatch.setenv("LLM_MODEL", "qwen")
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:5001/v1/")
    monkeypatch.setenv("LLM_STRUCTURED", "json")
    backend = make_backend()
    assert isinstance(backend, OpenAIBackend)
    assert backend.model == "qwen"
    assert backend.base_url == "http://localhost:5001/v1"  # trailing / stripped
    assert backend.structured == "json"


def test_make_backend_defaults_to_tools(monkeypatch):
    monkeypatch.setenv("LLM_BACKEND", "api")
    monkeypatch.setenv("LLM_MODEL", "qwen")
    monkeypatch.delenv("LLM_STRUCTURED", raising=False)
    assert make_backend().structured == "tools"


def test_make_backend_defaults_to_stub(monkeypatch):
    monkeypatch.delenv("LLM_BACKEND", raising=False)
    assert isinstance(make_backend(), StubBackend)
