"""Org-chart model: the `OrgState` registry (roles, role-definition catalog,
event log, department/team caps), its persistence (`save`/`load`/`write_events`),
and the approval-matrix lookups. The operations that mutate the org
(bootstrap/hire/fire/replace-leader) live in `runtime/org_ops.py`."""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from roles.base import Role
from runtime.atomic import atomic_write_json
from runtime import paths


class ResourcingError(ValueError):
    """A resourcing action that violates the approval matrix / caps."""


class ResourcingVetoed(ResourcingError):
    """A resourcing action vetoed by the approver (HR / the Leader)."""


class BootstrapError(ValueError):
    """Phase 3 produced no usable department-head proposal (empty, or only the
    required governance departments) — no work could be dispatched in Phase 4.
    Raised after the bounded retry budget is exhausted (never silent)."""


# --- The org state (registry) ---------------------------------------------

class OrgState:
    """The org chart: every role + the role-definition catalog + the event log."""

    def __init__(self, history_dir: str = "history"):
        self.roles: Dict[str, Role] = {}
        self.role_definitions: Dict[str, Dict[str, Any]] = {}
        self.events: List[Dict[str, Any]] = []
        # Anchor at construction (call time, not import time) so the fixture's
        # PROJECT_ROOT repoint applies (runtime/paths.py).
        self.history_dir = paths.anchored(history_dir)
        # the **headcount cap chain** (top → bottom). The total cap is
        # in the config (`head_count_total`); the **department caps** (a cap per
        # department, allotted by the leader in Phase 3, summing to ≤ the total)
        # and the **team caps** (a cap per team, allotted by the head in Phase 4,
        # summing to ≤ the department cap) live here so they are queryable at
        # each hire. A hire that would exceed a cap is blocked / escalated.
        self.department_caps: Dict[str, int] = {}
        self.team_caps: Dict[Tuple[str, str], int] = {}

    def add_role(self, role: Role) -> None:
        self.roles[role.id] = role

    def get(self, role_id: str) -> Optional[Role]:
        return self.roles.get(role_id)

    def mark_inactive(self, role_id: str) -> None:
        if role_id in self.roles:
            self.roles[role_id].status = "inactive"

    def active_roles(self) -> List[Role]:
        return [r for r in self.roles.values() if r.status == "active"]

    def department_heads(self) -> List[Role]:
        return [
            r for r in self.active_roles() if r.architype == "department_head"
        ]

    def log_event(self, kind: str, initiator: Optional[str], target: Optional[str],
                  detail: Optional[Dict[str, Any]] = None) -> None:
        """Record one org event (a hire / fire / a pod / a veto / a policy / a
        replacement vote / a halt). The event is appended to the in-memory
        ``self.events`` list **and** written to
        ``<history_dir>/org_events.jsonl`` **in real-time** (a line on every
        event) — the same append-on-every-event pattern the headcount log uses
        (``HistoryStore.log_headcount``), so the dashboard's org-event stream
        and any crash-recovery reader see hires immediately, not only at a
        checkpoint. The in-memory list is preserved for in-run consumers +
        tests."""
        event = {
            "kind": kind, "initiator": initiator, "target": target,
            "detail": detail or {}, "ts": time.time(),
        }
        self.events.append(event)
        # Real-time append (mirrors HistoryStore.log_headcount -> _append): a
        # line on every event, so a crash mid-phase never loses the hires.
        path = os.path.join(self.history_dir, "org_events.jsonl")
        os.makedirs(self.history_dir, exist_ok=True)
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")
        except OSError as e:
            # Visible, never silent: a disk hiccup on the event log must not
            # take down the phase (the in-memory event is still recorded).
            print(f"[org] failed to append org event: {e}", file=sys.stderr)

    def write_events(self) -> str:
        """Flush the pending org events. Now a **no-op flush**: events are
        already written to ``<history_dir>/org_events.jsonl`` in real-time by
        ``log_event`` (the headcount-process pattern), so this only clears the
        in-memory buffer (kept for in-run consumers + tests). Kept so the
        existing checkpoint call sites don't error. Returns the events path
        (unchanged contract)."""
        path = os.path.join(self.history_dir, "org_events.jsonl")
        self.events = []
        return path

    # --- Persistence (the org chart, across runs) --------------------------

    def save(self, path: str = "state/org_chart.json") -> str:
        """Persist the org chart (every role + the role-definition catalog) to
        `path`. The event log is **not** persisted (it is already appended to
        `history/org_events.jsonl`). The write is **atomic**:
        the JSON goes to `path + ".tmp"` first, then `os.replace` swaps it in —
        a crash mid-write leaves the previous good chart intact (no partial
        JSON). Returns the path written."""
        payload = {
            "roles": {rid: r.to_dict() for rid, r in self.roles.items()},
            "role_definitions": self.role_definitions,
        }
        # Atomic (tmp + os.replace), falling back to a direct write if the DSH
        # sandbox denies the rename (a denied rename must not take down the run
        # — the chart is still persisted).
        return atomic_write_json(path, payload, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: str = "state/org_chart.json",
             history_dir: str = "history") -> "OrgState":
        """Load an org chart from `path`. Returns a fresh `OrgState` (empty if
        the file is missing)."""
        path = paths.anchored(path)
        org = cls(history_dir=history_dir)
        if not os.path.exists(path):
            return org
        try:
            with open(path, encoding="utf-8") as f:
                payload = json.load(f)
        except (OSError, ValueError):
            return org
        for rid, data in payload.get("roles", {}).items():
            org.roles[rid] = Role.from_dict(data)
        org.role_definitions = payload.get("role_definitions", {})
        return org


# --- Approval matrix -------------------------------------------------------

def _is_hr(role: Role) -> bool:
    return role.department == "hr"


def required_approver(initiator: Role, target: Role):
    """Return `(approver_type, ok, reason)` for a hire/fire.

    - ICs cannot initiate.
    - HR's own decisions require the Leader.
    - Only the Leader can hire/fire a department head (HR-approved).
    - A manager / department head resourcing a direct report requires HR.
    """
    if initiator is None:
        return None, False, "unknown initiator (the role is not in the org)"
    if initiator.architype == "ic":
        return None, False, "ICs cannot initiate hiring/firing"
    if _is_hr(initiator):
        return "leader", True, "HR's own decisions require the Leader's approval"
    if target.architype == "department_head":
        if initiator.architype != "leader":
            return None, False, "only the Leader can hire/fire a department head"
        return "hr", True, "the Leader's department-head decisions require HR"
    return "hr", True, "direct-report resourcing requires HR"


# --- Role-definition resolution -------------------------------------------

def resolve_role_definition(org: OrgState, role: Role) -> str:
    """Adopt an existing role definition, or create-then-adopt (logged)."""
    key = f"{role.architype}:{role.sub_architype}"
    if key in org.role_definitions:
        return key  # adopt existing
    org.role_definitions[key] = {
        "architype": role.architype,
        "sub_architype": role.sub_architype,
        "mandate_template": role.mandate,
    }
    org.log_event("role_definition_created", None, key, org.role_definitions[key])
    return key