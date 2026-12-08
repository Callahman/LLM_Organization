"""Dispatch pod-execution glue (Epic 3.1b — a pure move out of
``runtime/dispatch_common.py``).

The contained pod primitives (a pod that fails must not take down the phase
it clarifies / is part of: ``safe_form_pod``, ``_run_contained_pod``, and the
failure sent back to the initiator) plus the **Pods A/B/C multi-trigger**
(a disagreement / cross-team / routing-rule trigger forms a pod, carries its
decision all three ways, and escalates it through a chained pod).
"""


from __future__ import annotations

import sys
from typing import Any, Callable, Dict, List, Optional

from prompts import (
    POD_UPWARD_REPORT_MID,
    POD_UPWARD_REPORT_PREFIX,
    POD_UPWARD_REPORT_SUFFIX,
)
from roles.base import Role
from org import tiers
from runtime.complexity import classify_complexity, detect_disagreement
from runtime.history import HistoryStore
from runtime.llm import LLMBackend
from runtime.org import OrgState
from runtime import paths
from runtime.pods import (
    Pod,
    PodMembershipError,
    form_pod,
    run_pod,
    write_decision_artifact,
    write_transcripts,
    senior_member,
    chained_pod,
    log_devils_advocate_listening,
)


def _run_contained_pod(backend: LLMBackend, org: OrgState, pod: Pod,
                       max_rounds: Optional[int] = None,
                       phase: int = 4,
                       transcripts_dir: Optional[str] = None,
                       halt_fn: Optional[Callable[[str, str, str], None]] = None) -> None:
    """Run a clarification pod with **containment**: a backend
    failure inside the pod is logged (visible, never silent) and the phase
    continues (the pod's decision stays empty). A clarification pod must not
    take down the phase it clarifies. The pod's kind drives the default capped
    round count (an explicit ``max_rounds`` overrides it).

    The pod is always **formed** by the caller (so its membership is validated
    + recorded); only its **run** is contained here. When ``org`` is present
    (it always is here), the governance supervisor reviews the pod as it
    closes (Task 2) — a halt raised by the review propagates to the caller.
    """
    try:
        run_pod(backend, pod, max_rounds=max_rounds, phase=phase,
                transcripts_dir=transcripts_dir, org=org, halt_fn=halt_fn)
    except Exception as e:
        org.log_event(
            "pod_failed", pod.starter.id, None,
            {"pod": pod.id, "kind": pod.kind, "error": str(e)},
        )
    else:
        # Fix 2: an invoke failure is now contained INSIDE run_pod (not
        # propagated out of it), so the except branch above no longer sees it.
        # Log the contained failure here (from the pod's flag) so the
        # containment is visible — a visible org event; the pod's decision stays
        # empty (the phase continues).
        if pod.had_failure:
            org.log_event(
                "pod_failed", pod.starter.id, None,
                {"pod": pod.id, "kind": pod.kind,
                 "error": pod.failure_reason},
            )


def safe_form_pod(
    roles: Dict[str, Role],
    starter_id: str,
    member_ids: List[str],
    topic: str,
    *,
    org: OrgState,
    backend: Optional[LLMBackend],
    initiator: Role,
    cross_team: bool = False,
    kind: str = "execution",
    min_roles: int = tiers.POD_MIN_ROLES,
    max_roles: int = tiers.POD_MAX_ROLES,
    phase: int = 6,
) -> Optional[Pod]:
    """Form a pod with **containment**: a membership failure (or any error)
    is logged visibly (an org event), a correction is sent back to the
    **initiator** (the role that formed the pod) so it can proceed, and the pod
    is skipped (returns ``None``). A pod-forming failure must never take down
    the phase it is part of.

    ``cross_team`` relaxes only the communication gate (the size / 1-tier-spread
    bound still applies) — pass it for manager-initiated working groups that
    reach across teams.
    """
    try:
        return form_pod(
            roles, starter_id, member_ids, topic,
            cross_team=cross_team, kind=kind,
            min_roles=min_roles, max_roles=max_roles,
        )
    except Exception as e:
        # Visible: the pod-forming failure is logged + the initiator is
        # corrected (never silent). Broad ``Exception`` per "all exceptions".
        _send_pod_failure_to_initiator(
            org, initiator, starter_id, member_ids, topic, kind,
            f"{type(e).__name__}: {e}", backend, phase,
        )
        return None


