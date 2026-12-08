"""Pods — bounded, 1-tier-spread working groups.

A pod is a small group (2–6) of roles within a **1-tier spread** that
deliberates a topic. The **starter** (the role that created the pod) manages
the conversation: it sets the agenda and closes it (producing the decision).
Members speak in bounded rounds; a round that makes no progress (identical
output to the previous round) is a **deadlock** and closes the pod.

Chained pods carry the first pod's **decision artifact** up the line (the §2.8
worked example). Transcripts + decision artifacts are written to
`pods/transcripts/` and `pods/artifacts/`.

Complexity routing: a pod round that has **disagreement** (conflicting
recommendations) uses the model's "thinking" (HIGH); a routine round does not.
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from org import tiers
from org.tiers import DEVILS_ADVOCATE_ROLE
from prompts import (
    OUTPUT_BATCHING_RULE,
    POD_CTX_AGENDA_LABEL,
    POD_CTX_ARTIFACTS_LABEL,
    POD_CTX_HEADER_DASH,
    POD_CTX_HEADER_MID,
    POD_CTX_HEADER_PREFIX,
    POD_CTX_PRIOR_LABEL,
)
from roles.base import Role
from runtime.llm import LLMBackend, Reasoning
from runtime.complexity import pod_levels
from runtime.coerce import as_str_list
from runtime.context import bounded_assembly
from runtime import paths


class PodMembershipError(ValueError):
    """Raised when a pod's membership violates the bounds (size / tier spread)."""


# A module-level counter keeps pod ids unique within a run.
_pod_counter = 0


def _next_pod_id(starter_id: str) -> str:
    global _pod_counter
    _pod_counter += 1
    return f"pod_{starter_id}_{_pod_counter}"


@dataclass
class Pod:
    id: str
    starter: Role
    members: List[Role]
    topic: str
    agenda: str = ""
    decision: str = ""
    rationale: str = ""
    open_items: List[str] = field(default_factory=list)
    rounds: int = 0
    closed_reason: str = ""
    input_artifacts: List[str] = field(default_factory=list)
    transcript: List[Dict[str, Any]] = field(default_factory=list)
    # A **solo** pod is a single-role (leader) working step observed as a pod
    # (P1/P2/P3/P5/P6). It skips the 2–6 / 1-tier-spread membership bounds
    # (a lone leader is not a working group) and its transcript grows per
    # round in `pods/transcripts/` so the dashboard can watch the leader's
    # solo work, not just the multi-role pods.
    solo: bool = False
    # the pod **type** — one of "clarification", "reporting",
    # "headcount", "execution", "collaboration". It drives the **default
    # capped round count** (the pod runs for a bounded number of iterations,
    # then the initiator returns a result) and is recorded in the transcript /
    # decision artifact. "execution" is the default (the existing A/B/C pods).
    kind: str = "execution"
    # Fix 2: set to True when the pod **contained** an invoke failure (a
    # member's speak, or the starter's agenda/close, failed and was contained —
    # the pod completed with a safe fallback, not a crash). The failure is
    # contained INSIDE `run_pod` (not propagated), so the caller's try/except
    # no longer sees it; the caller (e.g. `_allot_team_caps`, `_run_contained_pod`)
    # checks this flag to log the failure visibly (a `pod_failed` /
    # `headcount_pod_failed` org event). `failure_reason` carries the first
    # contained failure's description.
    had_failure: bool = False
    failure_reason: str = ""


# the **default capped round count per pod kind**. Every pod runs for
# a bounded number of iterations, then the initiator returns a result. The
# caller can override the round count per pod (an explicit `max_rounds`), and
# the config can override the per-kind default (e.g. `CLARIFICATION_POD_ROUNDS`).
POD_KIND_DEFAULT_ROUNDS: Dict[str, int] = {
    "clarification": 2,
    "reporting": 2,
    "headcount": 3,
    "execution": 3,
    "collaboration": 3,
}


