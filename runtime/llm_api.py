"""A real LLMBackend that talks to an OpenAI-compatible chat endpoint
(KoboldCpp, llama.cpp server, vLLM, LM Studio, ...).

This is the "later task" from ``SETUP.md``: it implements the ``LLMBackend``
interface so the org pipeline can run against a live model. ``make_backend``
selects the backend from the environment (``.env``): ``LLM_BACKEND=stub``
(default) -> the offline ``StubBackend``; ``LLM_BACKEND=api`` -> ``OpenAIBackend``
built from ``LLM_MODEL`` / ``LLM_BASE_URL`` / ``LLM_API_KEY``.

Structured output uses **tool calls** by default (``LLM_STRUCTURED=tools``):
the role's output schema is offered as a single forced tool
(``submit_output``), so the model must return the shared envelope as the
tool's JSON arguments. This is the path that needs the server's tool-call
support (e.g. KoboldCpp's ``--jinja --jinjatools`` flags, as started by
``run_org.bat``). ``LLM_STRUCTURED=json`` keeps the legacy
``response_format: json_object`` request for servers without tool support.

``httpx`` is imported lazily inside ``invoke`` so the stub path (and the
offline test suite) needs no network dependency installed.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from roles.base import validate_envelope
from runtime.llm import LLMBackend, Reasoning, StubBackend


def _role_label(role) -> str:
    """The role's full label for the live feed / recordings: id (always),
    sub_architype (if set), (personality) (if set), department (if set) —
    empty parts are skipped, joined with ' · '. The model name is
    deliberately NOT part of the label (every role shares the same backbone,
    so it carries no useful info)."""
    parts = [role.id]
    if getattr(role, "sub_architype", ""):
        parts.append(role.sub_architype)
    if getattr(role, "personality", ""):
        parts.append(f"({role.personality})")
    if getattr(role, "department", ""):
        parts.append(role.department)
    return " · ".join(parts)

# The single tool the model must call to submit its structured output.
TOOL_NAME = "submit_output"
TOOL_DESCRIPTION = (
    "Submit your structured output for this task. Call this tool exactly "
    "once; its arguments are your complete output and must match your "
    "role's output schema. Do not emit placeholder, dummy, or partial "
    "calls: your first call must be your complete final answer. Do not "
    "answer in plain prose or text: this tool call is the ONLY acceptable "
    "output — never a free-form sentence or a 'Closed: ...' summary."
)

# The known nested keys that must be JSON objects (dicts) — the Phase-2/3/4
# structured outputs the pipeline reads. A wrong type (e.g. a free-form string)
# is logged (not rejected) so future free-forms are visible in tool_calls.jsonl.
_NESTED_OBJECT_KEYS = ("mission_draft", "decomposition", "org_recommendation")


def _tool_call_problem(tc: Any) -> str:
    """return a reason if a `tool_call` is malformed (not a
    dict, missing `name`, or `args` not parseable), else '' (well-formed)."""
    if not isinstance(tc, dict):
        return f"tool_call is not a dict ({type(tc).__name__})"
    if not tc.get("name"):
        return "tool_call is missing `name`"
    args = tc.get("args")
    if args is None or isinstance(args, dict):
        return ""  # no args, or a structured dict — well-formed
    if isinstance(args, str):
        try:
            json.loads(args)
            return ""  # a JSON string — parseable
        except json.JSONDecodeError:
            return f"tool_call `args` not parseable: {args[:100]!r}"
    return f"tool_call `args` not parseable ({type(args).__name__})"


def validate_and_quarantine(role, out: Any) -> Tuple[Dict[str, Any], List[str]]:
    """envelope-validate an LLM output and quarantine a
    malformed `tool_call`. Returns ``(output, events)`` where ``output`` is the
    (possibly safe-fallback) envelope and ``events`` is a list of visible log
    lines (the caller prints them + records them in the history log). Never
    raises on a malformed shape — a visible note + a safe fallback, not a crash.
    """
    events: List[str] = []
    role_id = getattr(role, "id", "")
    # `validate_envelope` validates the required keys (`summary` + `confidence`)
    # + type-checks present keys; a missing optional key is not a problem.
    problems = validate_envelope(out)
    if problems:
        events.append(f"[llm] invalid envelope from {role_id}: "
                      f"{'; '.join(problems)}")
        # A safe fallback (a valid envelope + an `error` marker) — never a crash.
        return {"summary": "", "findings": [], "recommendation": "",
                "confidence": 0.0, "error": "invalid_envelope"}, events
    if isinstance(out, dict) and "tool_call" in out:
        reason = _tool_call_problem(out["tool_call"])
        if reason:
            events.append(f"[llm] quarantined malformed tool_call from "
                          f"{role_id}: {reason}")
            out["tool_call"] = None  # drop it — never propagate the bad call
    return out, events

# json.JSONDecodeError.msg prefixes that mean the input ENDED mid-value (a
# truncation) rather than a complete-but-broken shape. A cut-off JSON fails
# with one of these; a balanced (even if malformed) shape fails with a
# different message or parses.
_TRUNCATION_ERR_PREFIXES = (
    "Unterminated string",
    "Expecting value",
    "Expecting ',' delimiter",
    "Expecting property name enclosed in double quotes",
)


class OpenAIOutputError(RuntimeError):
    """The model's reply could not be parsed into the shared output envelope
    (no usable tool call and no JSON content) — a visible failure state,
    never silent.

    ``truncated`` is True when the failure is a *truncation* (the stream ended
    mid-JSON: the generation budget was exhausted, or the parse failure is
    truncation-shaped on unbalanced JSON) rather than a malformed shape the
    model chose. Truncations are transient — the bounded retry loop in
    ``invoke`` retries them (a fresh attempt may think shorter and fit);
    malformed shapes are not (the envelope-validation layer above handles
    those)."""

    def __init__(self, message: str, truncated: bool = False):
        super().__init__(message)
        self.truncated = truncated


class OpenAIBackend(LLMBackend):
    """Calls ``{base_url}/chat/completions`` and parses the structured reply.

    The assembled ``context`` (role mandate + objective + memory + prior
    conversation) is sent as the user message. Structured output is requested
    via a **forced tool call** (``structured="tools"``, default): the role's
    ``output_schema`` is offered as the ``submit_output`` tool and the model
    must call it, so the envelope arrives as the tool's JSON arguments. With
    ``structured="json"`` it falls back to the legacy
    ``response_format: json_object`` request. If a server ignores the tool
    and returns plain content, a JSON content reply is still accepted (a
    visible fallback); anything else raises ``OpenAIOutputError``.
    """

    def __init__(self, model: str, base_url: str, api_key: str = "",
                 structured: str = "tools", max_tokens: int = 8192,
                 idle_timeout: float = 180.0, max_retries: int = 3):
        self.model = model
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key or "not-needed"
        self.structured = (structured or "tools").strip().lower()
        # Generation budget for the model's reply. Must be large enough for
        # the model's chain-of-thought **plus** the submit_output tool call —
        # a too-small cap truncates the tool call's JSON mid-string (an
        # "Unterminated string" parse error). KoboldCpp's server-side default
        # is 2048, which is too small for a thinking model; 8192 is safe.
        self.max_tokens = int(max_tokens or 8192)
        # Progress-based idle timeout (seconds): the max time to wait for the
        # NEXT streamed chunk. A thinking model keeps emitting chunks
        # (progress), so a long think never trips this; a hung model emits no
        # chunks, so it trips after idle_timeout. This is the primary timeout
        # bound (replacing the old flat wall-clock, which false-timed-out
        # long-but-active thinks).
        self.idle_timeout = float(idle_timeout or 180.0)
        # Bounded retries on a timeout (a Read/Connect/Pool timeout) AND on a
        # truncated output (the stream ended mid-JSON: the generation budget
        # was exhausted): the whole streaming request is retried from the
        # start — the model's partial generation is lost (a stateless HTTP
        # request), so a resume is impossible. `max_retries` is the number of
        # retries AFTER the first attempt (default 3 -> up to 4 total
        # attempts), with a short backoff between attempts; timeouts and
        # truncations share the attempt budget. A parse error that is a
        # malformed shape the model chose (not a truncation), or a non-timeout
        # transport error, is never retried.
        try:
            self.max_retries = int(max_retries)
        except (TypeError, ValueError):
            self.max_retries = 3
        self.max_retries = max(0, self.max_retries)
        # Optional per-call stats callback (observability): called with
        # ``{ts, role, mode, outcome, error, latency}`` after every invoke.
        # The pipeline wires it to ``history/tool_calls.jsonl``; it must
        # never break a call (exceptions are swallowed).
        self.on_call: Optional[Callable[[Dict[str, Any]], None]] = None
        # Forward each streamed chunk (the dashboard's live "model stream"
        # window): (stream_id, role_id, model, kind, text, label, reasoning).
        # `label` is the role's full label (id · sub_architype · (personality)
        # · department); `reasoning` is the level actually used (HIGH/MEDIUM/
        # LOW). The model name is recorded but not rendered (all roles share
        # the same backbone).
        self.on_stream: Optional[Callable[[str, str, str, str, str, str, str], None]] = None
        # The phase of the in-flight invoke (set by invoke, read by _report):
        # the backend is driven sequentially, so this is safe. Carried to the
        # tool_calls row so the dashboard can segment calls by phase (A0).
        self._current_phase: Optional[int] = None
        # The id of the in-flight invoke's stream (set by invoke, read
        # by _report): carried to the tool-call stat so the stream
        # aggregator can correlate the buffered chunks to the finished
        # invoke (Rec 6: ONE bounded stream record per invoke).
        self._current_stream_id: Optional[str] = None

    # --- request building ---------------------------------------------------

    def _tool_for(self, role) -> Dict[str, Any]:
        """The role's output schema offered as a single function tool."""
        schema = getattr(role, "output_schema", None)
        if not isinstance(schema, dict):
            schema = {}
        if schema.get("type") != "object":
            schema = dict(schema, type="object")
        return {
            "type": "function",
            "function": {
                "name": TOOL_NAME,
                "description": TOOL_DESCRIPTION,
                "parameters": schema,
            },
        }

    def _thinking_directive(
        self, reasoning: Reasoning,
    ) -> Tuple[str, Dict[str, Any]]:
        """The (system-directive, payload-extra) that steers the model's
        thinking level for a call. Complex work (HIGH) thinks fully (no
        directive); routine work (LOW) is told to answer directly with no
        extended chain-of-thought — the model's thinking is what consumes the
        generation budget and truncates the submit_output JSON, so capping it
        on the bulk of dispatch work shrinks truncation risk at the source.

        - system-directive: appended to the system message (a natural-language
          instruction that works across models).
        - payload-extra: merged into the request body. For LOW this is
          ``{"chat_template_kwargs": {"enable_thinking": False}}`` — the
          chat-template switch that actually suppresses the chain-of-thought.

        **Why not a ``/no_think`` marker.** This code used to append the Qwen3
        ``/no_think`` token to the *user message*, assuming the chat template
        honoured it. It does not, on Qwen4-35B-A3B (defect D14). Probed against
        the live server on 2026-12-07: the marker was inert appended to the
        user message, prepended to it, and placed in the system message —
        ``reasoning_content`` arrived either way, and the model even reasoned
        *about* the marker. The chat-template switch below was verified in the
        same session to work in the repo's real payload shape (tools mode +
        ``stream=True``): ``reasoning_content`` disappears, the forced
        ``submit_output`` call still lands with well-formed arguments, and an
        unknown key inside ``chat_template_kwargs`` is ignored — so the field
        is genuinely read, not silently dropped.
        """
        if reasoning is Reasoning.HIGH:
            return "", {}
        if reasoning is Reasoning.MEDIUM:
            return (" Keep your reasoning brief and focused; do not over-think "
                    "routine details."), {}
        # LOW: answer directly, no extended chain-of-thought.
        return (" Answer directly and concisely. Do NOT produce an extended "
                "chain-of-thought or reasoning preamble — go straight to the "
                "structured output."), {"chat_template_kwargs": {
                    "enable_thinking": False}}

    def _payload(self, role, context: str,
                 reasoning: Reasoning = Reasoning.LOW) -> Dict[str, Any]:
        directive, thinking_extra = self._thinking_directive(reasoning)
        if self.structured == "json":
            system = ("You are one agent in a simulated company. "
                      "Always reply with a single JSON object that "
                      "matches your role's output schema." + directive)
            payload = {
                "model": self.model,
                "max_tokens": self.max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": context},
                ],
            }
            payload.update(thinking_extra)
            return payload
        system = ("You are one agent in a simulated company. "
                  "Submit your structured output by calling the "
                  f"{TOOL_NAME} tool exactly once; its arguments "
                  "are your complete output and must match your "
                  "role's output schema. Do NOT emit placeholder, "
                  "dummy, or partial tool calls: your FIRST "
                  f"{TOOL_NAME} call must be your complete final "
                  "answer (a single JSON object). Do NOT answer in "
                  "plain prose or text: the ONLY acceptable output "
                  f"is the {TOOL_NAME} tool call — never a "
                  "free-form sentence, a 'Closed: ...' summary, or "
                  "any reply that is not the tool call." + directive)
        return {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "tools": [self._tool_for(role)],
            "tool_choice": {"type": "function",
                            "function": {"name": TOOL_NAME}},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": context},
            ],
            **thinking_extra,
        }

    # --- reply parsing ------------------------------------------------------

    @staticmethod
    def _plausible_json_prefix(raw: str) -> bool:
        """True if raw begins like the model's ``submit_output`` JSON (an
        object whose first member is a string key: ``{"``). A *truncation* is
        a valid prefix of the model's well-formed output, so it always starts
        this way; a *malformed* shape the model wrote as garbage (``{not
        json``) does not. This is the discriminator that keeps the truncation
        heuristic from retrying genuine garbage."""
        return raw.lstrip().startswith('{"')

    @staticmethod
    def _unbalanced_json(raw: str) -> bool:
        """True if raw has unclosed structure (string-aware): more open than
        close braces, or an unterminated string at the end. A complete shape
        (even a malformed one, e.g. ``{"a": 1,}``) is balanced; a cut-off one
        is not. The scan is string-aware, so a summary full of ``{``/``}``
        cannot confuse it."""
        depth = 0
        in_str = False
        esc = False
        for ch in raw:
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
        return depth > 0 or in_str

    @classmethod
    def _is_truncation(cls, raw: str, finish_reason: str,
                       err: Optional[json.JSONDecodeError] = None) -> bool:
        """True when a parse failure is a *truncation* (the stream ended
        mid-output) rather than a malformed shape the model chose.

        - ``finish_reason == "length"`` is authoritative: the server cut the
          generation at the max_tokens budget, so anything that failed to
          parse is cut off.
        - Otherwise a heuristic: a truncation-shaped JSONDecodeError (the input
          ended mid-value) on a plausible JSON prefix (it began like the
          model's ``submit_output`` JSON) that is unbalanced (unclosed braces /
          an unterminated string). A complete-but-broken shape (balanced) or a
          garbage shape (not a plausible prefix) is NOT a truncation and is not
          retried."""
        if finish_reason == "length":
            return True
        if err is None:
            return False
        if not any(err.msg.startswith(p)
                   for p in _TRUNCATION_ERR_PREFIXES):
            return False
        if not cls._plausible_json_prefix(raw):
            return False  # garbage, not a cut-off of valid JSON
        return cls._unbalanced_json(raw)

    @staticmethod
    def _truncation_note(raw: str, finish_reason: str) -> str:
        """An empty string, or a `` (TRUNCATED: ...)`` diagnosis appended to
        the error message: WHY the output is truncated (``finish_reason=length``
        = the generation budget was exhausted; otherwise a truncation-shaped
        parse failure on unbalanced JSON) and how much accumulated (the
        model's chain-of-thought likely consumed most of the budget)."""
        if finish_reason == "length":
            why = "finish_reason=length — the generation budget was exhausted"
        else:
            why = "truncation-shaped parse failure on unbalanced JSON"
        return (f" (TRUNCATED: {why}; {len(raw)} chars accumulated — the "
                f"model's chain-of-thought likely consumed most of the "
                f"generation budget)")

    @staticmethod
    def _parse_json_documents(raw: str) -> List[Any]:
        """Parse a string that may hold MULTIPLE concatenated top-level JSON
        documents (a model quirk: two submit_output calls whose argument
        strings get merged — by the server, or by an index-blind accumulation
        into one "Extra data" string). Returns the list of parsed values.
        Raises the JSONDecodeError of the first document that fails to parse
        (a mid-value failure on a trailing document is a truncation signal —
        the caller classifies it)."""
        dec = json.JSONDecoder()
        values: List[Any] = []
        i = 0
        n = len(raw)
        while i < n:
            while i < n and raw[i] in " \t\r\n":
                i += 1
            if i >= n:
                break
            value, i = dec.raw_decode(raw, i)
            values.append(value)
        return values

    @classmethod
    def _parse_tool_args(cls, raw: str, finish_reason: str) -> Tuple[
            Optional[Any], Optional[OpenAIOutputError]]:
        """Parse a submit_output tool call's arguments string. Accepts a
        single JSON document OR multiple concatenated documents (the
        "Extra data" case — a model quirk: a placeholder call + the real one
        merged into one string); for multiple, the LAST top-level value wins
        (the model's final answer comes last). Returns ``(value, None)`` on
        success or ``(None, error)`` on failure — the error keeps the
        truncation flag so the bounded retry loop in ``invoke`` can act on
        it."""
        try:
            return json.loads(raw), None
        except json.JSONDecodeError:
            pass  # "Extra data" (or a single broken document) — try below
        try:
            values = cls._parse_json_documents(raw)
        except json.JSONDecodeError as e:
            truncated = cls._is_truncation(raw, finish_reason, e)
            note = (cls._truncation_note(raw, finish_reason)
                    if truncated else "")
            err = OpenAIOutputError(
                f"{TOOL_NAME} arguments are not valid JSON"
                f"{note}: {raw[:300]!r} ({e})",
                truncated=truncated,
            )
            err.__cause__ = e
            return None, err
        if not values:
            return None, OpenAIOutputError(
                f"{TOOL_NAME} arguments are empty: {raw[:300]!r}")
        return values[-1], None

    @staticmethod
    def _parse(data: Dict[str, Any], finish_reason: str = "") -> Tuple[Dict[str, Any], str]:
        """Extract the shared output envelope from a chat completion reply.

        Returns ``(envelope, outcome)`` where outcome is ``"tool_call"``,
        ``"content_fallback"``, or ``"prose_recovered"``. Preferred: the
        ``submit_output`` tool call's JSON arguments. A model can call the forced
        tool TWICE in one reply — a placeholder / dummy call followed by the real
        one (a quirk observed on Qwen3 via KoboldCpp jinja tools, retained as
        defensive handling) — so the **last** parseable ``submit_output`` envelope
        wins (the model's
        final answer comes last); if none parses, the first parse failure is
        raised (visible, never silent) — flagged ``truncated=True`` when the
        failure is a truncation (the stream ended mid-JSON: ``finish_reason``
        is ``"length"`` or the parse is truncation-shaped on a plausible,
        unbalanced JSON prefix), which the bounded retry loop in ``invoke``
        treats as transient. Fallback: plain JSON ``content`` (a server that
        ignored the tool), or a call the model wrote as **text** inside
        ``content`` (a fenced JSON block or an embedded JSON object, via
        ``_recover_tool_call``). If the model ignored the tool AND the content
        is **pure prose** (no JSON at all) — a truncation-shaped prefix still
        raises (retried) — a valid envelope is **recovered** (the prose as the
        bounded ``summary``, ``confidence`` 0.0, an ``error`` marker) and the
        outcome is ``"prose_recovered"`` (a visible note + a safe fallback,
        never a crash).
        """
        message = data["choices"][0]["message"]
        last_envelope: Optional[Dict[str, Any]] = None
        first_err: Optional[OpenAIOutputError] = None
        for tc in message.get("tool_calls") or []:
            fn = (tc or {}).get("function") or {}
            if fn.get("name", TOOL_NAME) != TOOL_NAME:
                continue
            raw = fn.get("arguments", "")
            if isinstance(raw, dict):
                last_envelope = raw
                continue
            if not (isinstance(raw, str) and raw.strip()):
                continue
            out, err = OpenAIBackend._parse_tool_args(raw, finish_reason)
            if err is not None:
                if first_err is None:
                    first_err = err
                continue  # a LATER tool call may still parse
            if not isinstance(out, dict):
                if first_err is None:
                    first_err = OpenAIOutputError(
                        f"{TOOL_NAME} arguments are not a JSON object: "
                        f"{raw[:300]!r}")
                continue
            last_envelope = out
        if last_envelope is not None:
            return last_envelope, "tool_call"
        content = message.get("content") or ""
        content_err: Optional[json.JSONDecodeError] = None
        if content.strip():
            try:
                out = json.loads(content)
                if isinstance(out, dict):
                    return out, "content_fallback"
            except json.JSONDecodeError as e:
                content_err = e  # a truncation-shaped failure on the content
            recovered = OpenAIBackend._recover_tool_call(content)
            if recovered is not None:
                return recovered, "content_fallback"
        if first_err is not None:
            # A tool call WAS present but none of them parsed — raise the
            # first parse failure (it carries the truncation flag for the
            # retry loop), not the "no tool call" error.
            raise first_err
        truncated = OpenAIBackend._is_truncation(content, finish_reason,
                                                 content_err)
        if truncated:
            # A truncation (the stream ended mid-JSON): raise so the bounded
            # retry loop in invoke retries (existing behavior — a truncation
            # is transient, unlike a malformed shape).
            note = OpenAIBackend._truncation_note(content, finish_reason)
            raise OpenAIOutputError(
                f"reply has no {TOOL_NAME} tool call and no JSON object "
                f"content{note}: {content[:300]!r}"
            , truncated=True)
        # Not a truncation: the model did not honor the forced submit_output
        # contract (no tool call, no JSON) — it answered in pure prose (or
        # returned nothing). Recover a valid envelope so the run does not
        # crash (a visible note + a safe fallback, never a crash — the
        # codebase's pattern): the prose becomes the `summary` (bounded; empty
        # if there was no prose) and the confidence is 0.0 + an `error` marker
        # (exactly the safe-fallback shape validate_and_quarantine uses for an
        # invalid envelope). The visible note + the audit-trail record are
        # logged from invoke (which has the role); the outcome
        # `prose_recovered` signals it.
        return {
            "summary": " ".join(content.split())[:600] if content.strip()
                      else "",
            "confidence": 0.0,
            "error": "prose_not_tool_call",
        }, "prose_recovered"

    @staticmethod
    def _recover_tool_call(content: str) -> Optional[Dict[str, Any]]:
        """Recover a ``submit_output`` call the model wrote as **text** inside
        ``content``.

        A server without tool-call support (or a model that ignored the forced
        tool) can emit the call in the reply body as text. Handle the common
        text shapes:

        - a fenced JSON block containing the call's arguments (the whole
          block, or the call's ``arguments`` member if present);
        - a bare JSON object embedded in the text (the first brace-delimited
          span that parses as an object).

        Returns the parsed envelope dict, or ``None`` if no shape recovers.
        """
        candidates: list = []
        # Fenced blocks: ```json ... ``` (or any ``` ... ``` fence). A model
        # quirk can fence TWO blocks (a placeholder + the real one) — try
        # them LAST-FIRST (the model's final answer comes last).
        fenced: list = []
        for m in re.finditer(r"```[a-zA-Z0-9_-]*[ \t]*\n(.*?)```",
                             content, re.DOTALL):
            block = m.group(1).strip()
            if block:
                fenced.append(block)
        candidates.extend(reversed(fenced))
        # All top-level brace-delimited spans in the raw text (covers a bare
        # JSON object surrounded by prose; the scanner is string-aware so
        # braces inside string values do not confuse it). A model quirk can
        # write TWO objects (a placeholder + the real one) — try them
        # LAST-FIRST (the model's final answer comes last).
        spans: list = []
        depth = 0
        in_str = False
        esc = False
        start = -1
        for i, ch in enumerate(content):
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                if depth == 0:
                    start = i
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0 and start != -1:
                    spans.append(content[start:i + 1])
                    start = -1
        candidates.extend(reversed(spans))
        for cand in candidates:
            try:
                out = json.loads(cand)
            except json.JSONDecodeError:
                continue
            if not isinstance(out, dict):
                continue
            # A tool-call wrapper: {"name": ..., "arguments": {...}}.
            if isinstance(out.get("arguments"), dict):
                return out["arguments"]
            return out
        return None

    def _report(self, role, outcome: str, t0: float, error: str = "",
             warning: str = "") -> None:
        if self.on_call is None:
            return
        try:
            self.on_call({
                "ts": time.time(),
                "role": getattr(role, "id", ""),
                "department": getattr(role, "department", ""),
                "phase": self._current_phase,
                "stream_id": self._current_stream_id,
                "mode": self.structured,
                "outcome": outcome,
                "error": error,
                # D4: a non-fatal warning (e.g. a wrong-typed nested key) is
                # logged in its own `warning` field — NOT the `error` field —
                # so a warning doesn't look like a failure in the audit trail.
                "warning": warning,
                "error_type": self._error_type(outcome, error),
                "latency": round(time.time() - t0, 3),
            })
        except Exception:
            pass  # observability must never break the pipeline

    def _error_type(self, outcome: str, error: str) -> Optional[str]:
        """Classify a failure (`timeout|truncation|parse|transport|quarantined|
        prose_recovered|other`) so the dashboard can segment failures without
        pattern-matching the free-form `error` string (A0). `None` on a
        successful call."""
        if outcome in ("tool_call", "content_fallback"):
            return None
        if outcome == "quarantined":
            return "quarantined"  # a dropped malformed tool_call
        if outcome == "prose_recovered":
            # the model answered in prose (no tool call, no JSON) — a valid
            # envelope was recovered; a distinct, non-fatal error type so the
            # dashboard can segment it from hard parse failures.
            return "prose_recovered"
        e = (error or "").lower()
        if "timeout" in e or "timed out" in e:
            return "timeout"
        if "truncat" in e:
            return "truncation"
        if ("malformed" in e or "parse" in e or "no tool call" in e
                or "no submit_output tool call" in e):
            return "parse"
        if ("connect" in e or "protocol" in e or "httpstatus" in e
                or "reset" in e or "httpx" in e):
            return "transport"
        return "other"

    def _emit_stream(self, stream_id: str, role, kind: str, text: str,
                     reasoning=None) -> None:
        """Forward one streamed chunk to the on_stream callback (the dashboard's
        live "model stream" window). The chunk carries the role's full label
        (id · sub_architype · (personality) · department) and the reasoning
        level actually used (HIGH/MEDIUM/LOW) — NOT the model name (every role
        shares the same backbone, so it carries no useful info). Exceptions are
        swallowed: observability must never break the pipeline (same guarantee
        as on_call)."""
        if self.on_stream is None:
            return
        try:
            self.on_stream(
                stream_id, role.id, self.model, kind, text,
                _role_label(role),
                reasoning.value.upper() if reasoning is not None else "LOW",
            )
        except Exception:
            pass  # observability must never break the pipeline

    def _nested_type_warnings(self, out: Dict[str, Any]) -> str:
        """Return a warning string if any known nested key arrived as the wrong
        type (e.g. a free-form string instead of a JSON object). Empty if all
        known nested keys are well-typed. Observability only — it never rejects
        a call (the pipeline's tolerant extractors degrade gracefully), but it
        makes a future free-form visible in ``tool_calls.jsonl``."""
        problems = []
        for key in _NESTED_OBJECT_KEYS:
            if key in out and not isinstance(out[key], dict):
                problems.append(f"{key}={type(out[key]).__name__}")
        return ("nested-type: " + ", ".join(problems)) if problems else ""

    def invoke(self, role, context: str,
               reasoning: Reasoning = Reasoning.LOW,
               timeout: Optional[float] = None,
               phase: Optional[int] = None) -> Dict[str, Any]:
        import httpx  # lazy: only the api path needs it
        # `reasoning` steers the model's thinking level (HIGH = full thinking,
        # LOW = answer directly with no extended chain-of-thought): the
        # complexity router routes routine work to LOW, capping the thinking
        # tokens that would otherwise consume the generation budget and
        # truncate the submit_output JSON. `timeout` (a per-invoke wall-clock
        # budget) is accepted for interface parity with the wrapper backends.
        # It is NOT enforced here: the progress-based idle timeout (the `read`
        # timeout) is the primary guard within the invoke, and a `TimeoutBackend`
        # wrapper (when present) enforces the overall per-invoke budget.
        t0 = time.time()
        self._current_phase = phase  # carried to the tool_calls row (A0)
        payload = self._payload(role, context, reasoning)
        payload["stream"] = True
        # Progress-based idle timeout: the `read` timeout is the max time to
        # wait for the NEXT chunk. A thinking model keeps emitting chunks
        # (progress), so it never trips this even over a long think; a hung
        # model emits no chunks, so it trips after idle_timeout seconds. This
        # replaces the old flat wall-clock (which false-timed-out long-but-
        # active thinks). We accumulate three buffers from the stream:
        # - reasoning_content: the model's chain-of-thought (streamed first);
        # - content: the plain reply (the content-fallback path);
        # - tool_calls args: the forced submit_output call (the tool path).
        import uuid
        stream_id = uuid.uuid4().hex[:8]
        self._current_stream_id = stream_id
        role_id = getattr(role, "id", "")
        # Bounded retries on a timeout AND on a truncated output: a
        # Read/Connect/Pool timeout means the request (or its stream) stalled;
        # a truncated output (finish_reason="length" / truncation-shaped parse
        # on a plausible, unbalanced JSON prefix) means the generation budget
        # was exhausted mid-JSON. In both cases the model's partial generation
        # is lost (a stateless HTTP request), so the only recovery is to retry
        # the whole request from the start. Up to `max_retries` retries AFTER
        # the first attempt (default 3 -> up to 4 total attempts), with a short
        # backoff; the two share the attempt budget. A malformed-shape parse
        # error or a non-timeout transport error is NOT retried.
        max_attempts = 1 + self.max_retries
        for attempt in range(1, max_attempts + 1):
            # D4: reset the attempt clock each retry so the reported latency is
            # PER-ATTEMPT (not cumulative across retries + backoff sleeps, which
            # was misleading — a 3rd-attempt success looked like it took the sum
            # of all three attempts plus the backoffs).
            t0 = time.time()
            reasoning_buf = ""
            content_buf = ""
            # Per tool-call index: a model quirk (observed on Qwen3 via
            # KoboldCpp jinja tools, retained as defensive handling) is to call
            # the forced tool TWICE in one
            # reply — a placeholder/dummy call followed by the real one. The
            # OpenAI streaming format identifies each tool call by `index`;
            # accumulate per-index so the calls stay DISTINCT (an index-blind
            # concatenation merged them into one "Extra data" string that
            # crashed the run).
            tool_args_by_index: Dict[int, str] = {}
            tool_name_by_index: Dict[int, str] = {}
            finish_reason = ""
            try:
                with httpx.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json=payload,
                    # the per-invoke `timeout` (threaded down from
                    # the TimeoutBackend) caps the httpx `read` timeout so the
                    # underlying HTTP call is bounded to the TimeoutBackend's
                    # bound (no long-lived zombie thread). If no per-invoke
                    # timeout is provided, keep the existing idle_timeout.
                    timeout=httpx.Timeout(
                        connect=10.0,
                        read=(self.idle_timeout if timeout is None
                              else min(self.idle_timeout, timeout)),
                        write=10.0, pool=10.0,
                    ),
                ) as resp:
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            obj = json.loads(data)
                        except json.JSONDecodeError:
                            continue  # skip a malformed chunk
                        choices = obj.get("choices") or []
                        if not choices:
                            continue
                        choice = choices[0]
                        fr = choice.get("finish_reason")
                        if fr:
                            finish_reason = fr  # the final chunk reports it
                        delta = choice.get("delta") or {}
                        rc = delta.get("reasoning_content") or ""
                        if rc:
                            reasoning_buf += rc
                            self._emit_stream(stream_id, role, "thinking", rc, reasoning)
                        cc = delta.get("content") or ""
                        if cc:
                            content_buf += cc
                            self._emit_stream(stream_id, role, "content", cc, reasoning)
                        for tc in delta.get("tool_calls") or []:
                            # The tool call's `index` (the OpenAI streaming
                            # format): a second submit_output call in the same
                            # reply streams as index 1, not a continuation of
                            # index 0.
                            try:
                                idx = int(tc.get("index", 0))
                            except (TypeError, ValueError):
                                idx = 0
                            fn = (tc or {}).get("function") or {}
                            if fn.get("name"):
                                tool_name_by_index[idx] = fn["name"]
                            ta = fn.get("arguments") or ""
                            if ta:
                                tool_args_by_index[idx] = (
                                    tool_args_by_index.get(idx, "") + ta)
                                self._emit_stream(stream_id, role,
                                                  "tool_call", ta, reasoning)
                # Reconstruct the non-streaming message shape and reuse _parse
                # (tool-call extraction, content fallback, text-shape
                # recovery). One entry per streamed tool-call index (in index
                # order) — multiple submit_output calls stay separate for
                # _parse to select from (the last parseable one wins).
                message = {"role": "assistant", "content": content_buf}
                tool_calls = [
                    {"function": {"name": tool_name_by_index.get(idx,
                                                                  TOOL_NAME),
                                  "arguments": tool_args_by_index[idx]}}
                    for idx in sorted(tool_args_by_index)
                ]
                if tool_calls:
                    message["tool_calls"] = tool_calls
                out, outcome = self._parse(
                    {"choices": [{"message": message}]}, finish_reason)
                # envelope-validate the output and
                # quarantine a malformed tool_call (a visible note + a safe
                # fallback / a dropped call — never a crash).
                out, events = validate_and_quarantine(role, out)
                # What the model SAID (its plain content text — NOT the
                # thinking, NOT the submit_output tool_call payload). Carried
                # under a private key so the MemoryBackend can fold it into
                # the role's memory: the [content] block the role's next
                # prompt sees (its own past utterances).
                if isinstance(out, dict) and content_buf.strip():
                    out["_content"] = content_buf.strip()
                for ev in events:
                    print(ev, file=sys.stderr)
                if any("invalid envelope" in ev for ev in events):
                    # An invalid envelope: record it as an error (not the
                    # standard success row) and return the safe fallback.
                    self._report(role, "error", t0, error="; ".join(events))
                    return out
                if outcome == "prose_recovered":
                    # Fix 1 + Fix 3: the model answered in pure prose (no
                    # submit_output tool call, no JSON) — it did not honor the
                    # forced tool contract. A valid envelope was recovered (the
                    # prose as the bounded `summary`, confidence 0.0 + an
                    # `error` marker). Log a visible note + record it in the
                    # audit trail as a distinct `prose_recovered` event, so the
                    # dashboard's errors chart can show the count of prose
                    # recoveries per run ("noisier than normal" is measurable).
                    print(
                        f"[llm] model emitted pure prose (no {TOOL_NAME} tool "
                        f"call, no JSON) from {role_id} — recovered a valid "
                        f"envelope (visible note, never silent).",
                        file=sys.stderr,
                    )
                    self._report(role, "prose_recovered", t0,
                                 error=(f"pure prose (no {TOOL_NAME} tool "
                                        f"call, no JSON) from {role_id}"))
                    return out
                if any("quarantined malformed tool_call" in ev for ev in events):
                    # A quarantined tool_call: record it in the audit trail
                    # (mirrors the existing `log_tool_call` wiring via on_call).
                    self._report(role, "quarantined", t0,
                                 error="; ".join(events))
                # Observability: log (not reject) a wrong-typed nested key
                # (e.g. a free-form string instead of a JSON object) so future
                # free-forms are visible in tool_calls.jsonl. D4: it goes in the
                # `warning` field (not `error`) — it's non-fatal. A model quirk
                # that called the forced tool TWICE (a placeholder + the real
                # one) is also logged as a `warning` (the call succeeded — the
                # parser used the last parseable call).
                n_submit = sum(
                    1 for tc in message.get("tool_calls") or []
                    if ((tc or {}).get("function") or {}).get(
                        "name", TOOL_NAME) == TOOL_NAME)
                multi_note = (f"multiple {TOOL_NAME} calls: {n_submit} — "
                              f"used the last" if n_submit > 1 else "")
                warn = " ".join(
                    w for w in (multi_note, self._nested_type_warnings(out))
                    if w)
                self._report(role, outcome, t0, warning=warn)
                return out
            except httpx.TimeoutException as e:
                # A timeout (an idle/connect/read timeout): transient. Retry the
                # whole request (bounded, with a short backoff), then re-raise.
                if attempt < max_attempts:
                    backoff = min(30.0, 5.0 * attempt)
                    self._report(role, "retry", t0,
                                 f"attempt {attempt}/{max_attempts} timed out "
                                 f"({type(e).__name__}); retrying in "
                                 f"{backoff:.0f}s")
                    time.sleep(backoff)
                    continue
                self._report(role, "error", t0,
                             f"LLM request timed out after {max_attempts} "
                             f"attempts (no response chunk for "
                             f"{self.idle_timeout}s on the last — the model "
                             f"may be hung) ({type(e).__name__}): {e}")
                raise
            except OpenAIOutputError as e:
                # A parse failure. If it is a *truncation* (the stream ended
                # mid-JSON: the generation budget was exhausted, or the parse
                # is truncation-shaped on a plausible, unbalanced JSON
                # prefix), it is transient — retry the whole request (bounded,
                # with a short backoff), sharing the attempt budget with
                # timeouts. A malformed shape the model chose is NOT retried here
                # (the phase modules contain a malformed reply at a higher
                # level — e.g. the headcount path's one corrective retry / pod
                # containment — so a second identical attempt is wasted).
                if e.truncated and attempt < max_attempts:
                    backoff = min(30.0, 5.0 * attempt)
                    self._report(role, "retry", t0,
                                 f"attempt {attempt}/{max_attempts} returned "
                                 f"truncated output (the generation budget "
                                 f"was exhausted mid-JSON); retrying in "
                                 f"{backoff:.0f}s")
                    time.sleep(backoff)
                    continue
                self._report(role, "error", t0, str(e))
                raise
            except httpx.HTTPError as e:
                # Another transport error (a connection reset, an HTTP status
                # error, ...): not a timeout, so not retried (a visible
                # failure state, never silent).
                self._report(role, "error", t0, str(e))
                raise
        # Unreachable: the loop either returns or raises on the final attempt.
        raise RuntimeError("unreachable: retry loop exited without a result")


