"""Dispatch role lifecycle (Epic 3.1b — a pure move out of
``runtime/dispatch_common.py``).

Hiring, firing, reassigning, and automating the roles the dispatch spins up:
``_ensure_role`` / ``_fire_role`` (through the HR approval matrix, with the
failure sent back to the initiator), the Leader's efficiency action
(``_process_efficiency`` + the efficiency panel), and the **automation over
headcount** flow (an IC writes a script, is fired, and the recurring task is
then done by executing the script).
"""


from __future__ import annotations

import os
import sys
import time
from typing import Any, Dict, List, Optional

from prompts import (
    AUTOMATION_CTX_MID,
    AUTOMATION_CTX_PREFIX,
    AUTOMATION_CTX_SUFFIX,
)
from roles.base import Role, spin_personality, spin_sub_architype
from roles.worker import worker_output_schema
from runtime.complexity import classify_complexity
from runtime.history import HistoryStore
from runtime.llm import LLMBackend
from runtime.org import (
    OrgState,
    hire,
    fire,
    ResourcingError,
    ResourcingVetoed,
    MAX_ORG_ROLES,
)
from runtime.dispatch_context import _file_type
from runtime import paths


def _efficiency_panel_text(snap: Dict[str, Any]) -> str:
    """Render the efficiency panel (per-role + per-department invoke time,
    cumulative) as text for the Leader's Phase 4 context."""
    per_role = snap.get("per_role", {})
    per_dept = snap.get("per_department", {})
    lines = [
        "EFFICIENCY PANEL (per-role / per-department invoke time, cumulative):"
    ]
    if per_role:
        lines.append("  per-role:")
        for rid, t in sorted(per_role.items(), key=lambda kv: -kv[1]):
            lines.append(f"    {rid}: {t:.1f}s")
    if per_dept:
        lines.append("  per-department:")
        for dept, t in sorted(per_dept.items(), key=lambda kv: -kv[1]):
            lines.append(f"    {dept}: {t:.1f}s")
    if not per_role and not per_dept:
        lines.append("  (no invoke time recorded yet)")
    lines.append(
        "If a role or department is inefficient, set `efficiency` with an "
        "`action` (\"fire\" to fire it through HR resourcing — the firing "
        "cascades to its report subtree; \"reassign\" to move it to a "
        "different team, named in `new_team`; \"report\" to report the "
        "inefficiency to the user without acting) and `target` (the role id or "
        "department slug)."
    )
    return "\n".join(lines)


def _reassign_role(org, leader, target_id, new_team, reasoning, history) -> None:
    """Reassign a role to a different team. The role's `team` (its
    work-directory slug) is changed; the move is logged visibly (never
    silent)."""
    role = org.get(target_id)
    if role is None:
        if history is not None:
            history._append("efficiency_reports.jsonl",
                            {"ts": time.time(), "action": "reassign",
                             "target": target_id, "reasoning": reasoning,
                             "error": "unknown role"})
        return
    if not new_team:
        if history is not None:
            history._append("efficiency_reports.jsonl",
                            {"ts": time.time(), "action": "reassign",
                             "target": target_id, "reasoning": reasoning,
                             "error": "no new_team specified"})
        return
    old_team = role.team
    role.team = new_team
    org.log_event("role_reassigned", leader.id, target_id,
                  {"old_team": old_team, "new_team": new_team,
                   "reasoning": reasoning})
    if history is not None:
        history._append("efficiency_reports.jsonl",
                        {"ts": time.time(), "action": "reassign",
                         "target": target_id, "old_team": old_team,
                         "new_team": new_team, "reasoning": reasoning})


def _process_efficiency(org, leader, eff: Dict[str, Any], approver_fn,
                        history) -> None:
    """Process the Leader's efficiency action: fire / reassign /
    report an inefficient role or department. All actions are logged visibly
    (never silent)."""
    action = eff.get("action")
    target = eff.get("target")
    reasoning = eff.get("reasoning", "")
    if not action or not target:
        return
    if action == "fire":
        # Fire the inefficient role through HR resourcing (cascades to its
        # report subtree).
        _fire_role(org, leader, target, f"efficiency: {reasoning}",
                   approver_fn, history)
    elif action == "reassign":
        # Reassign the named role to a different team.
        _reassign_role(org, leader, target, eff.get("new_team"), reasoning,
                       history)
    elif action == "report":
        # Report the inefficiency to the user (no action).
        org.log_event("efficiency_reported", leader.id, target,
                      {"reasoning": reasoning})
        if history is not None:
            history._append("efficiency_reports.jsonl",
                            {"ts": time.time(), "action": "report",
                             "target": target, "reasoning": reasoning})
    elif action == "automate":
        # A recurring task is being automated (an IC writes a Python script, is
        # fired, and the task is then done by executing the script). The actual
        # IC-writes-script -> fired -> script-executed flow is run by
        # ``run_automation`` (the caller, which has the backend); here we just
        # log the action visibly (never silent) so it is not mistaken for an
        # unknown action.
        org.log_event("efficiency_automate_requested", leader.id, target,
                      {"task": eff.get("task", target), "reasoning": reasoning})
        if history is not None:
            history._append("efficiency_reports.jsonl",
                            {"ts": time.time(), "action": "automate",
                             "target": target,
                             "task": eff.get("task", target),
                             "reasoning": reasoning})
    else:
        if history is not None:
            history._append("efficiency_reports.jsonl",
                            {"ts": time.time(), "action": action,
                             "target": target, "reasoning": reasoning,
                             "error": "unknown efficiency action"})


