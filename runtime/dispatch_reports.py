"""Dispatch report aggregation (Epic 3.1b — a pure move out of
``runtime/dispatch_common.py``).

How work propagates **up** the line of command: the bounded upward report
(a summary + artifact pointers, never the full work), and the defensive
reading of a role's ``decomposition`` output (the tolerant list reader plus
the one-correctional-retry invoke that recovers a corrupted / double-encoded
``decomposition`` field).
"""


from __future__ import annotations

import json
from typing import Any, Dict, List

from prompts import DECOMPOSITION_RETRY_NUDGE
from roles.base import Role
from runtime.llm import LLMBackend


def _upward_report(role: Role, children: List[Dict[str, Any]]) -> Dict[str, Any]:
    """A structured upward report: a bounded summary + artifact pointers (not
    the full work). This is how work propagates up the line of command."""
    return {
        "from": role.id,
        "summary": f"{len(children)} unit(s) reported up",
        "pointers": [c.get("pointer") for c in children if c.get("pointer")],
        "children": [
            {"from": c.get("from"), "summary": c.get("summary")}
            for c in children
        ],
    }


def _invoke_decomposition(backend: LLMBackend, role: Role, ctx: str,
                          reasoning, phase: int) -> Dict[str, Any]:
    """Invoke a role for a structured ``decomposition`` and, if the
    ``decomposition`` field came back as a *corrupted string* (the
    ``nested-type`` warning — not valid JSON, so the recovery in
    ``_decomposition_list`` cannot parse it), re-invoke **once** with a
    corrective nudge. A double-encoded but *valid* JSON string is NOT retried
    (it is recovered in ``_decomposition_list``). The retry is contained: if
    it fails, the first output is returned (a visible no-op, never a crash).
    """
    out = backend.invoke(role, ctx, reasoning=reasoning, phase=phase)
    rec = (out or {}).get("decomposition")
    if isinstance(rec, str):
        try:
            json.loads(rec)
        except (json.JSONDecodeError, ValueError):
            # Corrupted string (the nested-type warning) — one corrective retry.
            try:
                out = backend.invoke(
                    role, ctx + DECOMPOSITION_RETRY_NUDGE,
                    reasoning=reasoning, phase=phase)
            except Exception:
                pass  # containment: the retry failed; keep the first output
    return out


def _decomposition_list(out: Dict[str, Any], key: str) -> List[Dict[str, Any]]:
    """Safely read a list from a role's ``decomposition`` object, tolerating the
    shapes the real LLM free-forms: a dict (canonical), a bare list (the model
    collapsed the object into the list itself), or a string/number/None (the
    model ignored the forced schema). Returns a list of dicts (empty if none).

    This is the defensive half of the Phase-4 fix: even if the model ignores
    the forced ``submit_output`` schema, a string ``decomposition`` degrades to
    "no work to dispatch" (visible + logged) instead of an ``AttributeError``
    crash on ``.get(...)``."""
    rec = (out or {}).get("decomposition")
    # A double-encoded decomposition: the model submitted the `decomposition`
    # object as a JSON *string* (the forced tool's arguments were stringified).
    # Recover it by parsing the string back into a dict/list before reading the
    # key. A string that is not JSON degrades to "no work to dispatch" (visible
    # + logged, never a crash).
    if isinstance(rec, str):
        try:
            rec = json.loads(rec)
        except (json.JSONDecodeError, ValueError):
            return []
    if isinstance(rec, dict):
        val = rec.get(key)
    elif isinstance(rec, list):
        val = rec
    else:
        return []
    if not isinstance(val, list):
        return []
    return [v for v in val if isinstance(v, dict)]