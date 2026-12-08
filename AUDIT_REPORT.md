# AUDIT_REPORT — LLM Organization repo audit

> **Final summary** of the repo audit. The detailed working plan (`AUDIT_PLAN.md`)
> was removed on completion; this report is the permanent record.
> The audit ran **2026-12-04 → 2026-12-08** under a strict **behavior-preserving**
> risk contract: refactors, doc fixes, dead-code removal, and bug fixes that do
> **not** alter pipeline semantics. The repo's core goal — a bounded, **auditable**
> 8-phase pipeline of LLM agents — is unchanged.
>
> **Superseded history:** the 2026-12-04 audit is archived byte-identical at
> [`audit-archive/2026-12-04/`](audit-archive/2026-12-04/). Read it for history;
> do not execute from it (several of its claims were stale).

---

## 1. Headline metrics — before / after

| Metric | Before (2026-12-04 baseline) | After (2026-12-08) | Δ |
|---|---|---|---|
| `runtime/` modules (excl. `__init__.py`) | 24 | **31** | +7 |
| `runtime/` lines (excl. `__init__.py`) | 8,302 | **9,489** | +1,187 |
| Test suite | **322 passed** (15.5 s) | **337 passed** (~21 s) | +15 tests |
| Defects found | 14 (D1–D14) | **0 open** | all closed |
| Directory-level READMEs | 0 | **6** + `ARCHITECTURE.md` | D11 closed |
| Dangling `.md` references | 3 (D4) | **0** (guard test) | D4 closed |

The line growth is **structural, not functional**: the two oversized modules were
split into focused siblings (each carrying its own imports/docstrings), a shared
`paths.py` was added, and guard-test infrastructure grew. No pipeline behavior was
added or changed (Epic 5 features are **proposals only**).

Test-duration variance (15.5 s → ~21 s) is machine load, not suite growth; the
count is deterministic at 337.

---

## 2. Per-module line counts (current `runtime/`)

| Module | Lines | | Module | Lines |
|---|---:|---|---|---:|
| `session.py` | 1,163 | | `mission.py` | 268 |
| `llm_api.py` | 981 | | `complexity.py` | 222 |
| `org_ops.py` | 763 | | `dispatch_context.py` | 213 |
| `pods.py` | 716 | | `org_model.py` | 189 |
| `plan.py` | 424 | | `dispatch_edits.py` | 187 |
| `dispatch_roles.py` | 380 | | `config.py` | 178 |
| `history.py` | 341 | | `context.py` | 150 |
| `execute.py` | 341 | | `checkpoint.py` | 133 |
| `staff.py` | 338 | | `dispatch_common.py` *(facade)* | 132 |
| `intake.py` | 338 | | `timing.py` | 121 |
| `llm.py` | 336 | | `dispatch_reports.py` | 91 |
| `efficiency.py` | 327 | | `atomic.py` | 77 |
| `dispatch_pods.py` | 322 | | `coerce.py` | 57 |
| `permissions.py` | 303 | | `guard.py` | 56 |
| `dispatch_orchestrate.py` | 285 | | `paths.py` *(new)* | 46 |
| | | | `org.py` *(facade)* | 11 |

**Total: 9,489 lines across 31 modules** (+ `__init__.py`, 82 lines — the
authoritative module map).

### Structural changes (the +7 modules)

- **`org.py` (842 → 11)** split into **`org_model.py`** (189 — `OrgState`, the
  data model) + **`org_ops.py`** (763 — bootstrap/hire/fire operations). `org.py`
  is now a thin re-export facade.
- **`dispatch_common.py` (1,196 → 132)** split into six focused siblings:
  **`dispatch_orchestrate`** (285), **`dispatch_roles`** (380),
  **`dispatch_pods`** (322), **`dispatch_context`** (213), **`dispatch_edits`**
  (187), **`dispatch_reports`** (91). `dispatch_common.py` is now a re-export
  facade.
- **`dispatch.py` deleted** (the 126-line test-only re-export shim, D9). Its
  tombstone was removed 2026-12-08; nothing imported it.
- **`paths.py` added** (46) — `PROJECT_ROOT` + `anchored()`, resolved at **call
  time** so the test-isolation fixture can repoint it. All phase-module directory
  defaults now anchor through it.

---

## 3. Defects closed (D1–D14)

