"""Operator-owned real-time observability dashboard for the Organization.

Zero new dependencies (stdlib only) and fully self-contained (no CDN): a
watcher thread tails the organization's append-only JSONL logs (and the pod
transcript files) and maintains in-memory state; a small HTTP server renders
a localhost dashboard with live charts —

- **agents over time** (segmented by department),
- **code edits over time** (applied vs refused),
- **tool calls over time** (by outcome: tool_call / content_fallback / error),
- **cycle duration per iteration** (phase 4/5/6 durations),

plus a real-time **conversation monitor** (the active pod's transcript live,
last-N historical pods expandable). Historical pods only populate as pods are
spun up (transcript files created or rewritten after the dashboard starts);
prior runs' transcript files are seeded (suppressed) at startup.

The dashboard only READS the organization's state; agents can never write
here (``observability/`` is locked in ``runtime/permissions.py``).

Run:
    python observability/dashboard.py [--port 8090] [--host 127.0.0.1]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(HERE, "web")

# Org-event kinds that change the headcount (org_events.jsonl).
HIRE_KINDS = {
    "hired", "bootstrapped", "required_department_bootstrapped",
    "leader_replaced",
}
FIRE_KINDS = {"fired"}

# The role hierarchy levels (Leader/Head/Manager/IC) from an architype
# (state/org_chart.json's `architype` field). The Leader is NOT in the org
# chart (it is the org itself), so it is not mapped here — the snapshot's
# by_level always carries exactly one Leader.
ARCHITYPE_LEVEL = {
    "department_head": "Head",
    "manager": "Manager",
    "ic": "IC",
}

POLL_INTERVAL = 1.0
SNAPSHOT_CAP = 100  # max records per series in a snapshot (last 100 points —
                    # the user does not need 500-point granularity; a slower
                    # org produces far fewer records, so 100 covers the full
                    # recent history at a glance)


class Watcher:
    """Tails the org's JSONL logs + pod transcripts and maintains in-memory
    state. ``poll`` runs on the watcher thread; ``snapshot`` is read by
    the HTTP server. All state access is guarded by a lock.

    The ingestion methods (``ingest_*``) are pure state mutations so the
    core logic is unit-testable without any files.
    """

    def __init__(self, root: str):
        self.root = root
        h = os.path.join(root, "history")
        self.paths = {
            "org_events": os.path.join(h, "org_events.jsonl"),
            "code_edits": os.path.join(h, "code_edits.jsonl"),
            # item 10: the code-volume log (applied writes' line counts,
            # segmented by file type) — the source for "code volume over time".
            "code_volume": os.path.join(h, "code_volume.jsonl"),
            "tool_calls": os.path.join(h, "tool_calls.jsonl"),
            "cycles": os.path.join(h, "cycles.jsonl"),
            "stream": os.path.join(h, "stream.jsonl"),
            "halt_events": os.path.join(h, "halt_events.jsonl"),
            "efficiency": os.path.join(h, "efficiency.jsonl"),
            # the per-iteration efficiency metrics (the Phase 3-8 loop
            # metrics: T_total, T_p, T_dept, T_role, H_peak, C, N_created,
            # M_satisfaction, E, EFFICIENCY_FLOOR).
            "efficiency_metrics": os.path.join(h, "efficiency_metrics.jsonl"),
            # item 6: the invocations log (role + phase per model call) — the
            # source for the org-flow panel's "current phase" + the active
            # roles in that phase.
            "invocations": os.path.join(h, "invocations.jsonl"),
            # the headcount-over-time log (a point on every hire and fire) —
            # the source for the headcount plot that updates continuously
            # (not just on a phase boundary, as efficiency_metrics.jsonl does).
            "headcount": os.path.join(h, "headcount.jsonl"),
            # the cycle-level summaries (one row per cycle, with the
            # per-iteration wall-clock duration + the per-phase breakdown) —
            # the source for the org-flow panel (one row per cycle, not one
            # row per phase as cycles.jsonl does).
            "cycle_summaries": os.path.join(h, "cycle_summaries.jsonl"),
        }
        self.transcripts_dir = os.path.join(root, "pods", "transcripts")
        # The org's roles (state/org_chart.json — written atomically by
        # OrgState.save; whole-file JSON, not JSONL). The source of truth for
        # the role hierarchy levels (Leader/Head/Manager/IC).
        self.org_chart_path = os.path.join(root, "state", "org_chart.json")
        self._offsets: Dict[str, int] = {}
        # item 8: the content hash of state/org_chart.json (md5 of the bytes).
        # Re-reading on the hash (not just the size) means a same-size update
        # (a status flip active->fired, an equal-length rename, ...) is not
        # missed.
        self._org_chart_sig: str = ""
        self._lock = threading.Lock()
        # state
        self.agents_by_dept: Dict[str, int] = {}
        self.agent_events: List[Dict[str, Any]] = []
        # Role hierarchy levels (Leader/Head/Manager/IC): the roles known to
        # the org chart (id -> {id, level, department, status}) + the
        # hire/fire time series (level_events).
        self.roles_by_id: Dict[str, Dict[str, Any]] = {}
        self.level_events: List[Dict[str, Any]] = []
        self.code_edits: List[Dict[str, Any]] = []
        # item 10: the code-volume log (applied writes' line counts, segmented
        # by file type) — the source for "code volume over time".
        self.code_volume: List[Dict[str, Any]] = []
        self.tool_calls: List[Dict[str, Any]] = []
        self.cycles: List[Dict[str, Any]] = []
        self.halt_events: List[Dict[str, Any]] = []
        # the headcount-over-time log (a point on every hire and fire) — the
        # source for the headcount plot that updates continuously.
        self.headcount: List[Dict[str, Any]] = []
        # the cycle-level summaries (one row per cycle, with the
        # per-iteration wall-clock duration + the per-phase breakdown) — the
        # source for the org-flow panel (one row per cycle).
        self.cycle_summaries: List[Dict[str, Any]] = []
        self.pods: Dict[str, Dict[str, Any]] = {}
        # the efficiency panel (per-role / per-department invoke
        # time). The efficiency log appends a *cumulative* snapshot after each
        # invoke, so the dashboard renders the LATEST line as the current
        # panel (not an accumulation).
        self.efficiency: Optional[Dict[str, Any]] = None
        # the per-iteration efficiency metrics (the Phase 3-8 loop
        # metrics). The log appends one snapshot per iteration, so the
        # dashboard keeps the LATEST line as the current panel.
        self.efficiency_metrics: Optional[Dict[str, Any]] = None
        # Live "model stream" window: a 2-slot ring (current + previous
        # segment). Each segment = one model call (one stream_id), with its
        # streamed content accumulated per kind (thinking/content/tool_call).
        self.stream_segments: List[Dict[str, Any]] = []
        # A6: the ts of the last streamed chunk (for the staleness gauge —
        # seconds since the model last produced output).
        self.last_stream_ts: float = 0.0
        # item 6: the org-flow panel's state. The current phase (from the
        # latest invocation's phase) + the active roles in that phase (the
        # distinct roles invoked in the current phase, with their latest ts).
        self.current_phase: int = 0
        self._active_roles: Dict[str, Dict[str, Any]] = {}
        # B ("moving vs stuck"): the ts of the first invocation in the current
        # phase (for "phase N for Xs") + the ts of the most recent invocation
        # (for "last invocation Xs ago" — a stale phase is visibly stuck).
        self.current_phase_started_ts: float = 0.0
        self.last_invocation_ts: float = 0.0
        # D ("in-progress iteration values"): the start ts of each phase seen
        # in the current cycle (phase -> ts). When a phase ends (the next phase
        # starts), its duration is start->next-start. The CURRENT phase's
        # duration is start->now (still running) — this is the "in-progress"
        # value the user wants to see (the cycle is slow, so the partial
        # durations are the most useful signal).
        self.phase_start_ts: Dict[int, float] = {}

    # --- ingestion (pure state mutations) -----------------------------------

    def ingest_org_event(self, e: Dict[str, Any]) -> None:
        kind = e.get("kind", "")
        if kind not in HIRE_KINDS and kind not in FIRE_KINDS:
            return
        dept = (e.get("detail") or {}).get("department") or "leadership"
        delta = 1 if kind in HIRE_KINDS else -1
        self.agents_by_dept[dept] = max(
            0, self.agents_by_dept.get(dept, 0) + delta)
        target = e.get("target", "")
        self.agent_events.append({
            "ts": e.get("ts", time.time()), "kind": kind,
            "target": target, "department": dept,
            "delta": delta,
        })
        # Role hierarchy level (Leader/Head/Manager/IC): a time-series event
        # for the level charts. The target's level is "Unresolved" at event
        # time (the org chart is saved AFTER the hire) — it is re-resolved
        # from the org chart once it catches up (poll_org_chart).
        self.level_events.append({
            "ts": e.get("ts", time.time()), "kind": kind,
            "target": target, "level": "Unresolved",
            "delta": delta,
        })

    def ingest_code_edit(self, e: Dict[str, Any]) -> None:
        self.code_edits.append(e)

    def ingest_code_volume(self, e: Dict[str, Any]) -> None:
        # item 10: one applied write's volume (ts, path, file_type, lines,
        # department) — the source for "code volume over time".
        self.code_volume.append(e)

    def ingest_invocation(self, e: Dict[str, Any]) -> None:
        # item 6: one model call (role + phase + ts) — the source for the
        # org-flow panel's "current phase" + the active roles in that phase.
        # A new phase resets the active-roles set (the roles active in the
        # current phase are the ones invoked since the phase changed).
        phase = int(e.get("phase", 0) or 0)
        if not phase:
            return
        ts = float(e.get("ts") or time.time())
        if phase != self.current_phase:
            prev_phase = self.current_phase
            self.current_phase = phase
            self._active_roles = {}
            # B: a new phase starts — record its start ts (for "phase N for
            # Xs").
            self.current_phase_started_ts = ts
            # D: a new phase starts — record its start ts (for the in-progress
            # partial durations). The previous phase's duration is now
            # start->this-start (it has ended). A phase-8 -> phase-1 wrap is a
            # new cycle: reset the partial durations (the previous cycle is
            # complete).
            if phase == 1 and prev_phase == 8 and self.phase_start_ts:
                self.phase_start_ts = {}
            self.phase_start_ts[phase] = ts
        # B: record the most recent invocation's ts (for "last invocation Xs
        # ago" — a stale phase is visibly stuck).
        self.last_invocation_ts = ts
        role = e.get("role", "") or e.get("name", "")
        if role:
            self._active_roles[role] = {
                "role": role,
                "phase": phase,
                "department": e.get("department", ""),
                "ts": ts,
            }

    def ingest_tool_call(self, e: Dict[str, Any]) -> None:
        self.tool_calls.append(e)

    def ingest_cycle(self, e: Dict[str, Any]) -> None:
        self.cycles.append(e)

    def ingest_headcount(self, e: Dict[str, Any]) -> None:
        # the headcount-over-time log (a point on every hire and fire) — the
        # source for the headcount plot that updates continuously (not just on
        # a phase boundary).
        self.headcount.append(e)

    def ingest_cycle_summary(self, e: Dict[str, Any]) -> None:
        # the cycle-level summaries (one row per cycle, with the
        # per-iteration wall-clock duration + the per-phase breakdown) — the
        # source for the org-flow panel (one row per cycle, not one row per
        # phase as cycles.jsonl does).
        self.cycle_summaries.append(e)

    def ingest_halt(self, e: Dict[str, Any]) -> None:
        self.halt_events.append(e)

    def ingest_efficiency(self, e: Dict[str, Any]) -> None:
        """Ingest one efficiency snapshot (from history/efficiency.jsonl). The
        log appends a *cumulative* snapshot after each invoke, so each line is
        the full current state — the dashboard keeps the LATEST line as the
        current efficiency panel (per-role / per-department invoke time)."""
        self.efficiency = e

    def ingest_s22_efficiency(self, e: Dict[str, Any]) -> None:
        """Ingest one per-iteration efficiency snapshot (from
        history/efficiency_metrics.jsonl). The log appends one snapshot per
        loop iteration, so the dashboard keeps the LATEST line as the current
         panel (the Phase 3-8 loop metrics: T_total, T_p, T_dept, T_role,
        H_peak, C, N_created, M_satisfaction, E, EFFICIENCY_FLOOR)."""
        self.efficiency_metrics = e

    def _phase_durations(self) -> Dict[int, float]:
        """D: the partial phase durations for the current cycle (phase ->
        seconds). A finished phase's duration is start->next-start; the
        CURRENT phase's duration is start->now (still running) — the
        "in-progress" value the user wants to see (the cycle is slow, so the
        partial durations are the most useful signal)."""
        now = time.time()
        phases = list(self.phase_start_ts.items())  # in order
        durations: Dict[int, float] = {}
        for i, (phase, start) in enumerate(phases):
            if i + 1 < len(phases):
                # A finished phase: duration is start->next-start.
                durations[phase] = max(0.0, phases[i + 1][1] - start)
            else:
                # The current phase: duration is start->now (still running).
                durations[phase] = max(0.0, now - start)
        return durations

    def ingest_pod_transcript(
        self, pod_id: str, entries: List[Dict[str, Any]]
    ) -> None:
        closed = any(en.get("kind") == "close" for en in entries)
        self.pods[pod_id] = {
            "id": pod_id,
            "status": "closed" if closed else "active",
            "entries": entries,
            "updated": time.time(),
        }

    def ingest_stream(self, e: Dict[str, Any]) -> None:
        """Ingest one streamed chunk (from history/stream.jsonl). Chunks are
        grouped by stream_id (one per model call) and accumulated per kind
        (thinking/content/tool_call). The window is a 2-slot ring: a new
        stream_id shifts the ring (current -> previous, new -> current), so
        only the current + previous model call are retained (short-term)."""
        stream_id = e.get("stream_id", "")
        if not stream_id:
            return
        # A6: record the ts of the last streamed chunk (for the staleness
        # gauge). The record may carry an explicit ts; otherwise use now.
        self.last_stream_ts = float(e.get("ts") or time.time())
        kind = e.get("kind", "")
        text = e.get("text", "")
        # A new stream_id = a new segment (a new model call): shift the ring.
        if not self.stream_segments or \
                self.stream_segments[0]["stream_id"] != stream_id:
            self.stream_segments.insert(0, {
                "stream_id": stream_id,
                "role": e.get("role", ""),
                "model": e.get("model", ""),
                "label": e.get("label", ""),
                "reasoning": e.get("reasoning", ""),
                "kinds": {"thinking": "", "content": "", "tool_call": ""},
                "updated": time.time(),
            })
            del self.stream_segments[2:]  # keep only current + previous
        # Accumulate the chunk into the current segment's kind.
        seg = self.stream_segments[0]
        if kind in seg["kinds"]:
            seg["kinds"][kind] += text
        seg["updated"] = time.time()

    # --- file polling --------------------------------------------------------

    def seed_transcripts(self) -> None:
        """Ingest every **existing** pod transcript as **closed history** (from
        a prior run) so the historical list is populated at startup (A1). The
        offsets are set to the file sizes so the content isn't re-ingested until
        the file changes; the current run's pods are created *after* startup, so
        they aren't pre-existing and still appear live in the active pane.
        Pre-existing pods are marked closed regardless of their entries (the
        prior run is over), so a stale *active* pod isn't re-shown as active."""
        if not os.path.isdir(self.transcripts_dir):
            return
        for name in os.listdir(self.transcripts_dir):
            if not name.endswith(".jsonl"):
                continue
            path = os.path.join(self.transcripts_dir, name)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    entries = [json.loads(ln) for ln in f if ln.strip()]
            except (OSError, json.JSONDecodeError):
                continue
            try:
                self._offsets[path] = os.path.getsize(path)
            except OSError:
                continue
            self.seed_pod_transcript(name[:-len(".jsonl")], entries)

    def seed_pod_transcript(
        self, pod_id: str, entries: List[Dict[str, Any]]
    ) -> None:
        """Ingest a **pre-existing** transcript as closed history (A1). The pod
        is marked closed regardless of its entries (the prior run is over), so
        it appears in the historical list, not the active pane."""
        self.pods[pod_id] = {
            "id": pod_id,
            "status": "closed",
            "entries": entries,
            "updated": time.time(),
        }

    def _read_new_lines(self, path: str) -> List[str]:
        if not os.path.exists(path):
            return []
        size = os.path.getsize(path)
        offset = self._offsets.get(path, 0)
        if size < offset:  # rotated / truncated: re-read from the start
            offset = 0
        if size == offset:
            return []
        with open(path, "r", encoding="utf-8") as f:
            f.seek(offset)
            data = f.read()
        self._offsets[path] = size
        return [ln for ln in data.splitlines() if ln.strip()]

    def _poll_transcripts(self) -> None:
        if not os.path.isdir(self.transcripts_dir):
            return
        for name in os.listdir(self.transcripts_dir):
            if not name.endswith(".jsonl"):
                continue
            path = os.path.join(self.transcripts_dir, name)
            # write_transcripts rewrites the whole file: re-read on any change.
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            if self._offsets.get(path) == size:
                continue
            self._offsets[path] = size
            try:
                with open(path, "r", encoding="utf-8") as f:
                    entries = [json.loads(ln) for ln in f if ln.strip()]
            except (json.JSONDecodeError, OSError):
                continue
            self.ingest_pod_transcript(name[:-6], entries)

    def poll_org_chart(self) -> None:
        """Poll state/org_chart.json (the org's roles, written atomically by
        OrgState.save — whole-file JSON, not JSONL). Rebuilds the roles-by-id
        map (id -> {id, level, department, status}) and re-resolves any
        "Unresolved" level events (the org chart catches up after each
        hire/fire). The file is re-read only when its **content hash** changes
        (item 8 — a same-size update, e.g. a status flip or an equal-length
        rename, is not missed)."""
        try:
            with open(self.org_chart_path, "rb") as f:
                raw = f.read()
        except OSError:
            return
        sig = hashlib.md5(raw).hexdigest()
        if sig == self._org_chart_sig:
            return
        self._org_chart_sig = sig
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        roles: Dict[str, Dict[str, Any]] = {}
        for rid, data in (payload.get("roles") or {}).items():
            if not isinstance(data, dict):
                continue
            level = ARCHITYPE_LEVEL.get(data.get("architype", ""), "")
            if not level:
                continue
            roles[rid] = {
                "id": rid,
                "level": level,
                "department": data.get("department", ""),
                "status": data.get("status", "active"),
            }
        self.roles_by_id = roles
        # Re-resolve the "Unresolved" level events (the org chart now knows
        # each target's level).
        for ev in self.level_events:
            if ev["level"] == "Unresolved" and ev["target"] in roles:
                ev["level"] = roles[ev["target"]]["level"]

    def _by_level(self) -> Dict[str, int]:
        """The current role counts by hierarchy level (Leader/Head/Manager/IC).
        The Leader is always exactly 1 (the org's leader is not in the org
        chart — it is the org itself); the rest are counted from the org
        chart's ACTIVE roles (a fired role keeps its roster entry with
        status=fired but no longer counts)."""
        counts = {"Leader": 1, "Head": 0, "Manager": 0, "IC": 0}
        for role in self.roles_by_id.values():
            if role.get("status", "active") != "active":
                continue
            level = role.get("level", "")
            if level in counts:
                counts[level] += 1
        return counts

    def poll(self) -> None:
        with self._lock:
            for key, path in self.paths.items():
                for line in self._read_new_lines(path):
                    try:
                        e = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if key == "org_events":
                        self.ingest_org_event(e)
                    elif key == "code_edits":
                        self.ingest_code_edit(e)
                    elif key == "code_volume":
                        self.ingest_code_volume(e)
                    elif key == "tool_calls":
                        self.ingest_tool_call(e)
                    elif key == "stream":
                        self.ingest_stream(e)
                    elif key == "halt_events":
                        self.ingest_halt(e)
                    elif key == "efficiency":
                        self.ingest_efficiency(e)
                    elif key == "efficiency_metrics":
                        self.ingest_s22_efficiency(e)
                    elif key == "invocations":
                        self.ingest_invocation(e)
                    elif key == "headcount":
                        self.ingest_headcount(e)
                    elif key == "cycle_summaries":
                        self.ingest_cycle_summary(e)
                    else:
                        self.ingest_cycle(e)
            self._poll_transcripts()
            self.poll_org_chart()

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            now = time.time()
            pods = [
                {
                    "id": p["id"],
                    "status": p["status"],
                    "updated": p["updated"],
                    # B ("moving vs stuck"): seconds since the pod's transcript
                    # last changed ("updated Xs ago" — a long-stale active pod
                    # is visibly stuck).
                    "updated_age": now - p["updated"],
                    "entries": p["entries"][-200:],
                }
                for p in (self.pods[k] for k in sorted(self.pods))
            ]
            # Oldest first, newest last: the ring is [current, previous], so
            # emit it reversed -> [previous, current]. The dashboard renders
            # in array order, so the previous call sits on top and the current
            # (growing) call at the bottom — the most recent output is always
            # at the bottom, like a terminal.
            # The current segment (self.stream_segments[0]) is still streaming —
            # keep it capped so the per-second SSE payload stays small while a
            # call is actively growing. The previous segment(s) are complete —
            # emit them in full (the user should see the whole finished call,
            # not a 4000-char cut).
            stream = [
                {
                    "stream_id": s["stream_id"],
                    "role": s["role"],
                    "model": s["model"],
                    "label": s.get("label", ""),
                    "reasoning": s.get("reasoning", ""),
                    "kinds": (
                        {k: v for k, v in s["kinds"].items()}
                        if s is not self.stream_segments[0]
                        else {k: v[-4000:] for k, v in s["kinds"].items()}
                    ),
                    "updated": s["updated"],
                }
                for s in reversed(self.stream_segments)
            ]
            return {
                "ts": time.time(),
                # A6: the ts of the last streamed chunk (for the staleness
                # gauge — the dashboard computes seconds-since = ts -
                # last_stream_ts).
                "last_stream_ts": self.last_stream_ts,
                "agents": {
                    "by_department": dict(self.agents_by_dept),
                    "total": sum(self.agents_by_dept.values()),
                    "events": self.agent_events[-SNAPSHOT_CAP:],
                    # Role hierarchy levels (Leader/Head/Manager/IC):
                    # by_level (the current counts), roles (the roster — id /
                    # level / department / status), level_events (the
                    # hire/fire time series).
                    "by_level": self._by_level(),
                    "roles": [
                        self.roles_by_id[k] for k in sorted(self.roles_by_id)
                    ],
                    "level_events": self.level_events[-SNAPSHOT_CAP:],
                },
                "code_edits": self.code_edits[-SNAPSHOT_CAP:],
                # item 10: the code-volume log (applied writes' line counts,
                # segmented by file type).
                "code_volume": self.code_volume[-SNAPSHOT_CAP:],
                "tool_calls": self.tool_calls[-SNAPSHOT_CAP:],
                "cycles": self.cycles[-SNAPSHOT_CAP:],
                "halt_events": self.halt_events[-SNAPSHOT_CAP:],
                # the headcount-over-time log (a point on every hire and
                # fire) — the source for the headcount plot that updates
                # continuously (not just on a phase boundary).
                "headcount": self.headcount[-SNAPSHOT_CAP:],
                # the cycle-level summaries (one row per cycle, with the
                # per-iteration wall-clock duration + the per-phase
                # breakdown) — the source for the org-flow panel (one row per
                # cycle, not one row per phase as cycles.jsonl does).
                "cycle_summaries": self.cycle_summaries[-SNAPSHOT_CAP:],
                # the efficiency panel (per-role / per-department
                # invoke time) — the latest cumulative snapshot.
                "efficiency": self.efficiency,
                # the per-iteration efficiency metrics (the Phase 3-6
                # loop metrics) — the latest per-iteration snapshot.
                "efficiency_metrics": self.efficiency_metrics,
                "pods": pods,
                "stream": stream,
                # item 6: the org-flow panel — the 8-phase flow, the current
                # phase (from the latest invocation), the current cycle (from
                # the latest cycles record), and the active roles in the
                # current phase (from the invocations log).
                "org_flow": {
                    "current_phase": self.current_phase,
                    "current_cycle": max(
                        (c.get("cycle", 0) for c in self.cycles), default=0),
                    "phases": [1, 2, 3, 4, 5, 6, 7, 8],
                    "active_roles": [
                        self._active_roles[k]
                        for k in sorted(self._active_roles)
                    ],
                    # B ("moving vs stuck"): seconds since the current phase
                    # started ("phase N for Xs") + seconds since the most
                    # recent invocation ("last invocation Xs ago" — a stale
                    # phase is visibly stuck). 0.0 until the first invocation.
                    "current_phase_elapsed": (
                        time.time() - self.current_phase_started_ts
                        if self.current_phase_started_ts else 0.0),
                    "last_invocation_age": (
                        time.time() - self.last_invocation_ts
                        if self.last_invocation_ts else 0.0),
                    # D ("in-progress iteration values"): the partial phase
                    # durations for the current cycle (phase -> seconds). A
                    # finished phase's duration is start->next-start; the
                    # CURRENT phase's duration is start->now (still running) —
                    # the "in-progress" value the user wants to see (the cycle
                    # is slow, so the partial durations are the most useful
                    # signal).
                    "phase_durations": self._phase_durations(),
                    # the cycle-level summaries (one row per cycle, with the
                    # per-iteration wall-clock duration + the per-phase
                    # breakdown) — the source for the org-flow panel (one row
                    # per cycle, not one row per phase as cycles.jsonl does).
                    "cycles": self.cycle_summaries[-SNAPSHOT_CAP:],
                },
            }


