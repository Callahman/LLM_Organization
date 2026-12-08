"""Dispatch orchestration (Epic 3.1b — a pure move out of
``runtime/dispatch_common.py``).

The prompt-context builders for every rung of the line of command (the
bounded mission digest, the leader / head / manager / IC / policy contexts)
plus ``dispatch()`` — the thin Phase 4→5→6 sequence wrapper. ``dispatch()``
is the only function here that imports the phase modules, and it does so
**lazily** inside its body (they import the shared helpers, so a
module-level import would be circular).
"""


from __future__ import annotations

from typing import Any, Dict, List, Optional

from prompts import (
    HEAD_CTX_DIGEST,
    HEAD_CTX_INSTRUCTION,
    HEAD_CTX_OBJ,
    HEAD_CTX_PREFIX,
    IC_CTX_CLAR_PREFIX,
    IC_CTX_DIGEST,
    IC_CTX_INSTRUCTION_MID,
    IC_CTX_INSTRUCTION_PREFIX,
    IC_CTX_INSTRUCTION_SUFFIX,
    IC_CTX_PATH_RULES_BARE,
    IC_CTX_PATH_RULES_CONCRETE_END,
    IC_CTX_PATH_RULES_CONCRETE_MID,
    IC_CTX_PATH_RULES_CONCRETE_PREFIX,
    IC_CTX_PATH_RULES_CONCRETE_SUFFIX,
    IC_CTX_PATH_RULES_CONCRETE_TAIL,
    IC_CTX_POLICY,
    IC_CTX_PREFIX,
    IC_CTX_TASK,
    IC_CTX_WORK_DIR,
    IC_CTX_WRITE_ALL,
    LEADER_CTX_DIGEST,
    LEADER_CTX_INSTRUCTION,
    LEADER_CTX_NO_INVENT,
    OUTPUT_BATCHING_RULE,
    MANAGER_CTX_CLAR_PREFIX,
    MANAGER_CTX_DIGEST,
    MANAGER_CTX_INSTRUCTION,
    MANAGER_CTX_OBJ,
    MANAGER_CTX_POLICY,
    MANAGER_CTX_PREFIX,
    POLICY_CTX_CLAR_PREFIX,
    POLICY_CTX_DIRECTIVE,
    POLICY_CTX_EXISTING,
    POLICY_CTX_INSTRUCTION,
    POLICY_CTX_OBJ,
    POLICY_CTX_PREFIX,
)
from roles.base import Role
from runtime.history import HistoryStore
from runtime.llm import LLMBackend
from runtime.org import OrgState
from runtime.pods import SoloTracker
from runtime.timing import TimingTracker
from runtime import paths


def mission_digest(mission: Dict[str, Any]) -> str:
    """A bounded digest of the mission (purpose + success criteria + scope) —
    what leaders/heads see, not the full MISSION.md."""
    parts = []
    for key in ("purpose", "success_criteria", "scope"):
        val = mission.get(key, "")
        if isinstance(val, list):
            val = "; ".join(str(v) for v in val)
        if val:
            parts.append(f"{key}: {val}")
    return " | ".join(parts) if parts else "(no mission digest)"


def _leader_ctx(digest: str, head_ids: List[str],
                efficiency_panel: str = "") -> str:
    base = (
        LEADER_CTX_DIGEST + digest +
        LEADER_CTX_INSTRUCTION + str(head_ids) +
        LEADER_CTX_NO_INVENT
    )
    # the Leader is invoked with the efficiency panel (per-role /
    # per-department invoke time) so it can act on an inefficient role or
    # department.
    if efficiency_panel:
        base += " " + efficiency_panel
    # The shared output-batching + completeness rule (the leader's department
    # decomposition is a large structured output).
    base += " " + OUTPUT_BATCHING_RULE
    return base


def _head_ctx(head: Role, objective: str, digest: str) -> str:
    return (
        HEAD_CTX_PREFIX + head.id +
        HEAD_CTX_OBJ + objective +
        HEAD_CTX_DIGEST + digest +
        HEAD_CTX_INSTRUCTION +
        " " + OUTPUT_BATCHING_RULE
    )


