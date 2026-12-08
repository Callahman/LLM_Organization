# AUDIT_PLAN — LLM Organization repo audit

> **Status:** EXECUTING — Epic 0 complete (2026-12-04); Epics 1–6 in progress.
> **How to use:** Work top-down or pick any **story** independently — each story is
> self-contained and safe to run on its own. Check tasks off (`- [x]`) as you go.
> Every behavior change must keep the test suite green (Epic 0 baseline) and must
> not break the repo's core goal: a bounded, **auditable** 6-phase pipeline of LLM
> agents (intake → mission → org bootstrap → dispatch → synthesis → evaluation).

## Audit goals (from the request)

1. Make the repo more easily readable/understandable by an LLM agent.
2. Improve repo efficiency while maintaining the goal of the repo.
3. Remove errors.
4. Find opportunities to refactor and otherwise reduce code bloat.
5. Suggest additional features, e.g. better ways to track reporting during repo execution.

## Scope

**In scope (source + docs):**

| Area | Contents |
|---|---|
| `runtime/` | 25 modules, ~8.5k lines (session, dispatch, dispatch_common, llm_api, org, pods, plan, execute, staff, intake, history, llm, efficiency, permissions, complexity, config, context, checkpoint, timing, atomic, guard, coerce, …) |
| `org/` | `tiers.py` + `__init__.py` (tier math + rule checks) |
| `roles/` | `base.py`, `leader.py`, `worker.py` (role contracts) |
| `observability/` | `dashboard.py` + `web/` (`app.js` ~39.9 KB, `index.html`, `style.css`) |
| `prompts/` | `__init__.py` only (nearly empty — see Epic 4.2) |
| `tests/` | 34 test files, ~4.6k lines |
| Top level | `run_session.py`, `reset_org.py`, `verify_work.py`, `run_org.bat`, `conftest.py` |
| Docs | `README.md`, `SETUP.md`, `ADDRESSING_ISSUES.md`, `MISSION.md` |
| Config | `.env.example`, `.gitignore`, `requirements.txt` |

**Out of scope (exclude from all reads/edits):**

- `.venv/` (third-party; gitignored, 0 tracked files)
- `__pycache__/` (all locations), `.pytest_cache/`, `pytest_basetemp_*/`
- `.git/`
- Generated runtime state: `state/`, `history/`, `pods/transcripts/` (186 files),
  `pods/artifacts/`, `departments/`, `reports/`, `archives/` — *read* them only to
  validate schemas/integrity (Epic 2.4) or to measure artifact growth (Epic 3.4);
  never edit them as part of refactors.
- `.env` (secrets; gitignored)

## Baseline facts (measured at plan creation)

- Largest runtime modules: `dispatch_common.py` (1196), `session.py` (1055),
  `llm_api.py` (898), `org.py` (842), `pods.py` (643), `plan.py` (397),
  `execute.py` (321), `staff.py` (318), `intake.py` (301), `history.py` (295),
  `llm.py` (290), `efficiency.py` (277), `permissions.py` (265).
- Largest test files: `test_llm_api.py` (569), `test_dispatch.py` (480),
  `test_org.py` (452), `test_dashboard.py` (295), `test_pod_triggers.py` (260).
- Frontend: `observability/web/app.js` ~39.9 KB (single file), `style.css` ~12.4 KB.
- Working tree is **dirty**: modified `observability/dashboard.py`,
  `observability/web/{app.js,index.html,style.css}`, `runtime/dispatch_common.py`,
  `runtime/plan.py`, `runtime/pods.py`, `state/mission_draft.md`,
  `tests/test_dispatch.py`, `tests/test_observability_hooks.py`; untracked
  `pytest_basetemp_1796418989018_508/`, `pytest_out.txt`.
- README references `Organization_Outline.md` and `EXECUTION_CHECKLIST.md` —
  **neither exists** at repo root.
- `prompts/` contains only `__init__.py`, yet `ADDRESSING_ISSUES.md` names
  `prompts/__init__.py` as a file its plan edits.
- `automations/` is an empty directory not mentioned in the README layout.
- `reports/offloading/auto-send-daily-report.md` exists (a daily-report idea —
  see Epic 5.3).
- Python 3.11; core is stdlib-only; optional deps: `python-dotenv`, `httpx`, `pytest`.

---

# Epic 0 — Audit foundation (do first)

## Story 0.1 — Establish scope and exclusions ✅

- [x] Confirm the in/out scope tables above with the repo owner.
- [x] Write the exclusion list into a `pytest.ini`/`setup.cfg` note or this file so
      no audit step accidentally scans `.venv/`.
- [x] Record baseline metrics (module line counts, test file line counts, artifact
      file counts in `pods/transcripts/`, `state/`, `history/`) in a
      `AUDIT_BASELINE.md` (or a section of this file) for before/after comparison.