def _send_pod_failure_to_initiator(
    org: OrgState,
    initiator: Role,
    starter_id: str,
    member_ids: List[str],
    topic: str,
    kind: str,
    error: str,
    backend: Optional[LLMBackend],
    phase: int,
) -> None:
    """Send a pod-forming failure back to the **initiator** (the manager that
    tried to form the pod) so it can update its next steps (proceed without the
    pod / note the failure in its upward report). The failure is logged visibly
    (an org event) and the initiator is re-invoked with a correction context
    (it must not assume the pod deliberated or produced a decision).

    Sibling of ``_send_hire_failure_to_initiator``. Best-effort: a failure in
    the corrective re-invoke is not fatal (the pod already failed to form; the
    org event records it)."""
    org.log_event("pod_form_failed", initiator.id, None,
                  {"starter": starter_id, "members": member_ids,
                   "topic": topic, "kind": kind, "error": error})
    if backend is None:
        return
    ctx = (
        f"YOUR POD FAILED TO FORM: your attempt to form a {kind} pod with "
        f"members {member_ids} (topic: {topic[:80]}) FAILED ({error}). The "
        f"pod does NOT exist — you CANNOT assume it deliberated or produced a "
        f"decision. Update your next steps: (1) proceed WITHOUT the pod (do "
        f"the work / make the decision on your own); (2) note the failed pod "
        f"in your upward report so the line of command knows the "
        f"collaboration did not happen."
    )
    try:
        backend.invoke(initiator, ctx,
                       reasoning=classify_complexity(phase, initiator, {}),
                       phase=phase)
    except Exception:
        # The corrective re-invoke failing is not fatal (the pod already
        # failed to form; the org event records it).
        pass


# --- Pods A/B/C multi-trigger (an add-on to the dispatch) ------------------

def _task_types(team_obj: Dict[str, Any], ic_tasks: List[Dict[str, Any]]) -> List[str]:
    """The task types in scope for a team objective (trigger C): the
    objective's own `task_type` + each IC task's `task_type`."""
    types = [team_obj.get("task_type")]
    types.extend(t.get("task_type") for t in ic_tasks)
    return [t for t in types if t]


def _pod_topic(objective: str, triggers: List[str]) -> str:
    return (
        f"Phase 6 pod (triggers: {', '.join(triggers)}) — "
        f"{objective or 'the team objective'}"
    )