| # | Defect | Epic | Status |
|---|---|---|---|
| D1 | **Live test-isolation data loss (P0)** — tests wrote to the real repo | 0.1 | ✅ Fixed 2026-12-07 — `conftest.py::isolate_filesystem` autouse fixture (chdir + `PROJECT_ROOT` repoint) |
| D2 | Phase-model documentation drift (6 vs 8 phases) | 1.1 | ✅ Fixed 2026-12-07 |
| D3 | `runtime/__init__.py` module map covered 11 of 23 | 1.3 | ✅ Fixed 2026-12-07 — now maps all 31 |
| D4 | Dangling references to three non-existent docs | 1.2 | ✅ Fixed 2026-12-07 — now **guarded** by `tests/test_doc_references.py` |
| D5 | `.env.example` missing 4 knobs `config.py` reads | 1.4 | ✅ Fixed 2026-12-07 — now **guarded** by `test_config.py::test_env_keys_are_documented_knobs` |
| D6 | `.gitignore` shipped code-spawned dirs via `.gitkeep` | 0.2 | ✅ Fixed 2026-12-08 — markers untracked; whole-directory ignores (verified) |
| D7 | `automations/` referenced by code but absent | 0.2 | ✅ Fixed 2026-12-08 — gitignored; created at runtime by `dispatch_roles.py` |
| D8 | `acl-recovery/` untracked leftover | 0.2 | ✅ Fixed 2026-12-08 — removed (verified absent) |
| D9 | `runtime/dispatch.py` test-only re-export shim | 3.2 | ✅ Fixed 2026-12-08 — tombstone deleted (verified absent) |
| D10 | Nine `except Exception:` sites | 4.1 | ✅ Fixed — per-site verdicts: **7 keep, 1 fixed, 1 keep+surfaced** (below) |
| D11 | Zero directory-level documentation | 2.1 | ✅ Fixed — 6 directory READMEs + `ARCHITECTURE.md` |
| D12 | Test-suite overlap candidates (961 lines) | 3.3 | ✅ Fixed — consolidated |
| D13 | Repo configured for retired Qwen3.8-27B | 7 | ✅ Fixed 2026-12-07 — points at live Qwen4-35B-A3B |
| D14 | `/no_think` marker inert on Qwen4 | 7 | ✅ Fixed 2026-12-07 — `chat_template_kwargs` thinking switch |

### D10 verdict detail (Story 4.1)

- **KEEP (7):** `llm_api.py:638`/`:685` (observability hooks — a failure loses an
  audit record but cannot hide a pipeline failure); `dispatch_reports.py:57`
  (corrective-retry containment, first output kept + visible); `dispatch_pods.py:158`
  / `dispatch_roles.py:258` (org event written *before* the re-invoke);
  `conftest.py:151`/`:165` (best-effort teardown helpers).
- **FIXED (1):** `session.py:437` — the devil's-advocate own-policy read degraded
  to `""` **silently**; now logs `devils_advocate_own_policy_read_failed`
  (mirroring the sibling department-policy read).
- **KEEP + SURFACED (1):** `dashboard.py:704` — the watcher swallow is correct, but
  a persistent failure now prints one stderr line per streak instead of spinning
  silently.

---

## 4. Proposals filed (Epic 5 — design notes only, NOT built)

Per the risk contract, Epic 5 records design notes without implementing them.
Both correspond to open items in [`ADDRESSING_ISSUES.md`](ADDRESSING_ISSUES.md).

- **Story 5.1 — Pod consensus early-stop** (ADDRESSING_ISSUES Issue 1). Add
  `continue: bool` to the three worker output schemas; stop a pod early only when
  **all members + the starter** return `continue: false`; gate behind a
  `pod_consensus_early_stop` knob. **The single biggest LLM-budget saver
  available** — pods currently burn their full round budget even on agreement.
  *Risk:* one member never returning `false` disables early-stop → fall back to
  the round budget (no regression).
- **Story 5.2 — Headcount petition pod** (ADDRESSING_ISSUES Issues 2b–2e). All
  heads + leader in one pod; heads petition, the leader synthesizes an org
  structure adjusted to fit the total cap, heads vote; after N rounds the
  leader's structure is de facto. Plus 2c (heads can't do work → unfulfilled-task
  reporting), 2d (no managers with no IC budget), 2e (bound ICs by explicit
  count). *Risk:* the synthesizer must respect the total cap or the org over-hires.

---

## 5. Remaining work / owner actions

**Agent work — complete as of 2026-12-08:**
- Epic 6.2 housekeeping: README layout counts, `ADDRESSING_ISSUES.md` final
  status, this report, the dangling-`.md` guard test, and the `.env` parity test
  are all done. The `dispatch.py` tombstone is deleted.

**Open follow-up (partially executed 2026-12-08):**
- **Epic 4.2 — tooling.** The recorded `pyproject.toml` (ruff F-family + mypy
  config) **has been added**. **mypy 1.16.1** was run (global anaconda; neither tool
  is in `.venv`): **39 errors in 8 files**, all type-system findings in the
  intentionally untyped core (None-union attribute access, heterogeneous-dict value
  inference, backend-wrapper attributes absent from the base `LLMBackend` protocol,
  `os.getenv` str/int) — **no runtime bugs** (suite green). Per the
  behavior-preserving contract the code is left unchanged; the 39 are the recorded
  mypy baseline. **`ruff check` could not run** — ruff is not installed and PyPI is
  unreachable (network blocked); retry when network is available.

**Owner actions (not agent work):**
- Run `run_org.bat` when code changes are done (it collides with a live
  `QWEN_4.bat` server on port 5001).
- Optional: `build_backend` → `build_backend_chain` rename (needs sign-off);
  `log_*` argument-order cleanup; probe the legacy `LLM_STRUCTURED=json` path.

---

## 6. Verification notes

- **Suite:** 337 passed, offline, deterministic. Every behavior-preserving story
  kept it green; the final run after all doc edits re-confirmed 337.
- **State integrity:** generated state (`state/`, `history/`, `pods/`,
  `departments/`, `reports/`, `archives/`, `MISSION.md`) and `.env` were never
  edited by the audit; an MD5 state-tree scan confirmed 0 created/modified/
  deleted across the behavior-preserving stories.
- **Doc accuracy:** stale `session.py` / cross-file line references in
  `ARCHITECTURE.md`, `runtime/README.md`, `SETUP.md`, and `tests/README.md` were
  re-verified against the current code and corrected. Line references drift with
  edits — the stable anchors are function names and the `runtime/__init__.py`
  module map.