## Story 0.2 — Establish the test baseline ✅

- [x] Run the full suite: `python -m pytest tests/ -v --durations=20` and save the
      output to `AUDIT_BASELINE.md`.
- [x] Record pass/fail/skip/xfail counts and per-file durations.
- [x] Note the Python/pytest versions in use (`.venv` currently shows pytest
      8.4.1 and 9.1.1 caches — pin one).
- [x] If any test fails, log it as the seed of Epic 2.1 (do not fix here).

## Story 0.3 — Reconcile the working tree with HEAD ✅

- [x] Review each of the 10 modified files with `git diff` and classify:
      keep-and-commit / discard / split.
- [x] Decide the fate of untracked junk: `pytest_basetemp_1796418989018_508/`,
      `pytest_out.txt` (delete; add `pytest_basetemp_*/` to `.gitignore`).
- [x] End the story with a clean `git status` (only intentional changes remain).
- [x] Commit the audit plan + baseline docs.

---

# Epic 1 — LLM readability (Goal 1)

## Story 1.1 — Documentation accuracy

- [ ] Fix `README.md` references to the missing `Organization_Outline.md` and
      `EXECUTION_CHECKLIST.md` (restore the files, or reword the references).
- [ ] Update the README **Layout** section to match reality: add `prompts/`,
      `automations/` (or remove those dirs — Epic 4.2), `conftest.py`,
      `verify_work.py`, `run_org.bat`.
- [ ] Verify the README mermaid diagram against the code: entry points
      (`run_session.py` flags), the backend chain (`session.build_backend` vs
      `llm_api.make_backend` naming), state files, observability port.
- [ ] Verify `SETUP.md` steps against the actual repo (venv, deps, test command,
      backend wiring) and fix drift.
- [ ] Re-baseline `ADDRESSING_ISSUES.md`: mark each of the 3 issues
      implemented / partially implemented / still planned (several are likely
      touched by the dirty `pods.py`/`plan.py`/`dashboard.py` changes).

## Story 1.2 — Module-level documentation

- [ ] Add/refresh a one-paragraph module docstring for **all 25 `runtime/`
      modules**: purpose, responsibilities, key invariants, which pipeline phase
      uses it.
- [ ] Add `ARCHITECTURE.md` (or a section in README): a `runtime/` module map —
      which module does what in each of the 6 phases, plus the backend-chain
      call order (MemoryBackend → RoutingBackend → TimeoutBackend → raw).
- [ ] Document the entry points: `run_session.py` (`--interactive` /
      `--revisit` / `--dry-run`), `reset_org.py --yes`, `verify_work.py`,
      `run_org.bat`.
- [ ] Verify `conftest.py`'s docstring (DSH sandbox workarounds) is still accurate
      and cross-link it from `SETUP.md`.

## Story 1.3 — Configuration readability

- [ ] Cross-check every key in `.env.example` against `runtime/config.py`
      (and any direct `os.environ` reads): no undocumented knobs, no dead keys.
- [ ] Document the `LLM_BACKEND=api` vs `stub` selection and the
      `make_backend()` factory contract in one place.
- [ ] Verify `requirements.txt` is complete and each dependency is actually
      imported (core is stdlib-only by design — state that explicitly).

## Story 1.4 — Naming and identifier consistency

- [ ] Audit public function/class names for consistent style (e.g.
      `make_backend` vs `build_backend`; `log_headcount` vs `log_*` family).
- [ ] Check `runtime/__init__.py` (15 lines) for dead exports or missing re-exports.
- [ ] Fix any name that misleads an LLM reader about where behavior lives
      (e.g. a function named `dispatch` in two modules — see Epic 4.2 on
      `dispatch.py` vs `dispatch_common.py`).

---

# Epic 2 — Error removal (Goal 3)

## Story 2.1 — Test-suite failures

- [ ] Fix every failing test from the Epic 0 baseline (one commit per fix, with
      the failing output in the commit message).
- [ ] Investigate every skip/xfail: re-enable if the underlying issue is gone.
- [ ] Re-run the suite to a fully green baseline; record it in `AUDIT_BASELINE.md`.

## Story 2.2 — Static analysis

- [ ] Run `python -m compileall runtime org roles observability prompts tests
      run_session.py reset_org.py verify_work.py` (syntax sanity).
- [ ] Run `pyflakes` (or `ruff check`) over the in-scope tree; fix **all**
      warnings (undefined names, unused imports/vars).
- [ ] Optional: `mypy --no-error-summary runtime/` (or `--strict` on the small
      modules `org/`, `roles/`) — fix real type errors, ignore noise.

## Story 2.3 — Runtime error handling

