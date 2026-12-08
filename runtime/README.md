# `runtime/` — the session runtime

The package that drives the pipeline. 31 modules. Read this if you are changing
how a phase runs, what gets persisted, or how the LLM is called.

The authoritative module map (every module, its purpose, and the phase that uses
it) is the docstring of **`runtime/__init__.py`**. This file covers the two
things that docstring cannot: the **backend-chain call order** and **who writes
which state file**.

---

## The 8-phase model

`run_session.py:33-42` (`PHASE_NAMES`) is authoritative:

| # | Phase | Module | Runs |
|---|---|---|---|
| 1 | Intake | `intake.py` | once |
| 2 | Mission | `mission.py` | once |
| 3 | Org bootstrap | `org.py` | once |
| 4 | Plan | `plan.py` | iterates |
| 5 | Staff | `staff.py` | iterates |
| 6 | Execute | `execute.py` | iterates |
| 7 | Evaluate | `session.py::_evaluate_progress` | iterates |
| 8 | Decide | `session.py::_decide` | iterates |

Phases 1–3 run **once** (`session.py:880,901,929`). Phases 4–8 iterate inside
`for _ in range(max_iterations)` (`session.py:958`), capped by
`MAX_ITERATIONS` (code default **2**, `run_session.py:273`). The cap is checked
in **Decide** (`session.py:574`), not Execute.

Phases 4–6 are thin drivers over the `dispatch_*` modules — split 2026-12-08 from
the former 1361-line `dispatch_common.py` (now a re-export facade) into
orchestrate/reports/context/pods/edits/roles; `dispatch()` anchors
`dispatch_orchestrate`.

---

## Backend-chain call order

`Session` never calls a backend raw. The full chain, **outermost to innermost**,
is assembled across `build_backend` (`session.py:105-160`) and `Session.__init__`
(`:164-210`):

```
CheckpointBackend → TimingBackend → MemoryBackend
    → RoutingBackend → TimeoutBackend → raw
```

| Layer | Module | Knob (default) | Effect |
|---|---|---|---|
| `CheckpointBackend` | `checkpoint.py` | `CHECKPOINT_EVERY_N_ACTIONS` (5) | counts invokes; fires the work-item checkpoint every N + at every phase boundary |
| `TimingBackend` | `timing.py` | — | per-role / per-department wall clock → `history/efficiency.jsonl` |
| `MemoryBackend` | `llm.py` | `ROLE_MEMORY_MAX_ENTRIES` (20) | folds the role's isolated memory into its own prompt |
| `RoutingBackend` | `llm.py` + `complexity.py` | `THINKING_BUDGET` (10) | routes by task complexity; bounds HIGH-reasoning invokes |
| `TimeoutBackend` | `llm.py` | `LLM_TIMEOUT_SECONDS` (60) | per-invoke wall-clock backstop → visible `LLMTimeoutError` |
| raw | `llm_api.py` / `llm.py` | see below | `OpenAIBackend` or `StubBackend` |