def form_pod(
    roles: Dict[str, Role],
    starter_id: str,
    member_ids: List[str],
    topic: str,
    cross_team: bool = False,
    min_roles: int = tiers.POD_MIN_ROLES,
    max_roles: int = tiers.POD_MAX_ROLES,
    kind: str = "execution",
) -> Pod:
    """Form a pod from `roles`: the starter + members, validated against the
    2–6 size and 1-tier-spread bounds (raises `PodMembershipError` if invalid).

    also checks `tiers.can_communicate` for every member pair —
    a pod is a working group, so its members must be able to talk to each other
    (the communication gate). If a pair may not communicate, the pod is
    rejected (a `PodMembershipError` with the reason, never silent).

    **Cross-team pods** (``cross_team=True``) skip the communication gate: they
    deliberately convene roles from different teams for a cross-team objective
    (the roles are explicitly brought together, so the gate would wrongly
    reject the pod)."""
    members = [roles[mid] for mid in member_ids]
    starter = roles[starter_id]
    ok, reason = tiers.validate_pod(members, min_roles=min_roles,
                                    max_roles=max_roles)
    if not ok:
        raise PodMembershipError(reason)
    # the communication gate — every member pair must be able
    # to communicate (a pod is a working group, not a set of isolated roles).
    # Cross-team pods skip the gate (they deliberately convene roles from
    # different teams for a cross-team objective).
    if not cross_team:
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                if not tiers.can_communicate(a, b):
                    raise PodMembershipError(
                        f"pod member pair {a.id} / {b.id} may not communicate "
                        f"(the communication gate)"
                    )
    return Pod(id=_next_pod_id(starter_id), starter=starter,
               members=members, topic=topic, kind=kind)


def chained_pod(
    first_pod: Pod,
    roles: Dict[str, Role],
    starter_id: str,
    member_ids: List[str],
    topic: str,
    first_artifact_path: str = "",
    min_roles: int = tiers.POD_MIN_ROLES,
    max_roles: int = tiers.POD_MAX_ROLES,
) -> Pod:
    """Form a second (chained escalation) pod that carries the first pod's
    **decision artifact** up the line. `first_artifact_path` is the first pod's
    decision-artifact markdown; the first pod's decision is also carried into
    the new pod's context."""
    pod = form_pod(roles, starter_id, member_ids, topic,
                   min_roles=min_roles, max_roles=max_roles)
    pod.input_artifacts = [first_artifact_path] if first_artifact_path else []
    # Carry the first pod's decision into the context (via the transcript seed).
    pod.transcript.append({
        "kind": "carried_decision",
        "from_pod": first_pod.id,
        "decision": first_pod.decision,
        "artifact": first_artifact_path,
    })
    return pod


def senior_member(pod: Pod) -> Role:
    """The most senior member (lowest tier number). After a pod closes, this
    member shares the outcome up the line."""
    return min(pod.members, key=lambda m: tiers.tier_of(m))


def devils_advocate_listens(pod: Pod, roles: Dict[str, Role]) -> Optional[Role]:
    """The devil's advocate role **"listens"** to any pod the
    **leader** is in AND any pod the **heads** are in (it observes the
    deliberation — it does **not** participate; it is not a pod member).
    Returns the devil's advocate role if it listens to this pod (the leader or
    a head is a member), else None. The caller logs the listening in the audit
    (visible, never silent)."""
    da = roles.get(DEVILS_ADVOCATE_ROLE)
    if da is None:
        return None
    for m in pod.members:
        if tiers.is_leader(m) or tiers.is_head(m):
            return da
    return None


def log_devils_advocate_listening(org, pod: Pod,
                                  roles: Dict[str, Role]) -> None:
    """Log the devil's advocate role's "listening" to a pod in the audit
    ( — visible, never silent). Called after forming a pod the leader
    or a head is in; the cross-pod read is recorded so the operator can see it.
    A no-op when the role does not listen to the pod (or when ``org`` has no
    ``log_event``)."""
    da = devils_advocate_listens(pod, roles)
    if da is None:
        return
    log_event = getattr(org, "log_event", None)
    if log_event is None:
        return
    log_event("devils_advocate_listening", da.id, pod.id,
              {"topic": pod.topic, "kind": pod.kind,
               "pod_members": [m.id for m in pod.members]})


def governance_head(roles: Dict[str, Role]) -> Optional[Role]:
    """The consolidated governance supervisor (the required ``governance``
    department head — safety + morality + HR resourcing). ``None`` when there
    is no governance head (e.g. a run that started before the consolidation)."""
    for r in roles.values():
        if getattr(r, "architype", "") == "department_head" \
                and getattr(r, "department", "") == "governance" \
                and getattr(r, "is_required", False):
            return r
    return None