# --- HTTP server -------------------------------------------------------------

class _Handler(BaseHTTPRequestHandler):
    watcher: Optional[Watcher] = None  # bound by make_server()

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_file(self, path: str, ctype: str) -> None:
        try:
            with open(path, "rb") as f:
                self._send(200, f.read(), ctype)
        except OSError:
            self._send(404, b"not found", "text/plain")

    def _stream(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            while True:
                data = json.dumps(self.watcher.snapshot())
                self.wfile.write(f"data: {data}\n\n".encode())
                self.wfile.flush()
                time.sleep(POLL_INTERVAL)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass  # the client went away

    def do_GET(self):  # noqa: N802 (http.server API)
        path = self.path.split("?", 1)[0]
        if path == "/":
            self._serve_file(
                os.path.join(WEB_DIR, "index.html"),
                "text/html; charset=utf-8")
        elif path.startswith("/web/"):
            name = os.path.basename(path)
            ctype = ("application/javascript"
                     if name.endswith(".js") else "text/css")
            self._serve_file(os.path.join(WEB_DIR, name), ctype)
        elif path == "/api/state":
            self._send(200, json.dumps(self.watcher.snapshot()).encode(),
                       "application/json")
        elif path == "/api/stream":
            self._stream()
        else:
            self._send(404, b"not found", "text/plain")


def make_server(watcher: Watcher, host: str, port: int) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (_Handler,), {"watcher": watcher})
    return ThreadingHTTPServer((host, port), handler)