def _ensure_role(
    org: OrgState,
    initiator: Role,
    role_id: str,
    architype: str,
    department: str,
    team: str,
    approver_fn,
    direct_ic_cap: int = 3,
    backend: Optional[LLMBackend] = None,
    phase: int = 4,
    history: Optional[HistoryStore] = None,
) -> Optional[Role]:
    """Get a role by ID, or create + hire it (through the approval matrix) if
    it doesn't exist yet. This is how the dispatch spins up the managers/ICs it
    decomposes onto, so the full heads->managers->ICs chain is exercised.
    Returns None if it can't be hired (no approver supplied, or the hire is
    vetoed / the 3-IC cap is hit).

    On a hire failure the failure is **sent back to the initiator** (the
    manager/head that requested the hire) so it can update its next steps
    (re-decompose its IC tasks / note the failure in its upward report) —
    visible, never silent (``backend`` is required for the re-invoke; without
    it the failure is still logged as an org event)."""
    role = org.get(role_id)
    if role is not None:
        return role
    if approver_fn is None:
        return None
    # total org-size cap — refuse a hire that would exceed the
    # cap (visible note, never silent).
    if len(org.roles) >= MAX_ORG_ROLES:
        print(
            f"[dispatch] org-size cap reached ({MAX_ORG_ROLES}) — refusing to "
            f"hire {role_id} (visible note, never silent).",
            file=sys.stderr,
        )
        _send_hire_failure_to_initiator(
            org, initiator, role_id, architype, department, team,
            f"org-size cap reached ({MAX_ORG_ROLES})", backend, phase)
        return None
    # Spin a functional specialty + a stable behavioral bias so a spun
    # manager/IC is never left with an empty identity (the prompt rendered
    # "(architype=ic, sub-architype=, personality=)" before this).
    new_role = Role(
        id=role_id,
        architype=architype,
        sub_architype=spin_sub_architype(architype, role_id),
        personality=spin_personality(role_id),
        department=department,
        team=team,
        reports_to=initiator.id,
        output_schema=worker_output_schema(architype),
    )
    try:
        return hire(org, initiator, new_role, approver_fn,
                    direct_ic_cap=direct_ic_cap, history=history)
    except Exception as e:
        # Visible: the hire failed (vetoed / cap / approver rejection). The
        # failure is sent back to the initiator so it can update its next
        # steps (never silent).
        _send_hire_failure_to_initiator(
            org, initiator, role_id, architype, department, team,
            f"{type(e).__name__}: {e}", backend, phase)
        return None


def _send_hire_failure_to_initiator(
    org: OrgState,
    initiator: Role,
    role_id: str,
    architype: str,
    department: str,
    team: str,
    error: str,
    backend: Optional[LLMBackend],
    phase: int,
) -> None:
    """Send a hire failure back to the initiator (the manager/head that
    requested the hire) so it can update its next steps (re-decompose its IC
    tasks / note the failure in its upward report). The failure is logged
    visibly (an org event) and the initiator is re-invoked with a correction
    context (it must not assign work to a role that does not exist).

    Best-effort: a failure in the corrective re-invoke is not fatal (the hire
    already failed; the org event records it)."""
    # Visible: the hire failure is logged (the operator + the dashboard can see
    # it; the initiator's report will reference it).
    org.log_event("hire_failed", initiator.id, role_id,
                  {"architype": architype, "department": department,
                   "team": team, "error": error})
    if backend is None:
        return
    ctx = (
        f"YOUR HIRE FAILED: your request to hire {role_id} "
        f"(architype={architype}, department={department}, team={team}) "
        f"FAILED ({error}). You CANNOT assign work to a role that does not "
        f"exist. Update your next steps: (1) do NOT reference {role_id} in "
        f"your task assignments; (2) re-decompose your IC tasks / adjust your "
        f"plan to account for this failure (reassign the work to an existing "
        f"role or drop it); (3) note the failed hire in your upward report so "
        f"the line of command knows the work is unassigned."
    )
    try:
        backend.invoke(initiator, ctx,
                       reasoning=classify_complexity(phase, initiator, {}),
                       phase=phase)
    except Exception:
        # The corrective re-invoke failing is not fatal (the hire already
        # failed; the org event records it).
        pass