def make_backend() -> LLMBackend:
    """Build the backend selected by the environment (``.env``).

    Returns a **raw** backend — no chain, no wrappers. The chain that a real
    run actually uses is assembled elsewhere:
    ``runtime/session.py::build_backend`` wraps this in
    ``Memory(Routing(Timeout(raw)))``, and ``Session.__init__`` then adds two
    more outer layers (``TimingBackend``, ``CheckpointBackend``). Full order,
    outermost to innermost:
    ``Checkpoint -> Timing -> Memory -> Routing -> Timeout -> raw``.

    Do not confuse this with ``build_backend``: this factory *selects* a
    backend from the environment; ``build_backend`` *wraps* one in the chain.

    ``LLM_BACKEND=stub`` (default) -> offline ``StubBackend``.
    ``LLM_BACKEND=api`` -> ``OpenAIBackend`` from ``LLM_MODEL`` /
    ``LLM_BASE_URL`` / ``LLM_API_KEY`` (structured-output mode from
    ``LLM_STRUCTURED``: ``tools`` (default) or ``json``; generation budget
    from ``LLM_MAX_TOKENS``: default ``8192``; idle timeout from
    ``LLM_IDLE_TIMEOUT_SECONDS``: default ``180``; bounded timeout retries
    from ``LLM_MAX_RETRIES``: default ``3``).
    """
    kind = os.getenv("LLM_BACKEND", "stub").strip().lower()
    if kind == "api":
        return OpenAIBackend(
            model=os.getenv("LLM_MODEL", ""),
            base_url=os.getenv("LLM_BASE_URL", ""),
            api_key=os.getenv("LLM_API_KEY", ""),
            structured=os.getenv("LLM_STRUCTURED", "tools"),
            max_tokens=os.getenv("LLM_MAX_TOKENS", "8192"),
            idle_timeout=os.getenv("LLM_IDLE_TIMEOUT_SECONDS", "180"),
            max_retries=os.getenv("LLM_MAX_RETRIES", "3"),
        )
    return StubBackend()