- [ ] Audit exception handling in the backend chain (`runtime/llm_api.py`):
      timeouts, retries, fallbacks — no path should lose an in-flight call
      silently.
- [ ] Audit `runtime/atomic.py` write/rename fallbacks (conftest notes
      intermittent `os.replace` denial) — verify every fallback is total.
- [ ] Find and fix silent exception swallowing (bare `except:`,
      `except Exception: pass`) across `runtime/`.
- [ ] Verify checkpoint/restore error paths (`checkpoint.py`, `session.py`):
      a corrupt `state/checkpoint.json` must fail loudly, not corrupt state.

## Story 2.4 — Data integrity

- [ ] Validate `state/org_chart.json` (5.9 KB) against the schema
      `runtime/org.py` writes; fix writer or reader drift.
- [ ] Validate the 8 `state/role_memory/*.json` files against the MemoryBackend
      writer schema.
- [ ] Validate `history/last_tool_call.json` (and any `*.jsonl` if present)
      parses; confirm the `history/*.jsonl` audit-trail design (org_events,
      headcount, intake, mission edits) is actually being written during a run.
- [ ] Verify the **mission write-path invariant**: only the Phase 2 approval
      flow writes `MISSION.md` (grep for writes; see `test_intake_mission_unchanged.py`).

---

# Epic 3 — Efficiency (Goal 2)

## Story 3.1 — Test-suite performance

- [ ] Profile the suite per file (Epic 0.2 durations) and list the top-5 slowest
      tests with why (fixture cost? repeated tmp dirs? long stub scripts?).
- [ ] Reduce redundant fixture setup (shared session-scoped fixtures where safe).
- [ ] Optional: evaluate `pytest-xdist` for parallel runs (keep default serial).

## Story 3.2 — Runtime hot paths

- [ ] Profile `runtime/dispatch_common.py` (1196 lines): find repeated work
      (re-parsing, re-sorting, re-reading files per call).
- [ ] Profile `runtime/session.py` phase orchestration: find redundant state
      loads/saves between phases.
- [ ] Check `org.py`, `plan.py`, `staff.py` for O(n²) loops over
      agents/departments/roles; convert to dict lookups where the data size grows.
- [ ] Cache repeated file reads (history tails, state loads) where safe — never
      at the cost of audit-trail freshness.

## Story 3.3 — LLM-call efficiency (preserve auditable behavior)

- [ ] Audit RoutingBackend complexity routing: confirm the thinking budget is
      applied as intended and not doubling calls.
- [ ] Audit MemoryBackend per-role isolation: confirm it isn't re-sending
      redundant context each call.
- [ ] Check whether the **pod consensus early-stop** from `ADDRESSING_ISSUES.md`
      issue 1 is implemented (the dirty `pods.py` may contain it) — if not, it's
      the single biggest LLM-budget saver (pods currently burn full round budgets).
- [ ] Run a stub end-to-end session (`run_session.py --dry-run` or stub backend),
      count LLM calls per phase, and record the number in `AUDIT_BASELINE.md`
      (before/after for every story in this epic).

## Story 3.4 — Artifact and storage efficiency

- [ ] Address `pods/transcripts/` growth (186 files): implement/verify the
      README's promised size-capped rollover into `archives/`.
- [ ] Verify `archives/` rollover cap logic (dir is currently empty — the
      rollover may never have run).
- [ ] Add a cap/prune policy for `history/*.jsonl` (or document why unbounded is
      intended for the audit trail).
- [ ] Remove the empty `automations/` directory or document its purpose (Epic 4.2).

---

# Epic 4 — Refactoring & bloat reduction (Goal 4)

## Story 4.1 — Large-module decomposition

> One sub-effort per module. For each: define boundaries → move code → update
> imports → full test suite green → commit. Do **not** change behavior.

- [ ] `runtime/dispatch_common.py` (1196 lines): split into cohesive submodules
      (e.g. dispatch orchestration / report aggregation / pod-execution glue).
- [ ] `runtime/session.py` (1055 lines): extract phase modules (e.g. a
      `runtime/phases/` package: phase1_intake … phase6_evaluation) or a
      `phase_orchestrator.py`.
- [ ] `runtime/llm_api.py` (898 lines): separate backend wrappers
      (OpenAI/Stub/Memory/Routing/Timeout) from the `make_backend()` factory.
- [ ] `runtime/org.py` (842 lines): separate the org-chart model
      (dataclasses, schema, load/save) from bootstrap/hiring/cap logic.
- [ ] After each split, re-run Epic 2.2 static analysis on the new layout.

## Story 4.2 — Dead code & leftovers

- [ ] Investigate `prompts/` (only `__init__.py`): either restore the prompts
      module (ADDRESSING_ISSUES references it) or delete the package and update
      all references.
