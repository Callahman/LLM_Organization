# Architecture

Orientation for a reader — human or agent — who has never seen this repo. It
answers three questions: **what runs**, **what may touch what**, and **where does
a behavior live**.

Detail lives in the six directory READMEs:
[`org/`](org/README.md) · [`roles/`](roles/README.md) ·
[`runtime/`](runtime/README.md) · [`prompts/`](prompts/README.md) ·
[`observability/`](observability/README.md) · [`tests/`](tests/README.md).

---

## What runs: the 8-phase pipeline

`run_session.py::PHASE_NAMES` (`:33-42`) is the authoritative list. Phases 1–3
run **once**; Phases 4–8 **iterate** inside `for _ in range(max_iterations)`
(`runtime/session.py:958`).

| # | Phase | Driver | Entry point |
|---|---|---|---|
| 1 | Intake | `runtime/intake.py` | `run_intake` (called at `session.py:880`) |
| 2 | Mission | `runtime/mission.py` | `run_mission` (`session.py:901`) |
| 3 | Org bootstrap | `runtime/org.py` | `bootstrap` (`session.py:929`) |
| 4 | Plan | `runtime/plan.py` | `run_plan` (`session.py:990`) |
| 5 | Staff | `runtime/staff.py` | `run_staff` (`session.py:1007`) |
| 6 | Execute | `runtime/execute.py` | `run_execute` (`session.py:1025`) |
| 7 | Evaluate | `runtime/session.py` | `_evaluate_progress` (`session.py:1093`) |
| 8 | Decide | `runtime/session.py` | `_decide` (`session.py:1107`) |

**The iteration bound is checked in Decide, not Execute**
(`session.py:574`): `if decision == "continue" and self.cycles <
max_iterations`. `max_iterations` defaults to **2** (`run_session.py:273`,
`config.get("max_iterations", 2)`). Note `Session.run`'s signature default is 3
(`session.py:774`) but never applies to a real run.

A "continue" re-enters Phase 1 with the evaluation as input, still abiding by the
original goal. A new iteration re-runs Phases 4–8 **from scratch** — the previous
iteration's completed work items must not carry over, or a department already
planned last iteration would be re-planned as a no-op (`session.py:963-968`).

### Phase → state file

| Phase | Writes | Owner |
|---|---|---|
| 1 Intake | `history/intake.jsonl` | `intake.py:105` (direct) |
| 2 Mission | `MISSION.md`, `state/mission_draft.md`, `history/mission_edits.jsonl` | `mission.py:182` (direct) |
| 3 Bootstrap | `state/org_chart.json`, `history/org_events.jsonl` | `org_model.py::OrgState.save:113`, `org_model.py:90` (direct) |
| 4 Plan | `departments/<dept>/<DEPT>_POLICY.md` | `dispatch_context.py:46` |
| 5 Staff | `state/org_chart.json` (new hires) | `org_model.py::OrgState.save:113` |
| 6 Execute | `pods/transcripts/*`, `pods/artifacts/*`, `history/code_edits.jsonl` | `pods.py::write_transcripts` via `dispatch_pods.py:262` |
| 7 Evaluate | `reports/evaluation/` | `history.py:278` |
| 8 Decide | `state/checkpoint.json`, `history/cycle_summaries.jsonl` | `checkpoint.py`, `history.py` |

`state/role_memory/*.json` is written by `llm.py::MemoryBackend.save_state:272`,
not by a phase. The full ownership table is in
[`runtime/README.md`](runtime/README.md).

> **`history/*.jsonl` has two writers.** Eleven logs go through `HistoryStore`
> (rotation-managed). Four are written **directly** by their modules and are
> therefore *not* rotation-managed: `intake.jsonl`, `mission_edits.jsonl`,
> `org_events.jsonl`, `efficiency.jsonl` (`runtime/timing.py:46`).

---

## The backend chain

Every LLM call goes through six layers, outermost first:

```
CheckpointBackend → TimingBackend → MemoryBackend → RoutingBackend → TimeoutBackend → raw
```

`build_backend` (`session.py:105-160`) builds the inner four as
`Memory(Routing(Timeout(raw)))`; `Session.__init__` wraps in `TimingBackend`
(`:195`) then `CheckpointBackend` (`:205`). The raw backend comes from
`make_backend()` (`runtime/llm_api.py:948`), which reads the environment.

**Do not confuse the two factories.** `make_backend()` reads env and returns a
*raw* backend; `build_backend()` wraps that in the chain. Both docstrings say so.

---

## What may touch what: the permission layer

