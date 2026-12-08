"""Dispatch context + policy I/O (Epic 3.1b — a pure move out of
``runtime/dispatch_common.py``).

The small filesystem / path helpers the dispatch shares (the department
policy markdown read + write, the team work path, the file-type segmentation
key), the contained IC invoke (one corrective retry on a failure), the IC
pre-read observability step, and ``generate_head_policies`` — the Phase 4
pre-decomposition pass where every department head authors its POLICY.
"""


from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Tuple

from prompts import IC_RETRY_NUDGE
from roles.base import Role
from runtime.complexity import classify_complexity
from runtime.history import HistoryStore
from runtime.llm import LLMBackend
from runtime.org import OrgState
from runtime.permissions import read_file
from runtime import paths
from runtime.dispatch_orchestrate import _policy_ctx


def _read_policy(dept: str, departments_dir: str) -> str:
    """The existing content of a department's policy markdown ("" if missing)."""
    if not dept:
        return ""
    path = os.path.join(departments_dir, dept, f"{dept.upper()}_POLICY.md")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def _write_policy(dept: str, policy_text: str, departments_dir: str) -> None:
    """Write a department's policy markdown (creating the dir if needed)."""
    if not dept or not policy_text:
        return
    dept_dir = os.path.join(departments_dir, dept)
    os.makedirs(dept_dir, exist_ok=True)
    with open(os.path.join(dept_dir, f"{dept.upper()}_POLICY.md"), "w",
              encoding="utf-8") as f:
        f.write(policy_text)


def _work_path(ic: Role, task: Dict[str, Any]) -> str:
    """The team-directory path where the IC's work lives (the leader never
    reads it — it is brought up as a bounded summary + pointer)."""
    return f"departments/{ic.department}/{ic.team}/{task.get('id', 'work')}.md"


def _file_type(path: str) -> str:
    """The file's type (extension, lowercase, with the leading dot) — the
    segmentation key for the "code volume over time" metric (item 10)."""
    _, ext = os.path.splitext(str(path))
    return ext.lower() or ".unknown"


def _invoke_ic(backend: LLMBackend, ic: Role, ctx: str, reasoning,
               timeout: Optional[float], phase: int) -> Tuple[
                   Optional[Dict[str, Any]], Optional[str]]:
    """Invoke an IC with **one corrective retry** on a failure (error
    containment). Returns ``(output, error)``: on success ``error`` is None;
    if the corrective retry also fails, ``output`` is None and ``error`` is a
    visible description (the caller records the IC's failure in its upward
    report and continues — one IC hiccup must not kill the run).

    The corrective retry re-asks the SAME task with a nudge appended (the
    model's malformed / missing reply is called out; it must produce one
    complete submit_output call) — the same one-retry-on-refusal pattern the
    self-edit path already uses.
    """
    # The nudge text lives in prompts/ ( — a pure move).
    nudge = IC_RETRY_NUDGE
    try:
        return backend.invoke(
            ic, ctx, reasoning=reasoning, timeout=timeout, phase=phase,
        ), None
    except Exception as e:
        # Containment boundary: a model quirk (a malformed tool call), a
        # timeout, a transport blip — recorded visibly below, never a
        # run-killer.
        try:
            return backend.invoke(
                ic, ctx + nudge, reasoning=reasoning, timeout=timeout,
                phase=phase,
            ), None
        except Exception as e2:
            return None, (f"{type(e).__name__}: {e} "
                          f"(corrective retry failed: {type(e2).__name__}: "
                          f"{e2})")