- [ ] Find unused functions/classes (pyflakes + manual review of the
      `runtime/` public API); delete or mark deprecated.
- [ ] Find unused config knobs (`config.py` reads vs `.env.example` vs actual
      usage sites); delete dead ones.
- [ ] Explain or remove `dispatch.py` (111 lines) vs `dispatch_common.py`
      (1196 lines) — two dispatch modules is a bloat smell.
- [ ] Remove leftover test artifacts from the tree (`pytest_basetemp_*/`,
      `pytest_out.txt`) and ignore them.
- [ ] Decide the fate of `automations/` (empty) and `verify_work.py`
      (keep + document, or fold into tests).

## Story 4.3 — Frontend bloat

- [ ] Analyze `observability/web/app.js` (~39.9 KB single file): identify
      unused code paths and duplicated logic; split into modules or trim.
- [ ] Verify the dashboard stdlib-only claim (`dashboard.py` imports) — it must
      stay dependency-free by design.
- [ ] Check `style.css` (~12.4 KB) for unused rules; trim.

## Story 4.4 — Test-suite bloat

- [ ] Map overlapping pod tests: `test_pods.py`, `test_execution_pods.py`,
      `test_pod_triggers.py`, `test_clarification_pods.py` — identify true
      duplicates vs distinct invariants.
- [ ] Map overlapping intake tests: `test_intake.py` vs
      `test_intake_mission_unchanged.py`.
- [ ] Consolidate duplicated fixture setup across test files (shared helpers in
      `tests/` or `conftest.py`).
- [ ] Rebalance coverage: `test_llm_api.py` (569 lines) vs small modules —
      add thin tests for under-covered modules, trim low-value assertions.

---

# Epic 5 — Feature suggestions: reporting & tracking (Goal 5)

> These are **proposals to build** (design first, then implement if approved).
> Each starts with a short design note in the commit/PR description.

## Story 5.1 — Per-session run summary

- [ ] Design a run summary written at session end (after Phase 6 / SessionResult):
      phases executed, LLM calls per phase, wall time per phase, pods run,
      roles hired, artifacts produced.
- [ ] Write it to `reports/evaluation/run-<timestamp>.md` (or `.json`) — a
      first-class, human- and LLM-readable artifact.
- [ ] Add a test that a stub run produces a valid summary.

## Story 5.2 — Real-time reporting tracking

- [ ] Verify the `headcount.jsonl` real-time ingestion from
      `ADDRESSING_ISSUES.md` issue 3 (the dirty `web/app.js` may render it now) —
      confirm or finish it.
- [ ] Add a dashboard view for `org_events` + `headcount` + `last_tool_call`
      (verify the dirty `dashboard.py` changes cover this).
- [ ] Make **upward reports** (head→leader, mgr→head) first-class auditable
      artifacts: structured `reports/` entries with sender/receiver/phase/timestamp
      (the leader never reads code — reports are the only channel; make them
      trackable).

## Story 5.3 — Daily report automation

- [ ] Read `reports/offloading/auto-send-daily-report.md` and assess the idea.
- [ ] Design an optional scheduler hook (Windows Task Scheduler entry or a
      `run_org.bat` flag) that produces a daily digest: history delta since last
      report, current org chart, mission progress, open issues.
- [ ] Keep it out of the core pipeline (operator-triggered only, to preserve the
      agent-write-locked observability boundary).

## Story 5.4 — Cost & efficiency telemetry

- [ ] Track token usage per LLM call (OpenAI backend returns `usage`; StubBackend
      can emit deterministic fake usage).
- [ ] Aggregate per role and per phase into the run summary (Story 5.1).
- [ ] Surface an efficiency view in the dashboard (calls/tokens over time).

## Story 5.5 — Mission progress tracking

- [ ] Add a structured progress log during Phase 5 synthesis: each mission
      success criterion → status (met / partial / unmet) + evidence pointer.
- [ ] Render it in the dashboard (mission view) and include it in the run summary.

---

# Epic 6 — Final verification & handoff

## Story 6.1 — Full regression

- [ ] Re-run the full test suite after all epics; compare pass/fail/durations
      against the Epic 0 baseline; log deltas in `AUDIT_BASELINE.md`.
- [ ] Re-run static analysis (Epic 2.2): zero new warnings.
- [ ] Run a stub end-to-end session and verify all artifacts (org chart,
      transcripts, history, run summary if built) are produced and valid.

## Story 6.2 — Documentation refresh & housekeeping

- [ ] Update `README.md` (layout, new features, any renamed modules).
- [ ] Update `ADDRESSING_ISSUES.md` final status for all 3 issues.
- [ ] Final git housekeeping: clean tree, one commit per story, tags or a
      `AUDIT_REPORT.md` summarizing before/after metrics.