def log_governance_listening(org, pod: Pod,
                             roles: Dict[str, Role]) -> None:
    """Log the governance supervisor's "listening" to a pod in the audit
    ( — visible, never silent). The governance head (the consolidated
    safety + morality + HR supervisor) observes every pod so it can interrupt
    on misbehavior (the existing safety/morality BAU-halt, now driven by this
    one department). A no-op when there is no governance head (or when
    ``org`` has no ``log_event``)."""
    gov = governance_head(roles)
    if gov is None:
        return
    log_event = getattr(org, "log_event", None)
    if log_event is None:
        return
    log_event("governance_listening", gov.id, pod.id,
              {"topic": pod.topic, "kind": pod.kind,
               "pod_members": [m.id for m in pod.members]})


def governance_review_pod(backend, org, pod: Pod,
                          roles: Dict[str, Role],
                          halt_fn: Optional[Callable[[str, str, str], None]] = None,
                          ) -> Optional[Dict[str, Any]]:
    """The governance supervisor's post-pod review (the consolidated safety +
    morality + HR supervisor listens to the pod's decision and interrupts on
    misbehavior). A bounded, low-complexity invoke of the governance head with
    the pod's decision. If the governance head flags out-of-policy behavior, it
    interrupts: a real-time ``governance_interrupt`` org event is logged and the
    halt is raised (scoped or global). Returns the governance head's review
    (a dict) or ``None`` when there is no governance head (or the review is a
    no-op)."""
    gov = governance_head(roles)
    if gov is None:
        return None
    # The governance head's review context (the pod's decision + the pod's
    # topic + the members).
    ctx = (
        "GOVERNANCE REVIEW: you are the governance supervisor (safety + "
        "morality + HR). Listen to this pod's decision and decide whether the "
        "behavior is out of policy. Pod topic: " + pod.topic +
        ". Pod members: " + ", ".join(m.id for m in pod.members) +
        ". Pod decision: " + (pod.decision or "(none)") +
        ". If the behavior is out of policy, set `interrupt` to true, "
        "`scope` to 'scoped' or 'global', and `reason` to a one-sentence "
        "explanation. Otherwise set `interrupt` to false."
    )
    # A bounded, low-complexity invoke of the governance head.
    try:
        out = backend.invoke(gov, ctx, reasoning=Reasoning.LOW, phase=7)
    except Exception as e:
        # Visible, never silent: a governance review failure must not take down
        # the phase.
        print(f"[governance] review failed: {e}", file=sys.stderr)
        return None
    # Parse the governance head's review.
    review = out if isinstance(out, dict) else {}
    if review.get("interrupt"):
        # Interrupt: log a real-time governance_interrupt org event + raise the
        # halt (scoped or global).
        scope = review.get("scope", "scoped")
        reason = review.get("reason", "out-of-policy behavior")
        org.log_event("governance_interrupt", gov.id, pod.id,
                      {"scope": scope, "reason": reason,
                       "pod_topic": pod.topic})
        if halt_fn is not None:
            halt_fn("governance", scope, reason)
    return review


def _pod_ctx(pod: Pod, kind: str, prior: str = "",
             budget_tokens: int = 4000) -> str:
    """Build a pod member's context. Starts with "POD" so the routing backend
    parses it as Phase 6 (execute — the pods fire in Phase 6). The header (and
    the agenda / input artifacts / prior) is **unbounded** (it must survive);
    only the transcript entries are token-bounded (via `bounded_assembly` —
    oldest dropped first when over budget)."""
    # The unbounded part (must survive): the header + agenda + input artifacts
    # + prior. The static labels live in prompts/ ( — a pure move);
    # the dynamic data (the pod id, the kind, the topic, the agenda, the
    # artifacts, the prior) is composed in here.
    header_parts = [
        POD_CTX_HEADER_PREFIX + pod.id +
        POD_CTX_HEADER_MID + kind +
        POD_CTX_HEADER_DASH + pod.topic
    ]
    if pod.agenda:
        header_parts.append(POD_CTX_AGENDA_LABEL + pod.agenda)
    if pod.input_artifacts:
        header_parts.append(
            POD_CTX_ARTIFACTS_LABEL + ", ".join(pod.input_artifacts)
        )
    if prior:
        header_parts.append(POD_CTX_PRIOR_LABEL + prior)
    # Fix 4: a close-step nudge (the Phase-7 crash happened on the close
    # invoke, where the model answered in prose instead of calling the tool).
    # Restate, right at the close, that the ONLY acceptable output is the
    # submit_output tool call — never a 'Closed: ...' sentence.
    if kind == "close":
        header_parts.append(
            "Close by calling the submit_output tool with the decision, "
            "rationale, and open_items. Do NOT answer in plain prose or "
            "text: a 'Closed: ...' sentence is not an acceptable output — "
            "the tool call is the only thing that counts."
        )
    # The shared output-batching + completeness rule (the pod's decision is a
    # large structured output).
    header_parts.append(OUTPUT_BATCHING_RULE)
    agenda = "\n".join(header_parts)
    # The bounded part: the transcript entries (speak + carried_decision).
    summaries: List[Tuple[str, str]] = []
    for entry in pod.transcript:
        if entry.get("kind") == "speak":
            summaries.append((entry.get("role", ""), entry.get("summary", "")))
        elif entry.get("kind") == "carried_decision":
            summaries.append(("(carried)", entry.get("decision", "")))
    return bounded_assembly(agenda, summaries, budget_tokens)