def _manager_ctx(manager: Role, objective: str, policy: str = "",
                 digest: str = "", clarification: str = "") -> str:
    # The prompt contract: {mission} + {department policy} + {short-term
    # memory} + {current objective}. The mission digest (the org's goal) is
    # the manager's north star; the department policy (the head's POLICY.md)
    # is its operating constraint (managers get the FULL policy). The role's
    # memory (its past [content] outputs) is auto-folded by the
    # MemoryBackend.
    # **:** the context also includes the **head+manager clarification
    # pod's outcome** (``clarification``) — the manager decomposes **after**
    # the pod, so its IC tasks reflect the clarified team mission (the pod →
    # decomposition sequencing is strict).
    # The static prompt parts live in prompts/ ( — a pure move); the
    # dynamic data (the manager id, the objective, the policy, the digest, the
    # clarification) is composed in here.
    clarification_line = (
        MANAGER_CTX_CLAR_PREFIX + clarification
        if clarification else ""
    )
    return (
        MANAGER_CTX_PREFIX + manager.id +
        MANAGER_CTX_OBJ + objective +
        clarification_line +
        MANAGER_CTX_DIGEST + (digest or "(none)") +
        MANAGER_CTX_POLICY + (policy or "(none)") +
        MANAGER_CTX_INSTRUCTION +
        " " + OUTPUT_BATCHING_RULE
    )


def _ic_ctx(ic: Role, task: str, policy_summary: str = "",
            digest: str = "", clarification: str = "") -> str:
    # The prompt contract: {mission} + {department policy summary} +
    # {short-term memory} + {current task}. The mission digest (the org's
    # goal) is the IC's north star; the department policy summary (NOT the
    # full policy) is its operating constraint. The role's memory (its past
    # [content] outputs) is auto-folded by the MemoryBackend.
    # **:** the context also includes the **manager+ic clarification
    # pod's outcome** (``clarification``) — the IC does its work **after** the
    # pod, so the work reflects the clarified task (the pod → work sequencing
    # is strict).
    # The exact team work root (departments/<dept>/<team>/). The IC must write
    # there — a bare top-level dir is refused by the permission layer as
    # out_of_scope, so the prompt names the real root, shows a correct/wrong
    # pair, and forbids the role's own id as a directory (the default the
    # model falls into when no concrete root is given).
    # The static prompt parts live in prompts/ ( — a pure move); the
    # dynamic data (the ic id, the team root, the path rules, the task, the
    # policy summary, the clarification) is composed in here.
    if ic.department and ic.team:
        team_root = f"departments/{ic.department}/{ic.team}"
        path_rules = (
            IC_CTX_PATH_RULES_CONCRETE_PREFIX + team_root +
            IC_CTX_PATH_RULES_CONCRETE_MID + team_root +
            IC_CTX_PATH_RULES_CONCRETE_SUFFIX + ic.team +
            IC_CTX_PATH_RULES_CONCRETE_TAIL + ic.id +
            IC_CTX_PATH_RULES_CONCRETE_END
        )
    else:
        team_root = "your team directory"
        path_rules = IC_CTX_PATH_RULES_BARE
    clarification_line = (
        IC_CTX_CLAR_PREFIX + clarification
        if clarification else ""
    )
    return (
        IC_CTX_PREFIX + ic.id +
        IC_CTX_WORK_DIR + team_root +
        IC_CTX_WRITE_ALL + path_rules +
        IC_CTX_DIGEST + (digest or "(none)") +
        IC_CTX_POLICY + (policy_summary or "(none)") +
        IC_CTX_TASK + task +
        clarification_line +
        IC_CTX_INSTRUCTION_PREFIX + team_root +
        IC_CTX_INSTRUCTION_MID + team_root +
        IC_CTX_INSTRUCTION_SUFFIX +
        " " + OUTPUT_BATCHING_RULE
    )