def _ic_pre_read(
    ic: Role,
    edits: List[Dict[str, Any]],
    history: Optional[HistoryStore],
) -> None:
    """The IC reads the code it is about to change (gated by the **read gate**
    the read invariants: the sandbox, the mission lock, the meta-rule lock,
    the department scope, the code-read invariants). This is the concrete
    "a role reads a file" in the dispatch that the read gate wires into.

    A **cross-team read** (a sibling team dir in the same department) is
    **logged** (visible, not silent); a **refused read** is **logged**
    (visible, never silent). The write gate remains authoritative — this is
    the read observability step (the read of a new file is not an error)."""
    def log(msg: str) -> None:
        if history is not None:
            history._append("self_edits.jsonl", {"role": ic.id, "msg": msg})
    for edit in edits:
        if not isinstance(edit, dict):
            continue
        path = edit.get("path", "")
        if not path:
            continue
        try:
            read_file(ic, path, log=log)
        except PermissionError as e:
            log(f"REFUSED read: {ic.id!r} -> {path!r}: {e}")


def generate_head_policies(
    backend: LLMBackend,
    org: OrgState,
    dept_objectives: List[Dict[str, Any]],
    mission_digest: str,
    departments_dir: str = "departments",
    clarifications: Optional[Dict[str, str]] = None,
    history: Optional[HistoryStore] = None,
) -> Dict[str, Dict[str, str]]:
    """Phase 4 (pre-decomposition): every department head — operational AND
    the required **governance** head (`REQUIRED_DEPARTMENTS`) — is invoked to
    author its department POLICY
    (full markdown, written to ``departments/<dept>/<DEPT>_POLICY.md``) and a
    POLICY_SUMMARY (the key points ICs are given directly). This runs BEFORE
    any head decomposes into managers, so managers/ICs have a clear instruction
    on how their work fulfils the org's goal.

    **:** ``clarifications`` is an optional ``{head_id: clarified_mission}``
    mapping (the **leader+head clarification pod's** outcome). The policy is
    authored **after** the pod, so the policy context includes the clarification
    (the pod → policy sequencing is strict). Required governance depts get no
    clarification (no leader+head clarification pod).

    The head's context = Mission + its existing policy (Department
    Instructions) + its directive (the leader's department objective if the
    leader assigned one, else the head's mandate) + the clarification
    + its memory (auto-folded by the MemoryBackend).

    Returns ``{head_id: {"policy": <full text>, "policy_summary": <summary>}}``.
    """
    # Anchor the dir default at call time (runtime/paths.py) so a caller that
    # omits it writes into the repo, never into the process cwd.
    departments_dir = paths.anchored(departments_dir)
    clarifications = clarifications or {}
    # A head's directive: the leader's department objective if assigned, else
    # the head's own mandate (a required dept gets no operational objective).
    objective_by_head = {
        obj.get("head_id", ""): obj.get("objective", "")
        for obj in dept_objectives
        if isinstance(obj, dict)
    }
    policies: Dict[str, Dict[str, str]] = {}
    for head in org.department_heads():
        directive = (
            objective_by_head.get(head.id, "")
            or head.mandate
            or "your department's governance responsibilities"
        )
        existing = _read_policy(head.department, departments_dir)
        out = backend.invoke(
            head, _policy_ctx(head, mission_digest, existing, directive,
                              clarification=clarifications.get(head.id, "")),
            reasoning=classify_complexity(4, head, {}),
            phase=4,
        )
        policy = out.get("policy", "") if isinstance(out, dict) else ""
        policy_summary = (
            out.get("policy_summary", "") if isinstance(out, dict) else ""
        )
        if policy:
            _write_policy(head.department, policy, departments_dir)
            # item 10: log the policy's code volume (the written policy file's
            # physical line count, segmented by file type) — the policy is role
            # code (under departments/), so it counts toward the metric.
            if history is not None:
                policy_path = os.path.join(
                    departments_dir, head.department,
                    f"{head.department.upper()}_POLICY.md")
                history.log_code_volume(
                    head.id, policy_path,
                    _file_type(policy_path),
                    len(policy.splitlines()),
                    department=head.department,
                )
        else:
            # A visible failure state (never silent): the head was invoked for
            # the department policy but returned none (the policy file stays a
            # stub and managers/ICs get no policy context). The org event is
            # surfaced in the dashboard's org-event stream.
            org.log_event("policy_missing", head.id, None,
                          {"department": head.department})
        policies[head.id] = {
            "policy": policy,
            "policy_summary": policy_summary,
        }
    return policies