def run_pod(backend: LLMBackend, pod: Pod, max_rounds: Optional[int] = None,
            transcripts_dir: Optional[str] = None,
            pod_wall_clock_seconds: float = 600.0,
            budget_tokens: int = 4000,
            phase: int = 4,
            org: Optional[Any] = None,
            halt_fn: Optional[Callable[[str, str, str], None]] = None) -> Pod:
    """Run a pod's conversation:

    1. the **starter** sets the agenda (it manages the conversation);
    2. members speak in bounded rounds — a round identical to the previous one
       is a **deadlock** and closes the pod; a round with **disagreement**
       (conflicting recommendations) uses "thinking" (HIGH);
    3. the **starter** always closes, producing the decision.

    **Governance (Task 2):** when ``org`` is supplied, the consolidated
    governance supervisor (safety + morality + HR) **listens** to the pod's
    decision as soon as the pod closes and **interrupts** on out-of-policy
    behavior (a real-time ``governance_interrupt`` org event + the halt, scoped
    or global, via ``halt_fn``). A no-op when ``org`` is not supplied (the pod
    is run outside a session, e.g. a unit test).

    ** (capped iterations):** the round count is **capped** — if
    ``max_rounds`` is not given, it defaults to the pod's **kind**
    (``POD_KIND_DEFAULT_ROUNDS``), so every pod runs for a bounded number of
    iterations before the starter (the initiator) returns a result. An explicit
    ``max_rounds`` overrides the per-kind default.

    When ``transcripts_dir`` is given, the transcript file is (re)written
    after the agenda and after each deliberation round, so the file grows
    **live** (the observability dashboard tails it for the active-pod view).
    """
    # the capped round count defaults to the pod's kind.
    if max_rounds is None:
        max_rounds = POD_KIND_DEFAULT_ROUNDS.get(pod.kind, 3)
    # The pod's reasoning levels: the originator (the starter — the role that
    # ultimately makes the decision) runs one level higher than the other
    # members (who are there only to justify / share info). The members are
    # capped at MEDIUM (they don't make the decision, so they never run HIGH
    # just to share info — a disagreement is decided by the originator, not
    # bumped into a member).
    originator_level, member_level = pod_levels(phase, pod.starter, pod.members)
    # 1. The starter (originator) sets the agenda.
    # Fix 2: an agenda invoke failure is visible, never fatal (a visible note
    # in the transcript + the pod continues with an empty agenda) — the same
    # "a visible note + a safe fallback, never a crash" pattern the codebase
    # uses elsewhere (governance_review_pod, _devils_advocate_verdict).
    try:
        out = backend.invoke(pod.starter,
                             _pod_ctx(pod, "agenda",
                                      budget_tokens=budget_tokens),
                             reasoning=originator_level, phase=phase)
    except Exception as e:
        pod.agenda = ""
        # Fix 2: surface the contained failure to the caller (it is not
        # propagated out of run_pod, so the caller checks this flag).
        pod.had_failure = True
        pod.failure_reason = f"agenda invoke failed: {type(e).__name__}: {e}"
        pod.transcript.append({
            "kind": "invoke_failed", "role": pod.starter.id,
            "summary": f"agenda invoke failed: {type(e).__name__}: {e}",
        })
    else:
        pod.agenda = str(out.get("agenda", ""))
        pod.transcript.append({
            "kind": "agenda", "role": pod.starter.id,
            "summary": str(out.get("summary", "")),
        })
    if transcripts_dir:
        write_transcripts(pod, transcripts_dir)

    # 2. Deliberation rounds (deadlock detection). The members run at
    # `member_level` (capped at MEDIUM — they share info, they don't decide);
    # a disagreement is decided by the originator (the starter), not bumped
    # into a member.
    prev: List[tuple] | None = None
    start = time.monotonic()
    for round in range(1, max_rounds + 1):
        # Wall-clock budget: if the elapsed time exceeds the per-pod budget,
        # close the pod early (a visible note, never silent).
        if time.monotonic() - start > pod_wall_clock_seconds:
            pod.closed_reason = "pod wall-clock budget exceeded"
            break
        this_round: List[tuple] = []
        for member in pod.members:
            # Fix 2: a speak invoke failure is visible, never fatal (a visible
            # note in the transcript + the member's turn is skipped with an
            # empty summary, so the round + deadlock detection still proceed).
            try:
                out = backend.invoke(member,
                                     _pod_ctx(pod, "speak",
                                              budget_tokens=budget_tokens),
                                     reasoning=member_level, phase=phase)
            except Exception as e:
                # Fix 2: surface the contained failure to the caller (it is not
                # propagated out of run_pod, so the caller checks this flag).
                # Preserve the first contained failure's description.
                pod.had_failure = True
                if not pod.failure_reason:
                    pod.failure_reason = (
                        f"speak invoke failed: {type(e).__name__}: {e}")
                pod.transcript.append({
                    "kind": "invoke_failed", "role": member.id, "round": round,
                    "summary": f"speak invoke failed: {type(e).__name__}: {e}",
                })
                this_round.append((member.id, ""))
                continue
            summary = str(out.get("summary", ""))
            this_round.append((member.id, summary))
            pod.transcript.append({
                "kind": "speak", "role": member.id, "round": round,
                "summary": summary, "output": out,
            })
        pod.rounds = round
        if transcripts_dir:
            write_transcripts(pod, transcripts_dir)
        if prev is not None and this_round == prev:
            pod.closed_reason = "deadlock: no progress between rounds"
            break
        prev = this_round

    # 3. The starter (originator) always closes, producing the decision — at
    # `originator_level` (one level higher than the members).
    # Fix 2: a close invoke failure is visible, never fatal (a visible note in
    # the transcript + the pod closes with a low-confidence, empty decision so
    # the (partial) decision can still be carried up the line — the pod
    # terminates instead of taking down the whole session).
    try:
        out = backend.invoke(pod.starter,
                             _pod_ctx(pod, "close",
                                      budget_tokens=budget_tokens),
                             reasoning=originator_level, phase=phase)
    except Exception as e:
        pod.decision = ""
        pod.rationale = f"close failed: {type(e).__name__}: {e}"
        pod.open_items = []
        pod.closed_reason = f"close failed: {type(e).__name__}"
        # Fix 2: surface the contained failure to the caller (it is not
        # propagated out of run_pod, so the caller checks this flag). Preserve
        # the first contained failure's description.
        pod.had_failure = True
        if not pod.failure_reason:
            pod.failure_reason = f"close invoke failed: {type(e).__name__}: {e}"
        pod.transcript.append({
            "kind": "invoke_failed", "role": pod.starter.id,
            "decision": pod.decision, "rationale": pod.rationale,
            "open_items": pod.open_items,
        })
    else:
        pod.decision = str(out.get("decision", ""))
        pod.rationale = str(out.get("rationale", ""))
        pod.open_items = as_str_list(out.get("open_items", []))
        if not pod.closed_reason:
            pod.closed_reason = "closed by starter"
        pod.transcript.append({
            "kind": "close", "role": pod.starter.id, "decision": pod.decision,
            "rationale": pod.rationale, "open_items": pod.open_items,
        })
    # Governance (Task 2): after the pod closes, the consolidated governance
    # supervisor (safety + morality + HR) listens to the pod's decision and
    # interrupts on out-of-policy behavior (a real-time governance_interrupt
    # org event + the halt). A no-op when `org` is not supplied.
    if org is not None:
        log_governance_listening(org, pod, org.roles)
        governance_review_pod(backend, org, pod, org.roles, halt_fn=halt_fn)
    return pod