def _policy_ctx(head: Role, mission_digest: str, existing_policy: str,
                directive: str, clarification: str = "") -> str:
    """The head's Phase 4 policy-generation context. The head is invoked
    BEFORE it decomposes into managers to produce (a) the full department
    POLICY markdown and (b) a POLICY_SUMMARY that distils the key policy points
    for ICs. Context = Mission + the head's existing policy (Department
    Instructions) + the boss's directive (the leader's department objective, or
    the head's mandate for a required dept) + the role's memory (auto-folded by
    the MemoryBackend).

    **:** the context also includes the **leader+head clarification
    pod's outcome** (``clarification``) — the policy is authored **after** the
    pod, so it reflects the clarified mission (the pod → policy sequencing is
    strict)."""
    # The static prompt parts live in prompts/ ( — a pure move); the
    # dynamic data (the head id, the mission digest, the directive, the
    # existing policy, the clarification) is composed in here.
    clarification_line = (
        POLICY_CTX_CLAR_PREFIX + clarification
        if clarification else ""
    )
    return (
        POLICY_CTX_PREFIX + head.id +
        POLICY_CTX_OBJ + mission_digest +
        POLICY_CTX_DIRECTIVE + directive +
        clarification_line +
        POLICY_CTX_EXISTING + (existing_policy or "(none yet)") +
        POLICY_CTX_INSTRUCTION +
        " " + OUTPUT_BATCHING_RULE
    )


def dispatch(
    backend: LLMBackend,
    org: OrgState,
    leader: Role,
    mission: Dict[str, Any],
    approver_fn=None,
    pods_out: Optional[List[Any]] = None,
    history: Optional[HistoryStore] = None,
    routing_rules: Optional[List[str]] = None,
    artifacts_dir: str = "pods/artifacts",
    transcripts_dir: str = "pods/transcripts",
    ic_timeout_seconds: Optional[float] = None,
    new_leader: Optional[Role] = None,
    config: Optional[Dict[str, Any]] = None,
    solo: Optional[SoloTracker] = None,
    timing: Optional[TimingTracker] = None,
) -> List[Dict[str, Any]]:
    """Run the Phase 4-6 (Plan/Staff/Execute) sequence top-down.

    A thin wrapper over the three phase modules (the same behavior + return
    shape as the old monolithic ``dispatch``):

    1. **Phase 4 (Plan)** (``run_plan``): the leader decomposes the mission
       into department objectives; the heads author their policies and
       decompose into team objectives; the managers are hired.
    2. **Phase 5 (Staff)** (``run_staff``): the managers decompose their team
       objectives into IC tasks; the ICs are hired.
    3. **Phase 6 (Execute)** (``run_execute``): the ICs do the work (with
       self-edits through the edit gate); the A/B/C pod triggers fire; the
       work propagates up in bounded reports.

    The leader's view is the bounded reports: one per department, carrying the
    head's bounded summary of the team work below it + artifact pointers (the
    leader never sees the full work, only summaries + pointers).

    ``approver_fn`` (optional) lets the sequence hire the roles it decomposes
    onto when they don't exist yet (the full heads->managers->ICs chain);
    without it, the sequence only reaches roles already in the org.

    The three phase modules are imported **lazily** inside the body: they all
    import this module for their shared helpers, so a module-level import here
    would be circular. (Same pattern as ``runtime/permissions.py:170`` and
    ``runtime/session.py:282``.)
    """
    # Anchor the dir defaults at call time (runtime/paths.py) so a caller that
    # omits them writes into the repo, never into the process cwd.
    artifacts_dir = paths.anchored(artifacts_dir)
    transcripts_dir = paths.anchored(transcripts_dir)
    from runtime.plan import run_plan
    from runtime.staff import run_staff
    from runtime.execute import run_execute

    plan = run_plan(
        backend, org, leader, mission,
        approver_fn=approver_fn, history=history, new_leader=new_leader,
        config=config, solo=solo, timing=timing,
    )
    staff = run_staff(
        backend, org, leader, plan,
        approver_fn=approver_fn, config=config, solo=solo, history=history,
    )
    result = run_execute(
        backend, org, leader, staff,
        approver_fn=approver_fn, pods_out=pods_out, history=history,
        routing_rules=routing_rules, artifacts_dir=artifacts_dir,
        transcripts_dir=transcripts_dir, ic_timeout_seconds=ic_timeout_seconds,
        config=config, solo=solo,
    )
    return result.reports