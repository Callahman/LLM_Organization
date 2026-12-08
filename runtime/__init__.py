"""runtime — the session runtime that drives the pipeline.

The 8-phase model (authoritative; `run_session.py:33-42`): Phases **1–3 run
once**, Phases **4–8 iterate** for up to `MAX_ITERATIONS` passes
(`runtime/session.py:958`).

Modules, grouped by when they run:

**Entry points**
- `config` — reads the `.env` org-tuning knobs into the `Session` config dict
  (`load_config`); warns on unknown/unused keys so a typo is visible.
- `llm_api` — a real `LLMBackend` over an OpenAI-compatible chat endpoint
  (`OpenAIBackend`) + `make_backend()`, which selects the backend from the
  environment. Streaming, forced-tool structured output, bounded retries.

**Phase drivers**
- `intake` — Phase 1 (clarifying Q&A loop).
- `mission` — Phase 2 (mission codification + the user-approval flow).
- `org` — Phase 3 (org bootstrap + resourcing; `REQUIRED_DEPARTMENTS`). The chart
  **model** is `org_model`, the **operations** are `org_ops`; `org` itself is a thin
  backward-compat facade.
- `plan` — Phase 4 (leader decomposition + the per-department head workflow:
  policies, team decomposition, manager hiring).
- `staff` — Phase 5 (the per-team manager workflow: IC decomposition + hiring).
- `execute` — Phase 6 (the per-IC work + self-edits + pod triggers + upward
  report).
- `session` — the runtime that drives Phases 1–8, the BAU rule, escalation,
  and the Phase 8 self-improving loop. Phases 7 (evaluate) and 8 (decide) live
  here as `Session._evaluate_progress` / `Session._decide`.

**Shared across phases**
- `llm` — the `LLMBackend` interface + a deterministic offline `StubBackend`
  (what the tests use).
- `pods` — pod formation, conversation mechanics, decision artifacts,
  transcripts.
- `context` — per-role short-term memory + bounded prompt construction.
- `history` — audit trail, decision journal, rolling window, archives.
- `dispatch_common` — the shared Phase 4–6 helpers **plus `dispatch()`**, the thin
  Phase 4→5→6 sequence wrapper the tests drive. **Split 2026-12-08** into six
  siblings — `dispatch_orchestrate` (the `dispatch()` wrapper), `dispatch_reports`,
  `dispatch_context`, `dispatch_pods`, `dispatch_edits`, `dispatch_roles` — with
  `dispatch_common` kept as a re-export facade. `plan`/`staff`/`execute` are thin
  phase drivers over it, and `dispatch()` imports them lazily to avoid a circular
  import.
- `permissions` — the permission layer for agent self-modification. A protected
  meta-rule: no role may edit this module, the mission, or the workspace
  boundary.
- `coerce` — tolerant coercion of LLM structured outputs (a key arriving as the
  wrong type degrades visibly instead of raising `AttributeError`).
- `complexity` — thinking-budget routing: `classify_complexity` maps a task to
  a `Reasoning` level, `ThinkingBudget` bounds HIGH calls per session.
- `atomic` — file operations resilient to the DSH file sandbox (tmp + rename,
  with a direct-write fallback when the rename is denied).
- `paths` — repo-root path anchoring (`PROJECT_ROOT` + `anchored()`): the single
  source of truth every relative dir default resolves against, read at **call**
  time so the test fixture can repoint it.
- `efficiency` — the headcount/compute trade-off meter for the Phase 3–8 loop
  (wall-clock uptime is the key metric; `EFFICIENCY_FLOOR` triggers a visible
  efficiency action).

**Backend-chain wrappers** (transparent `LLMBackend` decorators). The full
chain, **outermost to innermost**, as assembled across `build_backend`
(`runtime/session.py:105-160`) and `Session.__init__` (`:164-210`):

    CheckpointBackend → TimingBackend → MemoryBackend
        → RoutingBackend → TimeoutBackend → raw (OpenAIBackend / StubBackend)

`build_backend` builds the inner four (`Memory(Routing(Timeout(raw)))`);
`Session.__init__` then wraps that in `TimingBackend` (`:195`) and finally
`CheckpointBackend` (`:205`, "outermost so every invoke is counted"). Each
wrapper delegates every other attribute, so the chain is transparent to callers.
- `timing` — per-role and per-department wall-clock time; appends to
  `history/efficiency.jsonl` for the dashboard's efficiency panel.
- `checkpoint` — work-item crash recovery (`WorkItemTracker` +
  `CheckpointBackend`), Phases 4–8; persists to `state/checkpoint.json` so a
  resume skips completed work items. Fires every
  `CHECKPOINT_EVERY_N_ACTIONS` invokes (default 5) plus at every phase boundary.
- `guard` — a bounded-retry wrapper for the operator-supplied user callbacks
  (`user_answer_fn`, `user_permission_fn`), Phases 1–2. A transient failure is
  retried, then escalated visibly — never a silent crash. (Not a backend
  wrapper; listed here because it is cross-cutting.)
"""