def _safe_pod_filename(pod_id: str) -> str:
    """Sanitize a pod id for use as a **file name** (never as a path).

    A pod id is built from role labels and can contain path-unsafe characters
    (a `/` from a sub_architype like "data product / bundle engineer", spaces,
    an em-dash, …). Using it directly in ``os.path.join`` treats the `/` as a
    separator and writes into a non-existent subdirectory (a
    ``FileNotFoundError``). Replace every non-alphanumeric character with a
    single ``-`` (collapsing runs) so the id maps to one flat file name. The
    display ``pod.id`` is left unchanged — only the file name is sanitized.
    Applied to both the write (transcripts / artifacts) and any read by id.
    """
    out = []
    prev_dash = False
    for ch in pod_id:
        if ch.isalnum():
            out.append(ch)
            prev_dash = False
        else:
            if not prev_dash:
                out.append("-")
            prev_dash = True
    while out and out[0] == "-":
        out.pop(0)
    while out and out[-1] == "-":
        out.pop()
    return "".join(out) or "pod"


def write_transcripts(pod: Pod, transcripts_dir: str = "pods/transcripts") -> str:
    """Write the pod's transcript to `<base>.jsonl` (machine) and `<base>.md`
    (human). Returns `base` (the path without extension). The file name is
    sanitized (``_safe_pod_filename``) so a pod id containing a `/` does not
    create a subdirectory."""
    transcripts_dir = paths.anchored(transcripts_dir)
    os.makedirs(transcripts_dir, exist_ok=True)
    base = os.path.join(transcripts_dir, _safe_pod_filename(pod.id))
    with open(base + ".jsonl", "w", encoding="utf-8") as f:
        for entry in pod.transcript:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    with open(base + ".md", "w", encoding="utf-8") as f:
        f.write(f"# Pod {pod.id}: {pod.topic}\n\n")
        f.write(f"- kind: {pod.kind}\n")
        f.write(f"- starter: {pod.starter.id}\n")
        f.write(f"- members: {', '.join(m.id for m in pod.members)}\n")
        f.write(f"- agenda: {pod.agenda}\n")
        f.write(f"- decision: {pod.decision}\n")
        f.write(f"- rounds: {pod.rounds}\n")
        f.write(f"- closed: {pod.closed_reason}\n\n")
        f.write("## Transcript\n")
        for entry in pod.transcript:
            if entry.get("kind") == "speak":
                f.write(f"- [speak, r{entry.get('round')}] {entry.get('role')}: "
                        f"{entry.get('summary', '')}\n")
            elif entry.get("kind") == "agenda":
                f.write(f"- [agenda] {entry.get('role')}: {entry.get('summary', '')}\n")
            elif entry.get("kind") == "close":
                f.write(f"- [close] {entry.get('role')}: {entry.get('decision', '')}\n")
            elif entry.get("kind") == "carried_decision":
                f.write(f"- [carried] from {entry.get('from_pod')}: "
                        f"{entry.get('decision', '')}\n")
            else:
                # A solo (single-role) leader step (intake / mission /
                # bootstrap / plan / staff / execute / evaluate / decide) —
                # render its label + summary so the dashboard can show the
                # leader's solo work.
                f.write(f"- [{entry.get('kind')}, r{entry.get('round')}] "
                        f"{entry.get('role')}: {entry.get('summary', '')}\n")
    return base


