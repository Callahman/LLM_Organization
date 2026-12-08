"""The LLM backend interface + a deterministic offline stub.

The Organization is a company of LLM agents, but the outline does not pin a
model. This module defines a clean `LLMBackend` interface so that all
loop/budget/schema logic is testable **offline** with a deterministic
`StubBackend` (scripted per role), mirroring the prior design's
`--feed-file` offline iteration. A real backend (e.g. an API client) is a
later task and must implement the same interface.
"""

from __future__ import annotations

import json
import os
import random
import threading
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Dict, Iterable, List, Optional, Tuple

from runtime.context import RoleMemory, assemble_prompt
from runtime.atomic import atomic_write_json
from runtime import paths


class Reasoning(Enum):
    """The model's "thinking" level for a task. Complex tasks use thinking
    (HIGH); simple tasks run without it (LOW). MEDIUM is an intermediate
    effort for providers that support a gradient."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class LLMBackend(ABC):
    """A backend that turns a role + its assembled context into a structured
    output (validated against the role's output schema / envelope)."""

    @abstractmethod
    def invoke(self, role, context: str,
               reasoning: Reasoning = Reasoning.LOW,
               timeout: Optional[float] = None,
               phase: Optional[int] = None) -> Dict[str, Any]:
        """Given a role and its context/prompt, return the role's structured
        output (a dict containing the shared output envelope). `reasoning`
        selects the model's thinking level (complex -> on, simple -> off).
        `timeout` (optional) is a per-invoke wall-clock budget (seconds);
        `None` uses the backend's default."""
        raise NotImplementedError


class StubBackend(LLMBackend):
    """Deterministic, scripted backend for offline testing.

    Each role id maps to a **script**: a list of structured outputs. Each
    `invoke` for that role pops the next output (repeating the last once the
    script is exhausted). This lets tests drive multi-round loops (intake
    Q&A, pod deliberation, mission re-asks) without a live model.
    """

    def __init__(self, scripts: Dict[str, List[Dict[str, Any]]] | None = None):
        self.scripts: Dict[str, List[Dict[str, Any]]] = scripts or {}
        self._cursor: Dict[str, int] = {}
        # audit of every (role_id, context) the backend saw
        self.calls: List[Tuple[str, str]] = []
        # the reasoning level requested for each invoke (for routing tests)
        self.reasoning_log: List[Reasoning] = []

    def set_script(self, role_id: str, outputs: List[Dict[str, Any]]) -> None:
        """Script a role's sequence of structured outputs."""
        self.scripts[role_id] = outputs
        self._cursor[role_id] = 0

    def _next(self, role_id: str) -> Dict[str, Any]:
        outputs = self.scripts.get(role_id, [])
        if not outputs:
            # No script: return a valid empty envelope (visible, not silent).
            return {
                "summary": "",
                "findings": [],
                "recommendation": "",
                "confidence": 0.0,
            }
        i = self._cursor.get(role_id, 0)
        idx = min(i, len(outputs) - 1)
        self._cursor[role_id] = i + 1
        return outputs[idx]

    def invoke(self, role, context: str,
               reasoning: Reasoning = Reasoning.LOW,
               timeout: Optional[float] = None,
               phase: Optional[int] = None) -> Dict[str, Any]:
        # `timeout` (a per-invoke wall-clock budget) is accepted for interface
        # parity with the real/wrapper backends but unused here: the StubBackend
        # is deterministic and makes no network calls.
        self.calls.append((role.id, context))
        self.reasoning_log.append(reasoning)
        return self._next(role.id)


class LLMTimeoutError(RuntimeError):
    """Raised when a backend invoke exceeds its timeout — a visible failure
    state, never silent."""


class TimeoutBackend(LLMBackend):
    """Wraps any `LLMBackend` and enforces a per-invoke timeout.

    The invoke runs in a daemon worker thread; if it does not finish within
    `timeout_seconds`, a `LLMTimeoutError` is raised (a visible failure state,
    never silent). The daemon thread does not block process exit. This is the
    portable way to bound a real backend call (no signal-based timeouts).
    """

    def __init__(self, inner: LLMBackend, timeout_seconds: float = 60.0):
        self.inner = inner
        self.timeout_seconds = timeout_seconds

    def invoke(self, role, context: str,
               reasoning: Reasoning = Reasoning.LOW,
               timeout: Optional[float] = None,
               phase: Optional[int] = None) -> Dict[str, Any]:
        box: Dict[str, Any] = {}
        # A per-invoke timeout override (e.g. a heavier Phase-4 IC work step
        # gets a larger budget than the default). `None` uses the default.
        effective = self.timeout_seconds if timeout is None else timeout

        def worker() -> None:
            try:
                # thread the effective timeout down to the inner
                # backend so the underlying HTTP call (httpx `read` timeout) is
                # bounded to the TimeoutBackend's bound (no long-lived zombie
                # thread). The inner backend (RoutingBackend -> OpenAIBackend)
                # caps the httpx `read` timeout at the per-invoke timeout.
                box["out"] = self.inner.invoke(role, context, reasoning,
                                              timeout=effective, phase=phase)
            except Exception as e:  # propagate the real error, not a timeout
                box["err"] = e

        t = threading.Thread(target=worker, daemon=True)
        t.start()
        t.join(effective)
        if t.is_alive():
            # the daemon thread will finish when the (now-
            # coordinated) httpx timeout trips. Add a visible note so the
            # operator knows the bound (the underlying call is bounded to the
            # TimeoutBackend's bound, not left as a long-lived zombie).
            import sys
            print(
                f"[llm] invoke for {role.id} timed out at {effective}s - "
                f"the underlying call is bounded to {effective}s",
                file=sys.stderr,
            )
            raise LLMTimeoutError(
                f"backend invoke for {role.id} exceeded {effective}s"
            )
        if "err" in box:
            raise box["err"]
        return box["out"]


# The [content] text a model said can be long (e.g. a full policy markdown);
# the role's memory is folded whole into its prompt, so a recorded utterance
# is bounded (whitespace-normalized, first N chars, deterministic).
_SAID_CAP = 600


def _bound_text(text: str, cap: int = _SAID_CAP) -> str:
    """A bounded, whitespace-normalized form of the model's [content] text
    (what it said) for the role's memory."""
    text = " ".join(text.split())
    return text if len(text) <= cap else text[:cap].rstrip() + "…"


class MemoryBackend(LLMBackend):
    """Wraps any `LLMBackend` and adds **per-role isolated memory**.

    Before the invoke, the role's `RoleMemory` is folded into its prompt (via
    `assemble_prompt`); after the invoke, the role's output is appended to its
    `RoleMemory` (bounded — it decays, oldest entries dropped first). Each
    role's memory is **isolated**: the other roles in the same conversation do
    NOT see it (a manager carries its past; the ICs beside it are blind to
    what it knows — so reasoning is emergent, not self-confirmation). Each
    role gets a slightly different memory bound (within `max_entries_range`)
    so roles don't all perform identically.

    `seed_cross_team(role_id, pod_id, decision, team)` additionally seeds a
    pod's decision into a member's memory as a cross-team `pod:<id>` entry
    (what `RoleMemory.cross_team` filters on) — a pod's decision carries
    into the members' later intra-team meetings.
    """

    def __init__(self, inner: LLMBackend,
                 max_entries_range: Tuple[int, int] = (5, 20)):
        self.inner = inner
        self.max_entries_range = max_entries_range
        self.role_memories: Dict[str, RoleMemory] = {}

    def _memory_for(self, role_id: str) -> RoleMemory:
        if role_id not in self.role_memories:
            lo, hi = self.max_entries_range
            # seed the RNG with the role id so the `max_entries`
            # bound is **stable per role across runs** (instead of re-randomized
            # when a disk file is absent). Each role still gets a slightly
            # different bound (within `max_entries_range`) so roles don't all
            # perform identically — but the same role id always gets the same
            # bound.
            max_entries = random.Random(role_id).randint(lo, hi)
            self.role_memories[role_id] = RoleMemory(max_entries=max_entries)
        return self.role_memories[role_id]

    def seed_cross_team(self, role_id: str, pod_id: str, decision: str,
                        team: str = "") -> None:
        """Seed a pod's decision into a member's memory as a **cross-team
        carry-over entry** — source `pod:<id>`, exactly what
        `RoleMemory.cross_team` filters on. This is the third carry-over
        path: a pod's decision carries into the members' later intra-team
        meetings. An empty decision is a no-op (never a visible silent
        entry)."""
        if not decision:
            return
        memory = self._memory_for(role_id)
        memory.add_summary(decision, source=f"pod:{pod_id}", team=team)

    def invoke(self, role, context: str,
               reasoning: Optional[Reasoning] = None,
               timeout: Optional[float] = None,
               phase: Optional[int] = None) -> Dict[str, Any]:
        # the default is `None`, NOT a hardcoded
        # `Reasoning.LOW` — a `None` is forwarded to the inner (RoutingBackend),
        # which then CLASSIFIES the level from the phase + role. A hardcoded
        # LOW would force every non-explicit invoke to the low level and bypass
        # the "complex -> thinking on" routing.
        memory = self._memory_for(role.id)
        # Before the invoke: fold the role's isolated memory into its prompt.
        full_prompt = assemble_prompt(role, context, memory=memory)
        # Call the inner backend. A per-invoke timeout override is threaded
        # through the chain (MemoryBackend -> RoutingBackend -> TimeoutBackend).
        # A raw backend like the StubBackend has no timeout concept (its invoke
        # has no `timeout` param), so fall back to a plain call on TypeError.
        try:
            result = self.inner.invoke(role, full_prompt, reasoning,
                                       timeout=timeout, phase=phase)
        except TypeError:
            result = self.inner.invoke(role, full_prompt, reasoning)
        # After the invoke: record the interaction (both sides) — what the
        # role was asked and what it produced. This is how a role remembers
        # ALL its past interactions (and, via save_state/load_state, across
        # runs). A manager accumulates conversations (summaries); an IC/dev
        # accumulates work artifacts — so the entry carries the summary and
        # any work artifact the role produced.
        team = getattr(role, "team", "")
        input_digest = " ".join(context.split())[:200]
        summary = str(result.get("summary", ""))
        work = result.get("work_path") or result.get("artifact") or ""
        # What the model SAID (its [content] text — not the thinking, not the
        # submit_output tool_call payload), carried by the OpenAIBackend under
        # a private key. Folded in (bounded) so the role's next prompt carries
        # its own past utterances.
        said = result.get("_content", "")
        interaction = f"asked: {input_digest} -> did: {summary}"
        if said:
            interaction += f" | said: {_bound_text(said)}"
        if work:
            interaction += f" (work: {work})"
        if interaction:
            memory.add_summary(interaction, source="intra-team", team=team)
        return result

    # --- Persistence (across runs) -----------------------------------------

    def save_state(self, directory: str = "state/role_memory",
                   active_role_ids: Optional[Iterable[str]] = None) -> int:
        """Persist each role's memory to `<directory>/<role_id>.json`.
        Returns the number of roles saved. This is what a --continue /
        --revisit run loads so roles remember prior runs. Each file is written
        **atomically**: `<role_id>.json.tmp` first, then
        `os.replace` swaps it in — a crash mid-write leaves the previous good
        memory intact (no partial JSON).

        when ``active_role_ids`` is given (the current org's
        role ids), the role memories are **pruned** to only those ids before
        saving — stale (fired) roles' memories are dropped, so the memory dir
        does not grow without bound across runs."""
        # Anchor at call time (runtime/paths.py) so a caller that omits the
        # directory writes into the repo, never into the process cwd.
        directory = paths.anchored(directory)
        if active_role_ids is not None:
            active = set(active_role_ids)
            # Only prune if the active set is non-empty (an empty org state
            # should not wipe all role memories — the org is populated during
            # the run, not before).
            if active:
                stale = [rid for rid in self.role_memories if rid not in active]
                for rid in stale:
                    del self.role_memories[rid]
        os.makedirs(directory, exist_ok=True)
        saved = 0
        for role_id, memory in self.role_memories.items():
            path = os.path.join(directory, f"{role_id}.json")
            # Atomic (tmp + os.replace), falling back to a direct write if the
            # DSH sandbox denies the rename (a denied rename must not take down
            # the run — the memory is still persisted).
            atomic_write_json(path, memory.to_dict(),
                              ensure_ascii=False, indent=2)
            saved += 1
        return saved

    def load_state(self, directory: str = "state/role_memory") -> int:
        """Load persisted role memories from `<directory>/<role_id>.json`.
        A role that already has in-memory entries keeps them; the persisted
        history is prepended (oldest first) so the role remembers prior runs
        plus the current run. Returns the number of roles loaded."""
        directory = paths.anchored(directory)
        if not os.path.isdir(directory):
            return 0
        loaded = 0
        for name in sorted(os.listdir(directory)):
            if not name.endswith(".json"):
                continue
            role_id = name[: -len(".json")]
            path = os.path.join(directory, name)
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                continue
            persisted = RoleMemory.from_dict(data)
            existing = self.role_memories.get(role_id)
            if existing is None:
                self.role_memories[role_id] = persisted
            else:
                merged = persisted.entries + existing.entries
                existing.entries = merged[-existing.max_entries:]
            loaded += 1
        return loaded
