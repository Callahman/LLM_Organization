# AUDIT_FINDINGS — LLM Organization repo audit

> Living document. Findings are appended as stories in `AUDIT_PLAN.md` are
> completed. Each entry: what was checked, what was found, what was changed
> (commit ref), and open items.
>
> **Started:** 2026-12-04 (America/New_York)

## Index

| Epic | Status |
|---|---|
| 0 — Foundation | in progress |
| 1 — LLM readability | pending |
| 2 — Error removal | pending |
| 3 — Efficiency | pending |
| 4 — Refactoring & bloat | pending |
| 5 — Feature suggestions | pending |
| 6 — Final verification & handoff | pending |

---

## Epic 0 — Foundation

### Story 0.1 — Audit scope & baseline metrics ✅

- **Checked:** full repo inventory (79 in-scope files), per-file line counts,
  artifact counts, git-tracked surface.
- **Found:**
  - Repo is 19,281 lines (19,260 in-scope): Python 16,969 · Markdown 722 ·
    JS 935 · CSS 493 · HTML 109 · BAT 36.
  - `runtime/` (8,302 lines) is the core; `tests/` (6,367) and
    `observability/` (2,215) are the other large surfaces.
  - Only 11 top-level files are git-tracked; the runtime state
    (`state/role_memory/`, `org_chart.json`, `checkpoint.json`, `MISSION.md`,
    `departments/`, `pods/transcripts/`) is gitignored — **except
    `state/mission_draft.md`, which is intentionally tracked and was the
    contamination vector (Story 0.3)**.
  - `.venv` contributes 0 tracked files; `prompts/` is a leftover package
    whose `__init__.py` is 394 lines (Epic 4.2 candidate); `automations/` is
    empty; `archives/` is empty and missing its `.gitkeep` despite the
    gitignore pattern.
- **Changed:** `AUDIT_BASELINE.md` created with all metrics (code size, test
  baseline, artifact counts, git state, scope exclusions).
- **Open:** none.

### Story 0.2 — Test suite baseline ✅

- **Checked:** `python -m pytest tests/ -v --durations=20` (full suite).
- **Found:**
  - **322 passed, 0 failed, 0 skipped, 0 xfail in 15.48 s.** The suite is
    green at audit start — Story 2.1 ("fix failing tests") is therefore
    vacuous; Epic 2 focuses on static analysis, runtime error handling, and
    data integrity.
  - 1 warning, environmental: `PytestCacheWarning` on `.pytest_cache`
    (locked directory under the sandbox). Not a code defect; recorded as
    such in the baseline.
  - Slowest test is 4.19 s (`test_history.py::test_coordinated_timeout_caps_httpx_read`)
    — an intentional timeout test; the next tier (1.29–0.48 s) is pod and
    full-pipeline session tests. No accidental slowness.
- **Changed:** baseline recorded in `AUDIT_BASELINE.md` + `audit_baseline_tests.txt`.
- **Open:** test-suite performance (Epic 3.1) will re-measure against these
  durations.

### Story 0.3 — Working-tree reconciliation ✅

- **Checked:** `git status` + full `git diff` of all 10 modified files;
  classified every pending change; cleaned untracked junk.
- **Found:**
  - 9 of 10 modified files are intentional, tested work (suite green):
    - **"Fix 1"** (`tests/test_dispatch.py` + OpenAI backend path): a
      pure-prose model reply (no tool call, no JSON) now recovers a valid
      envelope and is reported as outcome `prose_recovered` instead of
      raising `OpenAIOutputError` with an `error` outcome.
    - **"Fix 2"** (`runtime/pods.py`, `runtime/dispatch_common.py`,
      `runtime/plan.py`): pod invoke failures are contained internally
      (`had_failure` / `failure_reason` flags, `invoke_failed` transcript
      entry) and surfaced as visible `pod_failed` / `headcount_pod_failed`
      org events instead of propagating.
    - **Observability** (`observability/*`): dashboard headcount rendering
      and SSE streaming work (frontend + backend).
  - **`state/mission_draft.md` was test-run contamination that destroyed
    the user's real mission draft.** HEAD holds the genuine draft
    ("$250/month business plan", `confidence=0.95 converged=True`); the
    dirty version was stub content ("build a data pipeline",
    `confidence=0.90 converged=False`). Mechanism confirmed:
    - `runtime/session.py:848` passes
      `state_dir=self.config.get("state_dir", "state")` into the Phase 1
      `run_intake` call — the default is the **relative** path `"state"`,
      resolved from the current working directory (the repo root).
    - `runtime/intake.py::_write_informal_draft` writes
      `state/mission_draft.md` by design (Phase 1 informal draft — NOT the
      top-level `MISSION.md`).
    - Most `tests/test_session.py` sessions pass only `history_dir` and no
      `state_dir` override, so they run against the repo's real `state/`
      dir. The "build a data pipeline" fixture appears in ~10 test files,
      matching the contaminated content exactly.
    - This is a **test-isolation defect and the root cause of the
      user-data destruction** → tracked as Epic 2.4 (data integrity /
      test isolation).
  - Untracked junk: `pytest_basetemp_1796418989018_508/` (pytest basetemp
    workaround from `conftest.py`) and `pytest_out.txt` — both un-ignored
    by `.gitignore` even though `conftest.py` intentionally creates them in
    the repo cwd (gitignore gap).
  - **Environment note (not a repo defect):** the DSH sandbox blocks
    writes to `.git/` under workspace-write (git metadata is protected
    from agent modification). Git write operations (restore/add/commit)
    therefore run unconfined with explicit approval. A Windows ACL repair
    was also required on `.git` (full-control grant for the signed-in
    user; backup + recovery command in `acl-recovery/`).
- **Changed:**
  - `git restore state/mission_draft.md` — user's real mission draft
    restored; the dirty stub version is NOT committed.
  - Deleted `pytest_basetemp_1796418989018_508/` and `pytest_out.txt`.
  - `.gitignore`: added `pytest_basetemp_*/` (closes the gap; does not
    break the documented pytest workaround).
  - 9 kept modified files + audit docs committed (commit ref below).
- **Open:**
  - Test-isolation fix (default relative `state_dir`) → Epic 2.4.
  - `acl-recovery/` directory (ACL repair backups) is untracked; keep or
    clean at handoff (Epic 6.2).
  - "Fix 1" / "Fix 2" have no doc/issue provenance — commit-message and
    documentation gap → Epic 6.2.
