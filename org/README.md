# `org/` — tier math and the rule checks

Two files. `tiers.py` (222 lines) is the whole package; `__init__.py` is a
docstring pointing here.

This is the **single source of truth** for the repo's four structural invariants.
They were originally specified in `Organization_Outline.md` §2.3–§2.4 and §2.8,
removed in commit `9cc0ac8` — the code is now the authority.

The design constraint that shapes everything here: **`tiers.py` is deliberately
dependency-light.** It operates on any object exposing the attributes of a
`roles.base.Role` (`architype`, `department`, `team`, `reports_to`) rather than
importing `Role`. That keeps the invariants testable in isolation and reusable by
the runtime without an import cycle.

---

## The four invariants and where each is enforced

| Invariant | Checked by | Enforced at |
|---|---|---|
| A role can only read its team's department directory | `can_read` (`:93`) | `permissions.py::read_file` |
| Department heads and the Leader cannot read any code | `can_read_code` (`:112`) | `permissions.py::read_file` (visible `PermissionError`); the self-edit flow pre-reads through the same gate |
| Communication is chain-of-command + team-mates + the Leader (apex) | `can_communicate` (`:174`) | pod formation |
| Pods require max 1-tier spread across all members (2–6 size) | `pod_spread` (`:196`) + `validate_pod` (`:202`) | `runtime/pods.py` |

`README.md:152-160` states the same four in user-facing terms.

---

## Tier math

`architype_to_tier(architype)` (`:47`) maps an architype to its tier number;
`tier_of(role)` (`:55`) is the convenience wrapper. The tier ladder:

- **Leader** — apex (tier 0)
- **Department head** — tier 1
- **Manager** — tier 2
- **IC** — tier 3

Role predicates: `is_leader` (`:60`), `is_head` (`:64`),
`is_devils_advocate` (`:74`).

---

## Read scope

`can_read(role, path)` (`:93`) — three branches, in this order:

1. **Leader or devil's advocate** → `MISSION.md` **or** any `departments/` path.
   The devil's advocate gets cross-department read access deliberately: it doubts
   the org's outcomes by reading what the pipeline has actually produced.
2. **Department head** → only its own department policy markdown
   (`policy_path(dept)`, `:81`). Governance, not work.
3. **Manager / IC** → only within its own team's department directory
   (`departments/<dept>/`).

`can_read_code(role, path)` (`:112`) layers the "heads and the Leader cannot read
any code" rule on top. `is_code_path(path)` (`:87`) decides what counts as code.
The devil's advocate is the exception — it *can* read other departments' code.

`cross_team_read(role, path)` (`:136`) flags a read of a **sibling team
directory in the same department** — in scope for `can_read`, but worth surfacing.

---

## Communication

`can_communicate(a, b)` (`:174`) allows:

- chain of command (either direction along `reports_to`),
- team-mates (`_same_team`, `:167`),
- anything involving the Leader (apex).

It **refuses** reaching into another sub-agent's direct reports — a manager
cannot talk to a manager two levels down through a sibling.

---

## Pods

`pod_spread(members)` (`:196`) returns the maximum tier difference across all
members. `validate_pod(members, ...)` (`:202`) enforces the bounds:

| Bound | Value | Source |
|---|---|---|
| Min roles | 2 | `POD_MIN_ROLES` (`:39`) |
| Max roles | 6 | `POD_MAX_ROLES` (`:41`) |
| Max tier spread | 1 | `POD_MAX_SPREAD` (`:41`) |

All three are overridable via `.env` (`POD_MIN_ROLES`, `POD_MAX_ROLES`) and
plumbed through `runtime/config.py`.

**Worked examples** (from the module docstring):

- an IC (tier 3) may pod with managers (tier 2) and other ICs (tier 3) — but
  **not** a department head (tier 1), which would be a 2-tier spread;
- a manager (tier 2) may pod with the department head (tier 1) and other
  managers (tier 2) — but **not** ICs (tier 3);
- same-tier pods are allowed (0-tier spread).

---

## Tests

`tests/test_tiers.py` covers every function above, including the worked examples.
If you change a bound here, that file is where the change must be reflected.

---

## See also

- [`../runtime/README.md`](../runtime/README.md) — how the runtime consumes these
  checks.
- [`../roles/README.md`](../roles/README.md) — the `Role` attributes this package
  reads.
- [`../ARCHITECTURE.md`](../ARCHITECTURE.md) — the phase→module→state table.