`runtime/permissions.py` is the single gate. It is itself **protected** — no role
may edit it.

```python
PROTECTED = (runtime/permissions.py, org/tiers.py, roles/base.py)
TOOLING   = (runtime, org, roles, pods)   # self-modifiable via the gated loop
```

`PROTECTED` (`:32-38`) encodes the permission system itself. `TOOLING` is the set
of top-level code the org's active roles may self-modify through the gated loop.

### The write gate — `edit_reason` (`:75`), checked in order

1. **Observability** — `observability/` is read-only for every role (`:94`).
2. **Mission** — only the leader may write `MISSION.md`, and only via the
   user-approval path (`:100`).
3. **Meta-rules** — the `PROTECTED` files are read-only for every role (`:106`).
4. **Department policy** — only the owning department head (`:109`).
5. **Team dirs / work files** — only roles in that department (`:118`).

### The read gate — `read_reason` (`:150`), checked in order

1. **MISSION** — read-only for every role except the leader (`:180`).
2. **META** — the meta-rule files (`:185`).
3. **CODE_READ** — department heads and the leader cannot read code (`:190`).
4. **READ_SCOPE** — a role may only read its own team's department directory (`:198`).
5. **CROSS_TEAM** — a sibling-team read is allowed but flagged (`:202`).

Public surface: `resolve:44` (sandbox enforcement — raises if a path escapes
`ROOT`), `can_edit:145`, `write_file:210`, `read_file:230`, `apply_code_edits:270`.

---

## The four invariants

Stated in [`README.md:152-161`](README.md). Each has an enforcing code site in
`org/tiers.py`:

| Invariant | Enforced at |
|---|---|
| A role can only read its team's department directory | `can_read:93`, `cross_team_read:136` |
| Department heads and the Leader cannot read any code | `can_read_code:112` |
| Communication is chain-of-command + team-mates + the Leader | `can_communicate:174` |
| Pods require max 1-tier spread (2–6 members) | `pod_spread:196`, `validate_pod:202` |

Pod bounds: `POD_MIN_ROLES = 2`, `POD_MAX_ROLES = 6`, `POD_MAX_SPREAD = 1`
(`org/tiers.py:39-41`). The starter manages the conversation; the senior member
shares the outcome out; chained pods carry decision artifacts up.

`org/tiers.py` is in `PROTECTED`, so these cannot be relaxed by the org itself.

---

## The checkpoint / resume model

Two mechanisms, easy to confuse:

**1. `runtime/checkpoint.py::WorkItemTracker` (`:31`)** — work-item recovery
*within* a run. `mark_started:44`, `mark_completed:48`, `is_completed:55`,
`seed:59`, `snapshot:71`. Seeded from a crashed run's checkpoint so completed work
items are skipped.

**2. `run_session.py::_decide_run_mode` (`:96`)** — the run *mode*. Precedence:

1. `--fresh` (explicit) → fresh.
2. `MISSION.md` absent → fresh (clear the environment).
3. `checkpoint.json` present → revisit from the checkpointed phase/cycle. A
   checkpoint at phase 3 or later resumes at **Phase 4**, skipping Phases 1–3.
4. no checkpoint → revisit from the last phase (re-clarify from Phase 1).

Returns `(mode, resume_point, resume_from_phase, work_items_state)`. A corrupt or
unreadable checkpoint is **visible**, not silently ignored (`:139-140`).

**Phase-boundary checkpoints** are written after Phases 4, 5, 6, and 7
(`session.py:1003, 1019, 1045, 1098`) so a crash loses at most the *next* phase's
work. `CheckpointBackend` (`checkpoint.py:93`) additionally checkpoints every
`every_n=5` invokes (`CHECKPOINT_EVERY_N_ACTIONS`).

`_active_role_ids` (`session.py:684`) includes the leader even though the leader
is **not** a member of `org.roles` — without it the leader's memory would be
pruned as stale and wiped in place.

---

## The escalation paths

`runtime/session.py::_escalate` (`:657`) builds a structured diagnosis
(`phase`, `reason`, `intake_confidence`, `mission_approved`), appends it to
`history/escalations.jsonl`, runs `history.maintain()` (rolling window + archive
cap), and returns `status="escalated"`.

Three call sites:

| Site | Reason |
|---|---|
| `session.py:923` | mission not approved by the user |
| `session.py:1079` | safety/morality halt (global) — before Phase 7 |
| `session.py:1103` | safety/morality halt (global) — before Phase 8 |

### The BAU rule

Business-as-usual **continues** when user input is pending — the org keeps working
on anything **not blocked** by it. The exception is a halt.