# --- entry point -------------------------------------------------------------

def _watch_loop(watcher: Watcher) -> None:
    failures = 0
    while True:
        time.sleep(POLL_INTERVAL)
        try:
            watcher.poll()
            failures = 0
        except Exception:
            # The dashboard must never break; keep polling. But a persistent
            # failure must not spin silently forever: surface the first one of
            # each failure streak on stderr (once, not every poll) so the
            # operator knows the snapshot may be stale.
            failures += 1
            if failures == 1:
                print("[dashboard] watcher.poll() failed — the snapshot may be "
                      "stale", file=sys.stderr)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Real-time observability dashboard (read-only).")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--root", default=os.path.dirname(HERE),
                    help="the Organization root (default: the repo root)")
    args = ap.parse_args()

    watcher = Watcher(args.root)
    # 'Historical pods' only populates as pods are spun up: seed the existing
    # transcript files' sizes (suppressing their prior content) BEFORE the
    # initial load, so only files created/changed after startup are ingested.
    watcher.seed_transcripts()
    watcher.poll()  # initial load (existing history)
    threading.Thread(target=_watch_loop, args=(watcher,), daemon=True).start()
    server = make_server(watcher, args.host, args.port)
    print(f"Observability dashboard: http://{args.host}:{args.port}"
          f"  (root: {args.root})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
