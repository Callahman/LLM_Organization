# `roles/` — the role contract

Four files: `base.py` (177), `leader.py` (226), `worker.py` (139),
`__init__.py` (11).

A `Role` is the unit of identity in this repo. Everything the pipeline does —
what a role may read, who it may talk to, what it may write, what shape its
output must take — is derived from the fields defined here.

---

## The contract

`roles/base.py::Role` (`:35`) carries three **identity** fields and four
**contract** fields:

| Field | Kind | What it controls |
|---|---|---|
| `architype` | identity | Which tier the role sits on; validated against `ARCHITYPES` |
| `sub_architype` | identity | The functional specialty within the architype |
| `personality` | identity | Biases *perspective* — never capability or effort |
| `mandate` | contract | What the role is responsible for |
| `input_spec` | contract | What the role expects to be given |
| `output_schema` | contract | The JSON shape the role must produce |

Plus the org-chart wiring: `department`, `team`, `reports_to`,
`direct_reports`, `status`, and `is_required` (`:86` — true for the required
**governance** department, `runtime/org.py::REQUIRED_DEPARTMENTS`).

`__post_init__` (`:88`) validates `architype` against
`ARCHITYPES = ("leader", "department_head", "manager", "ic")` (`:22`) and raises
on an unknown value — so a bad architype fails at construction, not deep in a
phase.

---

## Architypes and tiers

The four architypes map onto the tier ladder in `org/tiers.py`:

| Architype | Tier | Notes |
|---|---|---|
| `leader` | 0 (apex) | The only active personality at startup |
| `department_head` | 1 | Cannot read any code |
| `manager` | 2 | |
| `ic` | 3 | Does the work; may self-edit within its team directory |

How heads, managers, and ICs differ in practice:

- **Head** — authors its department policy in Phase 4, decomposes the department
  objective into team objectives, hires managers. Sees work only as brought to it
  (reports, summaries, decision artifacts) — `org/tiers.py::can_read_code`
  returns `False`.
- **Manager** — decomposes a team objective into IC tasks, hires ICs. Bounded by
  the 3-IC direct-report cap (`runtime/org.py::DIRECT_IC_CAP`).
- **IC** — executes the task, may self-edit code within
  `departments/<dept>/<team>/` (bounded by `runtime/permissions.py`), and
  reports upward.

---

## Why `base.py` defaults `output_schema` to `{}` — and why that was a bug

`Role.output_schema` defaults to an empty dict (`base.py:80`). That default is
**load-bearing for the type system but was a live defect**:

`OpenAIBackend` offers the role's `output_schema` as the forced `submit_output`
tool. An empty schema means the model is **unconstrained** — it free-forms its
reply. In Phase 4 that produced a `decomposition` that was sometimes a dict and
sometimes a string, which crashed the dispatch on
`head_out["decomposition"].get(...)`.

`roles/worker.py` is the fix. `worker_output_schema(architype)` (`:136`) returns
a real, forced schema per architype, built from a shared envelope
(`_ENVELOPE`, `:19`: `summary`, `findings`, `recommendation`, `confidence`) plus
phase-specific properties. The role-creation sites in `runtime/org.py` and the
dispatch attach it.

**The rule this establishes:** any role that produces structured JSON must have a
non-empty `output_schema`, or the model cannot submit the fields. `worker.py:38-44`
records the exact symptom of getting this wrong — *"the policy was silently never
persisted (the 'says it will do it but doesn't' bug)"* — because a field missing
from the schema cannot be submitted at all.

`HEAD_OUTPUT_SCHEMA` (`:47`) is the worked example: `team_objectives` is
required, and `policy` / `policy_summary` must be present or the head's
department POLICY.md is never written.

---

## Personality

`PERSONALITIES` (`base.py:145`) is a fixed catalog of six: Pragmatist,
Perfectionist, Innovator, Guardian, Analyst, Catalyst.

`spin_personality(role_id)` (`:155`) picks one **stable** pick keyed on the role
id, using a SHA-256 digest rather than the built-in `hash` (which is randomized
per process) — so the same role id always maps to the same personality across
runs, and a role's persisted memory stays consistent.

`spin_sub_architype(architype, role_id)` (`:169`) derives a functional specialty
(e.g. `ic_of_revenue_finance`), consistent with the department-head
`head_of_<dept>` form.

Both exist because dynamically-spun roles (managers/ICs in Phase 4) were
originally created with `personality=""` and no specialty.

---

## The Leader

`roles/leader.py` is the Leader's contract: a single role with a CEO /
President / Entrepreneur personality, the only active personality at startup, and
the only agent that interacts with the user during intake and mission
codification.

Its **unique powers** (originally `Organization_Outline.md` §2.2, removed in
`9cc0ac8` — the code is now the authority):

1. The only editor of `MISSION.md` — and must seek user permission before every
   edit.
2. The only role that can hire/fire department heads (governance-approved).
3. The only approver of governance's own hiring/firing decisions.
4. Explicit authority to close a phase/pod and declare the mission complete or
   escalated.

Its **limits**: cannot read any code (only what is brought to them); cannot
micromanage teams (no reaching into another sub-agent's direct reports); cannot
edit `MISSION.md` without user permission.

It carries a rich `output_schema` — unlike the worker roles, it was never empty.

---

## Tests

`tests/test_roles.py` and `tests/test_tiers.py` cover the contract and the rule
checks derived from it. If you add an architype, update `ARCHITYPES` (`base.py:22`)
**and** `org/tiers.py::architype_to_tier` **and** `worker_output_schema`.

---

## See also

- [`../org/README.md`](../org/README.md) — the tier math and rule checks that
  consume these fields.
- [`../runtime/README.md`](../runtime/README.md) — how roles are created and
  driven through the phases.
- [`../prompts/README.md`](../prompts/README.md) — the prompts each role receives.