`build_backend` builds the inner four; `Session.__init__` wraps that in
`TimingBackend` (`:195`) then `CheckpointBackend` (`:205`, "outermost so every
invoke is counted"). Every wrapper delegates all other attributes, so the chain
is transparent to callers.

The raw backend comes from **`make_backend()`** (`llm_api.py:948`), which reads
the environment: `LLM_BACKEND=api` → `OpenAIBackend` (from `LLM_MODEL`,
`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_STRUCTURED`, `LLM_MAX_TOKENS`,
`LLM_IDLE_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`); anything else → `StubBackend`.
An unset `LLM_BACKEND` falls back to `stub`.

> **`make_backend()` vs `build_backend()`** — easy to confuse. `make_backend`
> reads env and returns a **raw** backend. `build_backend` takes that raw
> backend and returns the **wrapped chain**. `Session.__init__` calls
> `make_backend()` first, then `build_backend()`, then adds the two outer
> wrappers itself.

---

## State-file ownership

Who writes what. Every path below is a **default** — most are overridable via a
`Session` config key (noted where one exists).

| Path | Written by | Config key | Notes |
|---|---|---|---|
| `MISSION.md` | `mission.py` | `mission_path` | The **only** code path that writes it (`mission.py:9`). Leader-owned; user permission required per edit |
| `state/org_chart.json` | `org_model.py::OrgState.save` (`:110`) | `org_chart_path` | Loaded on a `--revisit` run (`:127`) |
| `state/checkpoint.json` | `checkpoint.py::WorkItemTracker` | `checkpoint_path` | Recovery state; a resume skips completed work items |
| `state/role_memory/*` | `llm.py::MemoryBackend.save_state` (`:271`) | `memory_dir` | Per-role isolated memory; `load_state` at `:305` |
| `pods/transcripts/*` | `pods.py::write_transcripts` | `pod_transcripts_dir` | Called from `dispatch_pods.py:258`; default at `:193` |
| `departments/<dept>/<DEPT>_POLICY.md` | `dispatch_context.py` (`generate_head_policies`, `:127`) | — | Authored in Phase 4, after the clarification pod |
| `departments/<dept>/<team>/<work>.md` | IC self-edits (`dispatch_edits.py:89`) | — | Bounded by `permissions.py` |
| `reports/evaluation/` | `history.py` (`:268`) | — | Phase 8 evaluation report |
| `archives/` | `history.py` (rotation) | `ARCHIVE_CAP_MB` | Oldest deleted first beyond the cap |

### `history/*.jsonl`

Two mechanisms write here.

**Via `HistoryStore._append`** (`history.py:78`) — rotation- and cap-managed:
`invocations`, `decision_journal`, `code_edits`, `code_volume`, `tool_calls`,
`stream`, `cycles`, `headcount`, `cycle_summaries`, `halt_events`,
`efficiency_metrics`.

**Written directly** (bypass `HistoryStore`, so not rotation-managed):

| File | Writer |
|---|---|
| `intake.jsonl` | `intake.py:105` |
| `mission_edits.jsonl` | `mission.py:182` |
| `org_events.jsonl` | `org_model.py:90` (real-time, a line per event) |
| `efficiency.jsonl` | `timing.py:46` (the running snapshot) |

`stream.jsonl` is capped per chunk (`log_stream`'s `max_chars`) — the uncapped
per-chunk log was ~23 MB per 91-minute run (`session.py:136-142`).

---

## Conventions worth knowing

- **Prompt text is a pure move.** Prompt strings live in `prompts/`, never
  inline in a phase module. Editing one inline breaks `tests/test_prompts.py`.
- **Malformed LLM output is envelope-validated in the backend chain**
  (`OpenAIBackend`), not in `session.py`.
- **`permissions.py` is a protected meta-rule.** No role may edit it, the
  mission, or the workspace boundary. It is the single source of truth for what
  any role may write.
- **Failures are visible, never silent.** A timeout raises
  `LLMTimeoutError`; a malformed output is retried once with a nudge
  (`dispatch_context._invoke_ic`); a failed IC propagates an upward report rather
  than being dropped.
- **The `dispatch.py` shim is deleted** (Epic 3.2 / defect D9; the tombstone was
  removed 2026-12-08). The Phase 4-6 helpers **and the `dispatch()` sequence**
  live in the `dispatch_*` siblings (`dispatch_common` is a re-export facade);
  production drives the phase modules directly (`session.py:990,1007,1025`) —
  import from `dispatch_common` (or the specific sibling).

---

## See also

- [`../ARCHITECTURE.md`](../ARCHITECTURE.md) — the phase→module→state table and
  the "where does behavior live" lookup.
- [`../org/README.md`](../org/README.md) — tier math and the rule checks.
- [`../roles/README.md`](../roles/README.md) — the role contract.
- [`../prompts/README.md`](../prompts/README.md) — prompt constants and naming.
- [`../observability/README.md`](../observability/README.md) — the dashboard.
- [`../tests/README.md`](../tests/README.md) — running the suite.