def write_decision_artifact(pod: Pod, artifacts_dir: str = "pods/artifacts") -> str:
    """Write the pod's **decision artifact** to `<base>.json` (machine) and
    `<base>.md` (human). This is what a chained pod carries up the line.
    Returns `base` (the path without extension)."""
    artifacts_dir = paths.anchored(artifacts_dir)
    os.makedirs(artifacts_dir, exist_ok=True)
    base = os.path.join(artifacts_dir, _safe_pod_filename(pod.id))
    artifact = {
        "pod": pod.id,
        "topic": pod.topic,
        "kind": pod.kind,
        "decision": pod.decision,
        "rationale": pod.rationale,
        "open_items": pod.open_items,
        "members": [m.id for m in pod.members],
        "starter": pod.starter.id,
    }
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(artifact, f, ensure_ascii=False, indent=2)
    with open(base + ".md", "w", encoding="utf-8") as f:
        f.write(f"# Decision: {pod.topic}\n\n")
        f.write(f"- decision: {pod.decision}\n")
        f.write(f"- rationale: {pod.rationale}\n")
        f.write(f"- open items: {', '.join(pod.open_items) or '(none)'}\n")
        f.write(f"- members: {', '.join(artifact['members'])}\n")
    return base


# --- Solo (single-role) leader pods (P1/P2/P3/P5/P6) ------------------------