def _fire_role(org, leader, role_id, reason, approver_fn, history=None):
    """Fire a role (through the HR approver) — the dispatch's parallel to
    `_ensure_role` (the hire path). The `fire` path marks the role inactive
    (kept in the org chart, not deleted), offloads its work, and journals the
    event. A veto / required-role rejection / missing approver is logged
    visibly, never swallowed."""
    if approver_fn is None:
        if history is not None:
            history._append("dispatch_skips.jsonl",
                            {"role_id": role_id, "reason": reason,
                             "why": "fire requested but no approver supplied"})
        return None
    try:
        return fire(org, leader, role_id, approver_fn, history=history)
    except ResourcingVetoed as e:
        if history is not None:
            history._append("dispatch_skips.jsonl",
                            {"role_id": role_id, "reason": reason,
                             "why": f"fire vetoed: {e}"})
        return None
    except ResourcingError as e:
        if history is not None:
            history._append("dispatch_skips.jsonl",
                            {"role_id": role_id, "reason": reason,
                             "why": f"fire rejected: {e}"})
        return None


# ---: automation over headcount ----------------------------------------

def _automation_slug(task: str) -> str:
    """A short directory slug for an automation task (the script filename)."""
    out = []
    for ch in (task or "task").lower():
        out.append(ch if ch.isalnum() else "-")
    slug = "".join(out).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug[:40] or "task"


def run_automation(org, leader, eff, backend, approver_fn, history=None,
                   script_dir="automations"):
    """the **automation over headcount** flow — for a recurring task, spin
    up an IC to **write a Python script**, the script is **created** (written to
    ``<script_dir>/<slug>.py``), the IC is **fired** (if not needed for other
    work), and the recurring task is then done by **executing the script**
    (subprocess / tool call) instead of an IC each time.

    ``eff`` is the Leader's efficiency action dict (``action="automate"``,
    ``task`` the recurring task, ``target`` the role/department, ``reasoning``).
    All steps are logged visibly (never silent).
    """
    # Anchor the dir default at call time (runtime/paths.py) so a caller that
    # omits it writes into the repo, never into the process cwd.
    script_dir = paths.anchored(script_dir)
    task = eff.get("task") or eff.get("target") or "(unspecified recurring task)"
    reasoning = eff.get("reasoning", "")
    # The script path (where the automation script lives).
    os.makedirs(script_dir, exist_ok=True)
    script_path = os.path.join(script_dir, _automation_slug(task) + ".py")
    # Step 1: spin up an IC to write the script (hired through the approval
    # matrix, like any other dispatch role).
    ic_id = "auto-" + _automation_slug(task)
    ic = _ensure_role(org, leader, ic_id, "ic", "automations", "automations",
                      approver_fn, backend=backend, phase=4)
    if ic is None:
        if history is not None:
            history._append("efficiency_reports.jsonl",
                            {"ts": time.time(), "action": "automate",
                             "task": task,
                             "error": "could not hire the automation IC"})
        return {"task": task, "script_path": script_path, "ic_fired": None,
                "error": "could not hire the automation IC"}
    # Step 2: the IC writes the Python script for the recurring task.
    # The static prompt parts live in prompts/ ( — a pure move); the
    # dynamic data (the ic id, the task) is composed in here.
    ctx = (
        AUTOMATION_CTX_PREFIX + ic.id +
        AUTOMATION_CTX_MID + task +
        AUTOMATION_CTX_SUFFIX
    )
    out = backend.invoke(ic, ctx,
                         reasoning=classify_complexity(4, ic, {}), phase=4)
    script = out.get("script", "") if isinstance(out, dict) else ""
    # Step 3: the script is created (written to a file).
    if script:
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(script)
        # item 10: log the automation script's code volume (the written
        # script's physical line count, segmented by file type) — the script
        # is role code (written by the IC), so it counts toward the metric.
        if history is not None:
            history.log_code_volume(
                ic.id, script_path,
                _file_type(script_path),
                len(script.splitlines()),
                department=ic.department,
            )
    org.log_event("automation_script_created", leader.id, ic.id,
                  {"task": task, "script_path": script_path,
                   "reasoning": reasoning})
    if history is not None:
        history._append("efficiency_reports.jsonl",
                        {"ts": time.time(), "action": "automate",
                         "task": task, "script_path": script_path,
                         "reasoning": reasoning})
    # Step 4: the IC is fired (if not needed for other work) — the recurring
    # task is now done by executing the script instead of an IC each time.
    _fire_role(org, leader, ic.id, f"automation: {reasoning}", approver_fn,
               history)
    # Step 5: the automation is active (a visible log — the script is executed
    # via subprocess when the recurring task is due).
    org.log_event("automation_active", leader.id, ic.id,
                  {"task": task, "script_path": script_path})
    return {"task": task, "script_path": script_path, "ic_fired": ic.id}