- `queue_user_input:245` — queue a pending input; BAU continues.
- `halt_bau:251` — a halt; **only the consolidated governance department** (safety
  + morality + HR) may raise one, scoped or global.
- `bau_active:257` — `False` only for a **global** halt.

A global halt is **consumed**, not just recorded: work stops before Phase 7 and
before Phase 8. A **scoped** halt does not stop work — it prints a visible note
and continues non-blocked work (`session.py:1082-1090`; full per-department
blocking is a follow-up).

A governance interrupt is logged in real time inside `run_pod`
(`runtime/pods.py:289-293`) rather than after the phase, so a pod that misbehaves
is interrupted live.

---

## Where does behavior live?

The single most useful table for an agent. Each row: the question, and the file
+ function that answers it.

| Question | File | Function / site |
|---|---|---|
| Where is the pod round cap enforced? | `runtime/pods.py` | `run_pod:351`; defaults from `POD_KIND_DEFAULT_ROUNDS:101` (clarification 2, reporting 2, headcount 3, execution 3, collaboration 3); caller override at `execute.py:144,193` |
| Where is the pod tier spread checked? | `org/tiers.py` | `validate_pod:202`, `POD_MAX_SPREAD=1:42` |
| Where is the headcount cap checked? | `runtime/org_ops.py` | `_check_ic_cap:47` + the department-cap check `:523`; `DIRECT_IC_CAP = 3` at `:37` |
| Where are department caps set? | `runtime/mission.py` | `:41` (Phase-3 `department_caps`); default knob `runtime/config.py:103` |
| Where is the self-edit gate? | `runtime/permissions.py` | `edit_reason:75` + `can_edit:145`; applied by `dispatch_edits.py::_apply_ic_self_edits:171` |
| Where is the envelope validated? | `roles/base.py` | `validate_envelope:109`; applied in `runtime/llm_api.py:97` |
| Where is a bad envelope handled? | `runtime/llm_api.py` | `:87-101` — a safe fallback envelope + an `error` marker, never a crash |
| Where is thinking routed? | `runtime/complexity.py` | `ThinkingBudget:132`; budget from `THINKING_BUDGET` (`config.py:78`, default 10) |
| Where are retry nudges applied? | `runtime/dispatch_context.py` | `:79` (IC); the decomposition retry nudge is at `org_ops.py:489` |
| Where is the iteration cap checked? | `runtime/session.py` | `:574` in `_decide`; default `max_iterations=2` at `run_session.py:273` |
| Where is log rotation? | `runtime/history.py` | `_rotate:104` — rename to `<name>.<n>.jsonl`, first free `n` |
| Where are atomic writes? | `runtime/atomic.py` | falls back to a direct write / copy+remove when `os.replace` is denied |
| Where is the governance interrupt raised? | `runtime/pods.py` | `:290-294` inside `run_pod`; surfaced at `session.py:1052-1070` |
| Where is the org chart saved? | `runtime/org_model.py` | `OrgState.save:113` |
| Where is role memory saved? | `runtime/llm.py` | `MemoryBackend.save_state:272` |
| Where is a department policy written? | `runtime/dispatch_context.py` | `:46` |
| Where are the `.env` knobs read? | `runtime/config.py` | `load_config:156`; 25 knobs mapped, 32 keys in `.env.example` |
| Where is the backend built? | `runtime/session.py` | `build_backend:105` (chain); raw from `llm_api.py::make_backend:948` |

---

## Conventions worth knowing

- **Core is stdlib-only by design.** The only third-party deps are
  `python-dotenv`, `pytest`, `httpx` — and `httpx` is imported *lazily*, only by
  `OpenAIBackend`. That is what makes the stdlib claim true.
- **Generated state is read-only to a maintainer.** `state/`, `history/`, `pods/`,
  `departments/`, `reports/`, `archives/` are produced by runs. Code-spawned
  directories are gitignored, not shipped with `.gitkeep` placeholders.
- **Prompt text is behavior.** Editing a string in `prompts/` changes what the
  model does — see [`prompts/README.md`](prompts/README.md).
- **The suite is the gate.** 337 tests, offline, ~17 s. `conftest.py` isolates
  every write into a temp dir (defect D1) — see [`tests/README.md`](tests/README.md).

---

**See also:** [`README.md`](README.md) (pitch, pipeline diagram, layout) ·
[`SETUP.md`](SETUP.md) (installation, first run) · [`AUDIT_REPORT.md`](AUDIT_REPORT.md) (the repo audit).