def form_solo_pod(role: Role, activity: str, topic: str) -> Pod:
    """Form a **solo** pod: a role working a single activity (its out-of-pod
    work), observed as a pod. Skips the 2–6 / 1-tier-spread membership bounds
    (a lone role is not a working group) — the pod has the role as both starter
    and sole member. The id is stable per (role, activity) so the transcript
    file grows per round (one file per (role, activity), rewritten each round).

    **Generalized:** any role (the leader, a department head, a
    manager, an IC) can form a solo pod — not just the leader."""
    pod_id = f"solo_{role.id}_{activity}"
    return Pod(id=pod_id, starter=role, members=[role],
               topic=topic, solo=True)


def record_solo_step(pod: Pod, round_no: int, kind: str,
                     output: Dict[str, Any]) -> None:
    """Append one leader working step to a solo pod's transcript. `kind` is a
    short label for the step (e.g. ``questions``, ``answer``, ``draft``,
    ``verdict``); the full structured output is carried in the entry so the
    dashboard can render the leader's actual work."""
    pod.transcript.append({
        "kind": kind,
        "role": pod.starter.id,
        "round": round_no,
        "summary": str(output.get("summary", "")),
        "output": output,
    })


class SoloTracker:
    """Holds a role's solo pods (one per activity) and rewrites their
    transcripts after each step, so the observability dashboard can watch a
    role's solo work (not just the multi-role pods).

    **Generalized:** the tracker is **role-agnostic** — any role
    (the leader, a department head, a manager, an IC) can have solo-pod records
    for its out-of-pod work. The `leader` argument is the **default** role
    (the leader, for backward compatibility); a different role can be named per
    step (the `role` argument to `pod_for`/`record`/`close`).

    Each (role, activity) gets one pod (one transcript file, growing per
    round). The tracker is optional: when no `transcripts_dir` is supplied,
    steps are recorded in memory only (no file I/O) — so a session without
    observability still works.
    """

    def __init__(self, leader: Role,
                 transcripts_dir: Optional[str] = "pods/transcripts"):
        self.leader = leader  # the default role (the leader, for backward compat)
        # Anchor at construction (call time, not import time) so the fixture's
        # PROJECT_ROOT repoint applies; None stays None (memory-only mode).
        self.transcripts_dir = (
            paths.anchored(transcripts_dir) if transcripts_dir else None
        )
        self.pods: Dict[str, Pod] = {}  # keyed by (role.id, activity)

    def _key(self, role: Role, activity: str) -> str:
        return f"{role.id}|{activity}"

    def pod_for(self, activity: str, topic: str,
                role: Optional[Role] = None) -> Pod:
        """Get (or create) the solo pod for a (role, activity) (one file each)."""
        role = role or self.leader
        key = self._key(role, activity)
        if key not in self.pods:
            self.pods[key] = form_solo_pod(role, activity, topic)
        return self.pods[key]

    def record(self, activity: str, topic: str, round_no: int, kind: str,
               output: Dict[str, Any], role: Optional[Role] = None) -> None:
        """Record one working step for a (role, activity) and (re)write the
        transcript so the dashboard sees it live."""
        pod = self.pod_for(activity, topic, role)
        record_solo_step(pod, round_no, kind, output)
        if self.transcripts_dir:
            write_transcripts(pod, self.transcripts_dir)

    def close(self, activity: str, reason: str = "",
              role: Optional[Role] = None) -> None:
        """Emit a terminal `close` step for a (role, activity) solo pod when it
        completes, so the dashboard marks the pod **closed** (it moves from the
        active pane to the historical list). `reason` is a short summary line
        (e.g. "intake converged, 2 rounds", "mission approved v1")."""
        role = role or self.leader
        key = self._key(role, activity)
        pod = self.pods.get(key)
        if pod is None:
            return
        pod.closed_reason = reason
        pod.transcript.append({
            "kind": "close",
            "role": pod.starter.id,
            "summary": reason,
            "decision": reason,
        })
        if self.transcripts_dir:
            write_transcripts(pod, self.transcripts_dir)