def _check_pod_triggers(
    backend: LLMBackend,
    org: OrgState,
    starter: Role,
    ic_ids: List[str],
    team_obj: Dict[str, Any],
    ic_outputs: List[Dict[str, Any]],
    ic_tasks: List[Dict[str, Any]],
    routing_rules: Optional[List[str]],
    pods_out: Optional[List[Pod]],
    history: Optional[HistoryStore],
    artifacts_dir: str,
    transcripts_dir: str = "pods/transcripts",
    starter_in_members: bool = True,
    config: Optional[Dict[str, Any]] = None,
    phase: int = 4,
    halt_fn: Optional[Callable[[str, str, str], None]] = None,
) -> None:
    """The pods A/B/C multi-trigger — form a pod when any trigger fires:

    - **A (disagreement)**: `detect_disagreement(ic_outputs)` — conflicting
      recommendations across the IC work outputs (the dispatch keeps the full
      IC outputs for this; the upward reports alone would not suffice).
    - **B (cross-team)**: the team objective is marked `cross_team`
      (optionally naming the other teams' roles in `cross_team_with`).
    - **C (routing rule)**: a task type matches the routing-rule config
      (a list of task types that always go to a pod, e.g. "evaluation"/
      "incident").

    When one fires, the pod is formed (the **starter** + the ICs involved —
    manager + ICs is a valid 1-tier spread), run, and its decision is carried
    **all three ways**: written to `pods/artifacts/` (+ the `history`
    decision journal), collected for the leader's Phase 7 evaluate
    (`pods_out`), and seeded into the members' memory as a cross-team
    `pod:<id>` entry (via `MemoryBackend.seed_cross_team` — a no-op for a
    plain `StubBackend`).

    A membership failure (e.g. a 2-tier spread — an IC podding with a
    department head) **skips the pod**; the dispatch continues.
    """
    # Anchor the dir default at call time (runtime/paths.py) so a caller that
    # omits it writes into the repo, never into the process cwd.
    transcripts_dir = paths.anchored(transcripts_dir)
    triggers: List[str] = []
    if detect_disagreement(ic_outputs):
        triggers.append("A")
    if team_obj.get("cross_team"):
        triggers.append("B")
    rules = routing_rules or []
    if any(t in rules for t in _task_types(team_obj, ic_tasks)):
        triggers.append("C")
    if not triggers:
        return

    # The starter + the ICs involved. For a cross-team objective, the other
    # teams' roles named in `cross_team_with` join the pod (validated — a
    # 2-tier spread is rejected and the pod is skipped).
    member_ids = [starter.id] if starter_in_members else []
    member_ids.extend(dict.fromkeys(ic_ids))
    if team_obj.get("cross_team"):
        member_ids.extend(
            rid for rid in team_obj.get("cross_team_with", []) if org.get(rid)
        )
    roles = {r.id: r for r in org.roles.values()}
    try:
        pod = form_pod(
            roles, starter.id, member_ids,
            _pod_topic(team_obj.get("objective", ""), triggers),
            cross_team=bool(team_obj.get("cross_team")),
            min_roles=(config or {}).get("pod_min_roles", tiers.POD_MIN_ROLES),
            max_roles=(config or {}).get("pod_max_roles", tiers.POD_MAX_ROLES),
        )
    except PodMembershipError:
        return
    run_pod(backend, pod, max_rounds=(config or {}).get("pod_max_rounds", 3),
            transcripts_dir=transcripts_dir,
            budget_tokens=(config or {}).get("context_budget_tokens", 4000),
            phase=phase, org=org, halt_fn=halt_fn)
    # Write the pod's transcript (pods/transcripts/) + its decision artifact
    # (pods/artifacts/).
    write_transcripts(pod, transcripts_dir=transcripts_dir)
    base = write_decision_artifact(pod, artifacts_dir=artifacts_dir)
    if history is not None:
        history.log_decision(
            decision=pod.decision,
            artifacts=[base + ".json", base + ".md"],
            outcome=f"triggers: {', '.join(triggers)}",
        )
    if pods_out is not None:
        pods_out.append(pod)
    # The most senior member shares the outcome up the line.
    senior = senior_member(pod)
    # The static prompt parts live in prompts/ ( — a pure move); the
    # dynamic data (the pod id, the decision) is composed in here.
    backend.invoke(
        senior,
        POD_UPWARD_REPORT_PREFIX + pod.id +
        POD_UPWARD_REPORT_MID + pod.decision +
        POD_UPWARD_REPORT_SUFFIX,
        reasoning=classify_complexity(phase, senior, {}),
        phase=phase,
    )
    # Chained-pod escalation: the starter's boss forms a second pod carrying
    # the first pod's decision artifact up the line (the §2.8 worked example).
    # A **chained pod on an empty first decision** is skipped (a visible note,
    # never silent) — there is nothing to carry up the line.
    boss_id = starter.reports_to
    if boss_id and boss_id in roles:
        if pod.decision.strip():
            boss = roles[boss_id]
            try:
                chained = chained_pod(
                    pod, roles, boss.id, [boss.id, starter.id],
                    f"escalation of {pod.topic}",
                    first_artifact_path=base + ".md",
                    min_roles=(config or {}).get("pod_min_roles", tiers.POD_MIN_ROLES),
                    max_roles=(config or {}).get("pod_max_roles", tiers.POD_MAX_ROLES),
                )
            except PodMembershipError:
                chained = None
            if chained is not None:
                # the devil's advocate "listens" to the chained (escalation)
                # pod when the boss (a head or the leader) is a member
                # (visible, never silent).
                log_devils_advocate_listening(org, chained, roles)
                run_pod(backend, chained,
                        max_rounds=(config or {}).get("pod_max_rounds", 3),
                        transcripts_dir=transcripts_dir,
                        budget_tokens=(config or {}).get("context_budget_tokens", 4000),
                        phase=phase, org=org, halt_fn=halt_fn)
                write_transcripts(chained, transcripts_dir=transcripts_dir)
                write_decision_artifact(chained, artifacts_dir=artifacts_dir)
        else:
            print("[pod] skipped chained pod (empty first decision)",
                  file=sys.stderr)
    # Seed the members' memory with the cross-team `pod:<id>` entry (what
    # `RoleMemory.cross_team` filters on). A no-op for a plain stub.
    seed = getattr(backend, "seed_cross_team", None)
    if callable(seed):
        for member in pod.members:
            seed(member.id, pod.id, pod.decision, member.team)