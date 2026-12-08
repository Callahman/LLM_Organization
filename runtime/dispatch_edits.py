"""The dispatch self-edit gate (Epic 3.1b — a pure move out of
``runtime/dispatch_common.py``).

How an IC's own code changes reach the disk: the path repair (a bare
top-level path is rewritten into the department scope the permission layer
already grants), the pre-read observability step, the apply + log pass, and
the single bounded corrective retry when the gate refuses an edit. Every
refusal, repair, and retry is recorded visibly (never silent).
"""


from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from prompts import (
    SELF_EDIT_CORRECTION_MID,
    SELF_EDIT_CORRECTION_PREFIX,
    SELF_EDIT_CORRECTION_SUFFIX,
)
from roles.base import Role
from runtime.complexity import classify_complexity
from runtime.coerce import as_dict_list
from runtime.history import HistoryStore
from runtime.llm import LLMBackend
from runtime.permissions import apply_code_edits
from runtime.dispatch_context import _file_type, _ic_pre_read


def _self_edit_log(history: Optional[HistoryStore], role_id: str):
    """A log callable for self-edit results (appends to the HistoryStore's
    ``self_edits.jsonl`` audit, so a refusal is visible, not swallowed).
    Returns None when no history is available (the results are still returned
    by ``apply_code_edits``)."""
    if history is None:
        return None
    def log(msg: str) -> None:
        history._append("self_edits.jsonl", {"role": role_id, "msg": msg})
    return log


def _repair_edit_paths(
    ic: Role,
    edits: List[Dict[str, Any]],
    history: Optional[HistoryStore],
) -> List[Dict[str, Any]]:
    """Repair bare top-level paths the model emitted for its own team dir.

    When a path's top-level component is the role's own id or team (the model
    dropped the ``departments/<dept>/`` prefix), rewrite it into the
    department scope the permission layer already grants in-dept roles. Only
    such paths are repaired — any other out-of-scope path (another dept,
    ``runtime/``, ``MISSION.md``) is left for the gate to refuse, so the
    repair can never become a channel around the sandbox. Each repair is
    logged visibly (``history/path_repairs.jsonl``) so the audit shows the
    harness corrected the model.
    """
    own = {name for name in (ic.id, ic.team) if name}
    repaired: List[Dict[str, Any]] = []
    for edit in edits:
        if not isinstance(edit, dict) or not ic.department:
            repaired.append(edit)
            continue
        norm = str(edit.get("path", "")).replace("\\", "/")
        parts = norm.split("/", 1)
        top = parts[0]
        if (
            top in own
            and len(parts) > 1            # a subpath (a file), not a bare dir
            and not norm.startswith("departments/")
        ):
            fixed = "departments/%s/%s" % (ic.department, norm)
            note = dict(edit)
            note["path"] = fixed
            note["_repaired_from"] = str(edit.get("path", ""))
            if history is not None:
                history._append(
                    "path_repairs.jsonl",
                    {"ts": time.time(), "role": ic.id,
                     "from": str(edit.get("path", "")), "to": fixed},
                )
            repaired.append(note)
        else:
            repaired.append(edit)
    return repaired


def _run_self_edits(
    ic: Role,
    edits: List[Dict[str, Any]],
    history: Optional[HistoryStore],
) -> List[Dict[str, Any]]:
    """Repair + apply + log one batch of self-edits for an IC (gated by the
    permission layer). Returns the per-edit results (the gate's decisions)."""
    edits = _repair_edit_paths(ic, edits, history)
    # The IC reads the code it is about to change (gated by the read gate —
    # the read invariants; a cross-team read is logged, a refused read is
    # logged, both visible, never silent).
    _ic_pre_read(ic, edits, history)
    results = apply_code_edits(ic, edits, log=_self_edit_log(history, ic.id))
    if history is not None:
        # A path -> content map (for the code-volume log — the written file's
        # line count). The keys are the (possibly repaired) paths, matching the
        # results' paths.
        content_by_path = {
            str(e.get("path", "")): e.get("content", "")
            for e in edits if isinstance(e, dict)
        }
        for r in results:
            history.log_code_edit(
                ic.id, r["path"], r["ok"],
                error=r.get("error", ""),
                department=ic.department,
            )
            # item 10: log the code volume for each applied write (the written
            # file's physical line count, segmented by file type).
            if r.get("ok"):
                history.log_code_volume(
                    ic.id, r["path"],
                    _file_type(r["path"]),
                    len(str(content_by_path.get(r["path"], "")).splitlines()),
                    department=ic.department,
                )
    return results


def _retry_refused_edits(
    ic: Role,
    refused: List[Dict[str, Any]],
    history: Optional[HistoryStore],
    backend: LLMBackend,
    phase: int = 4,
) -> None:
    """One corrective retry for refused self-edits: the model is shown the
    specific refusal reasons (which name the role's team work dir) and asked
    to re-propose the edits with corrected paths. Bounded to a single pass —
    a second refusal stands (visible, never looped). Best-effort: a backend
    failure just means no retry (the original refusals are already logged)."""
    reasons = "\n".join(
        "- %s — %s" % (r.get("path", ""), r.get("error", "")) for r in refused
    )
    # The static prompt parts live in prompts/ ( — a pure move); the
    # dynamic data (the ic id, the refusal reasons) is composed in here.
    ctx = (
        SELF_EDIT_CORRECTION_PREFIX + ic.id +
        SELF_EDIT_CORRECTION_MID +
        reasons +
        SELF_EDIT_CORRECTION_SUFFIX
    )
    try:
        out = backend.invoke(ic, ctx,
                             reasoning=classify_complexity(phase, ic, {}),
                             phase=phase)
    except Exception as e:
        # Visible: the corrective re-invoke failed (a backend failure). The
        # original refusals are already logged; this records that no retry
        # happened (never silent).
        if history is not None:
            history._append("dispatch_skips.jsonl",
                            {"role_id": ic.id, "reason": "self_edit_retry",
                             "why": f"corrective re-invoke failed: {e}"})
        return
    edits = as_dict_list((out or {}).get("code_edits", []))
    if not edits:
        return
    # One bounded corrective pass — the results are logged; no further retry.
    _run_self_edits(ic, edits, history)


def _apply_ic_self_edits(
    ic: Role,
    ic_out: Dict[str, Any],
    history: Optional[HistoryStore],
    backend: Optional[LLMBackend] = None,
    phase: int = 4,
) -> None:
    """Collect, repair, and apply an IC's self-edit requests (gated by the
    permission layer), with one corrective retry on refusal. Refusals,
    repairs, and the retry are all recorded visibly (never silent)."""
    edits = as_dict_list((ic_out or {}).get("code_edits", []))
    if not edits:
        return
    results = _run_self_edits(ic, edits, history)
    refused = [r for r in results if not r.get("ok")]
    if refused and backend is not None:
        _retry_refused_edits(ic, refused, history, backend, phase)