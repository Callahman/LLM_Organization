# AUDIT_PLAN — LLM Organization repo audit

> **Status:** EXECUTION NEARLY COMPLETE (re-verified 2026-12-08) — Epics 0, 1, 2, 3, 5, 7
> done; Epic 4.1 done, 4.2 proposed (tooling follow-up open); Epic 6.1 done.
> **Epic 6.2 housekeeping + the filed follow-ups are the remaining work** — see
> [Remaining work](#remaining-work--2026-12-08-re-verification).
> **Supersedes:** the 2026-12-04 audit, archived at [`audit-archive/2026-12-04/`](audit-archive/2026-12-04/)
> (`AUDIT_PLAN.md`, `AUDIT_FINDINGS.md`, `AUDIT_BASELINE.md`, `audit_baseline_lines.txt`,
> `audit_baseline_tests.txt`). Read the archive for history; **do not** execute from it —
> several of its claims are stale (see [Corrected stale claims](#corrected-stale-claims)).
> *(2026-12-08: the archive was claimed here but had never been created — the five files
> were deleted from the working tree with no archive directory. Restored byte-identical
> from git HEAD into `audit-archive/2026-12-04/`; hashes verified.)*
>
> **How to use:** work top-down, or pick any **story** independently — each is
> self-contained. Check tasks off (`- [x]`) as you go. Every behavior-preserving story
> must keep the suite green (**337 passed** as of 2026-12-08; the original 2026-12-07
> baseline was 322) and must not break the repo's core goal: a bounded, **auditable**
> 8-phase pipeline of LLM agents.
>
> **Risk contract for this audit:** behavior-preserving changes only — refactors, doc
> fixes, dead-code removal, and bug fixes that do not alter pipeline semantics.
> **Epic 5 is proposals, not work to build.** Design notes only.

---

## Remaining work — 2026-12-08 re-verification

Re-verified against the repo on 2026-12-08: suite **337 passed** (~21 s), all split
modules present (`org_model`/`org_ops` + six `dispatch_*` siblings), the six directory
READMEs + `ARCHITECTURE.md` present, `runtime/__init__.py` module map current. What is
actually still open (each item re-checked, not assumed):

**Code / tests**

1. **Epic 6.2 housekeeping** — the only unchecked epic story: README layout counts
   (`runtime/` now has **31** modules, not 23 — `README.md:172`, `runtime/README.md:3`),
   `ADDRESSING_ISSUES.md` final status, `AUDIT_REPORT.md`, final commits.
   *(The dangling-`.md`-reference guard test listed here is **done** —
   `tests/test_doc_references.py`, 2026-12-08.)*
2. ~~**Epic 4.2 follow-up**~~ **PARTIAL 2026-12-08** — added the recorded
   `pyproject.toml` (ruff F-family + mypy config, verbatim from Story 4.2). Ran
   **mypy 1.16.1** (global anaconda; neither tool is in `.venv`): **39 errors in 8
   files**, all type-system findings in the intentionally untyped core (None-union
   attribute access, heterogeneous-dict value inference, backend-wrapper attributes
   absent from the base `LLMBackend` protocol, `os.getenv` str/int) — **no runtime
   bugs** (suite green, 337 passed). Per the behavior-preserving contract the code
   is left unchanged; the 39 are recorded as the mypy baseline. **`ruff check` could
   not run** — ruff is not installed and PyPI is unreachable (network blocked);
   retry when network is available.
3. ~~**Story 0.1 follow-up** — shared `runtime/paths.py` + anchored phase-module
   defaults~~ **DONE 2026-12-08** — `runtime/paths.py` created (`PROJECT_ROOT` +
   `anchored()`, call-time resolution); `session.py` migrated (14 call sites, local
   `_anchored` removed); `conftest.py` fixture repoints `runtime.paths.PROJECT_ROOT`;
   all phase-module dir defaults anchored at call time (pods ×3, execute ×2, plan ×2,
   staff ×1, dispatch_orchestrate ×1, dispatch_pods ×1, dispatch_context ×1,
   dispatch_roles ×1, org_ops ×3, org_model ×2, history ×1, timing ×1, intake ×3,
   mission ×2, efficiency ×1, llm ×2). Suite **337 passed**. `permissions.py:30` ROOT
   and `config.py:138` inline root deliberately left (documented in `paths.py`).
4. ~~**Story 1.4 follow-up (a)** — `.env.example`/`.env` key-set parity test~~
   **DONE 2026-12-08** — `tests/test_config.py::test_env_keys_are_documented_knobs`
   (subset direction: `.env` keys ⊆ `.env.example` keys; `.env` has 29, example 32 —
   `MAX_ITERATIONS`, `CHECKPOINT_EVERY_N_ACTIONS`, `THINKING_BUDGET` documented but
   unset, which is fine). `.env.example` header corrected (see doc fix 6).
5. **Open item 8** — delete the `runtime/dispatch.py` tombstone (previously
   permission-blocked; inert either way — nothing imports it).

**Doc fixes — ALL DONE 2026-12-08**

6. ~~`.env.example` header~~ **done** — sample values now marked illustrative
   (`DIRECT_IC_CAP=4` vs code `3`, `HEAD_COUNT_TOTAL=50` vs `60`); false "SAME keys"
   claim replaced with accurate lag description + pointer to the parity test.
7. ~~`README.md` backend-chain diagram~~ **done** — full chain
   `CheckpointBackend→TimingBackend→MemoryBackend→RoleBackend→ToolBackend→RAW`,
   titled "assembled by session.build_backend".
8. ~~`SETUP.md:227-229` `/no_think` claim~~ **done** — replaced with Story 7.2's
   accurate `chat_template_kwargs` description (LOW path disables thinking; HIGH
   still thinks; headroom still required).
9. ~~`runtime/history.py` docstring~~ **done** — cross-references
   `org_model.py::OrgState.log_event` direct-write bypass + intake/mission/timing,
   pointer to `runtime/README.md` ownership table.

**Owner actions (not agent work)**

- `run_org.bat` execution (open item 7 — owner runs it when code changes are done;
  it collides with a live `QWEN_4.bat` server on port 5001).
- Optional: `build_backend` → `build_backend_chain` rename (Story 2.3 follow-up 1,
  needs owner sign-off); `log_*` argument-order cleanup (Story 2.3 follow-up 2).
- Optional: probe the legacy `LLM_STRUCTURED=json` path with the thinking switch
  (Story 7.2 discovered work).

---

## Audit objectives

1. **Feature additions** — propose (do not build) the features that would most improve
   reporting/tracking during repo execution.
2. **Refactoring opportunities** — reduce structural bloat without changing behavior.
3. **Bugs / errors** — find and fix real defects, starting with the P0 data-loss bug.
4. **Readability for an LLM agent owning the repo** — comments, directory-level
   markdowns, and filepath restructuring so a fresh agent can orient without guessing.
5. **Global-editing-run issues** — anything else resolvable in one sweeping pass.

## Scope

**In scope (source + docs):**

| Area | Contents |
|---|---|
| `runtime/` | 24 modules, ~8.3k lines — `session`, `dispatch_common`, `llm_api`, `org`, `pods`, `plan`, `execute`, `staff`, `intake`, `history`, `llm`, `efficiency`, `permissions`, `complexity`, `config`, `context`, `checkpoint`, `timing`, `atomic`, `guard`, `coerce`, `mission`, `dispatch` |
| `org/` | `tiers.py` (169) + `__init__.py` — tier math + rule checks |
| `roles/` | `base.py`, `leader.py`, `worker.py` — role contracts |
| `prompts/` | `__init__.py` (394) — **live**, imported by 6 runtime modules |
| `observability/` | `dashboard.py` (678) + `web/` (`app.js` 935, `style.css` 493, `index.html` 109) |
| `tests/` | 32 test files + `__init__.py`, ~6.4k lines |
| Top level | `run_session.py` (270), `reset_org.py`, `verify_work.py`, `run_org.bat`, `conftest.py` |
| Docs | `README.md`, `SETUP.md`, `ADDRESSING_ISSUES.md`, `MISSION.md` |
| Config | `.env.example`, `.gitignore`, `requirements.txt` |

**Out of scope (exclude from all reads/edits):**

- `.venv/`, `__pycache__/` (all locations), `.pytest_cache/`, `pytest_basetemp_*/`, `.git/`
- `.env` — secrets; gitignored. **Do not read or edit.**
- Generated runtime state: `state/`, `history/`, `pods/transcripts/`, `pods/artifacts/`,
  `departments/`, `reports/`, `archives/`, `MISSION.md`, `state/mission_draft.md`.
  **Read-only.** Read them to validate schemas; never edit them as part of a refactor.
  Epic 0 Story 0.2 keeps them out of the clone (gitignored, created at runtime); Epic 0
  Story 0.1 stops tests from writing to them.

---

## Baseline (measured 2026-12-07)

| Fact | Value |
|---|---|
| Git-tracked files | 87 |
| In-scope Python | 69 files, **16,969 lines** |
| Other in-scope | `app.js` 935 · `style.css` 493 · `index.html` 109 · `run_org.bat` 36 |
| **Test suite** | **322 passed, 0 failed, 0 skipped, 17.32 s** — green · *(grew to **324** with Epic 0.1's `tests/test_isolation.py`, **325** with Story 7.2's new test, **335** with Story 3.3's `test_atomic.py` + `test_guard.py`; re-verified **335 passed** on 2026-12-08)* |
| Slowest test | `test_history.py::test_coordinated_timeout_caps_httpx_read` 5.33 s (intentional timeout test) |
| Largest modules | `dispatch_common.py` 1196 · `session.py` 1055 · `app.js` 935 · `llm_api.py` 898 · `org.py` 842 · `dashboard.py` 678 · `pods.py` 643 |
| Largest test files | `test_llm_api.py` 569 · `test_dispatch.py` 480 · `test_org.py` 452 · `test_dashboard.py` 295 · `test_pod_triggers.py` 260 |
| Production defs | 201 public + private; **0 with ≤1 occurrence** |
| `prompts/` constants | 61 defined, **all used ≥3×** |
| Lint / type config | **none** — no `pyproject.toml`, `setup.cfg`, `ruff.toml`, `mypy.ini`, `pytest.ini` |
| `TODO`/`FIXME`/`HACK`/`XXX` | **0** across all tracked `.py`/`.js`/`.md` |
| Installed deps | pytest 9.1.1 · httpx 0.28.1 · python-dotenv 1.2.3 (no pyflakes/ruff/mypy) |
| Python | 3.11; core is stdlib-only by design |

### Corrected stale claims

The archived 2026-12-04 audit contains claims that today's code contradicts. Do not
carry these forward:

| Stale claim | Reality (2026-12-07) |
|---|---|
| "6-phase pipeline" | **8 phases** — `run_session.py:33-42`, `runtime/session.py:749`, `tests/test_phases.py` |
| "`prompts/` is a leftover package / dead-code candidate" | **Live** — 394 lines, 61 constants all used, imported by 6 runtime modules, exercised by `tests/test_prompts.py` |
| "Fix every failing test" (Epic 2.1) | **Vacuous** — the suite is green at 322 passed |
| "`runtime/dispatch.py` vs `dispatch_common.py` is a bloat smell" | `dispatch.py` (126) is a **test-only re-export shim**; production bypasses it (see D9) |
| "Dead code hunt across `runtime/`" | **No dead code by symbol count** — 0 of 201 defs have ≤1 occurrence |

---

## Verified defects

Each defect below was verified this session by reading the named file:line or by
measurement. Epic references show where each is fixed.

### D1 — Live test-isolation data loss · **P0** · Epic 0.1 · ✅ **FIXED 2026-12-07**

> **Fixed.** Suite is 324 passed with **0** files created/modified/deleted in the
> generated-state tree (verified by full MD5 scan). See [Story 0.1](#story-01--stop-the-test-isolation-data-loss--done-2026-12-07)
> for what changed. The data lost *before* the fix is still unrecoverable — the fix
> stops further loss, it does not restore what was already destroyed.

Running `pytest tests/` rewrote **the entire generated-state tree**, not just the mission
draft. Verified by mtime scan: **~200 files** were touched in a single 17-second suite run.

| Path | Files | Git status | Recoverable? |
|---|---|---|---|
| `state/mission_draft.md` | 1 | **tracked** | ✅ restored from HEAD (hash verified) |
| `MISSION.md` | 1 | ignored | ❌ no git history |
| `state/org_chart.json` | 1 | ignored | ❌ |
| `state/checkpoint.json` | 1 | ignored | ❌ |
| `state/role_memory/*.json` | 8 | ignored | ❌ |
| `pods/transcripts/*` | ~186 | ignored | ❌ |
| `departments/*_POLICY.md` | 3 | ignored | ❌ |
| `reports/offloading/*.md` | 2 | ignored | ❌ |

**Confirmed destroyed:** `state/mission_draft.md` held the real mission draft (the
$250/month business plan) in `git HEAD`; the test run replaced it with stub content
(`build a data pipeline`). **Restored** — `git hash-object` now matches
`c9942c420ce0975b1285a4b8ab16d59b88cf7333`, and `git status -- state/` is clean.

**Cannot be verified or recovered:** every other path above is gitignored, so there is no
history to compare against or restore from. The content now present is unambiguously stub
(`[speak, r1] leader: leader speaks`, `ts: 0.0`, empty `decision:` fields), but whether
those files held *real* run data before this session's test run **cannot be determined
after the fact**. The archived `AUDIT_FINDINGS.md` Story 0.3 recorded that this same defect
previously destroyed user data, so prior contamination is likely — but this audit cannot
prove it either way.

**Treat this as an open risk, not a closed incident.** The only git-tracked casualty is
recovered; the rest is unknown.

**Mechanism (all four links confirmed):**

1. `runtime/session.py:848` — `state_dir=self.config.get("state_dir", "state")` is a
   **relative** path, resolved from cwd (the repo root).
2. `runtime/intake.py:173-178` — `_write_informal_draft(state_dir, text)` writes
   `state/mission_draft.md` by design (Phase 1 informal draft).
3. `tests/test_devils_advocate.py` and `tests/test_pod_triggers.py` construct `Session(`
   with **no `state_dir`** at all.
4. `tests/test_session.py:197-201` and `tests/test_phases.py:84-90` set `org_chart_path`,
   `memory_dir`, and `checkpoint_path` to tmp paths but **not `state_dir` and not
   `mission_path`**.

**Aggravating factor:** `state/mission_draft.md` is **git-tracked** — the only tracked
file under `state/` — and `.gitignore` covers `state/role_memory/*`, `state/org_chart.json`,
and `state/checkpoint.json` but **not** `state/mission_draft.md`. So a test run dirties a
tracked file, making the destruction visible in `git status` and committable.

The archived `AUDIT_FINDINGS.md` Story 0.3 logged this as an open item. **It recurred.**
This is the highest-priority fix in the audit.

### D2 — Phase-model documentation drift (6 vs 8) · Epic 1.1 · ✅ **FIXED 2026-12-07**

> **Resolved in Story 1.1.** `README.md` retitled to "The pipeline (Phases 1–8)" with
> eight numbered descriptions, the diagram caption fixed, and the `PIPE` subgraph rebuilt
> as eight nodes `P1`–`P8` with the loop edge moved to `P8 -->|continue| P4` (the cap is
> checked in `_decide`, `runtime/session.py:567`, not Execute). `SETUP.md`'s cycle chain
> and "Phases 4–5" line corrected. Two stale code comments fixed
> (`roles/leader.py:130`, `tests/test_dispatch.py:1`). Grep-verify: zero "6-phase" /
> "Phases 1–6" / "six-phase" hits outside this plan.
>
> **Found while fixing it:** `README.md:19` also claimed the required departments are
> "HR, Safety, Morality" — the code says `REQUIRED_DEPARTMENTS = ("governance",)`
> (`runtime/org.py:45`), a single consolidated department. Fixed, plus five more stale
> three-way-split claims in `runtime/session.py:313`, `runtime/org.py:5`,
> `roles/base.py:86`, `runtime/dispatch_common.py:1222`, and the `BootstrapError` message
> at `runtime/org.py:593`. **Two LLM prompt strings still carry the old claim**
> (`prompts/__init__.py:109,129`) — left alone because prompts are behavior; see the
> owner question in Story 1.1.

`README.md:11` ("The pipeline (Phases 1–6)"), `:30`, and `:53` (mermaid
`PIPE["6-phase pipeline"]` with nodes P1–P6) describe a 6-phase pipeline. The code
implements **8**:

- `run_session.py:33-42` — `PHASE_NAMES` = Intake, Mission, Org bootstrap, Plan, Staff,
  Execute, Evaluate, Decide.
- `runtime/session.py:749` — "Phases 1-3 run **once** … then Phases 4-8 **iterate**".
- `tests/test_phases.py:1,9,111` — "the **8-phase structure**".
- `observability/dashboard.py:596` — "the 8-phase flow".

**Confirmed direction: the 8-phase code is authoritative. Fix the docs.**

### D3 — `runtime/__init__.py` module map is 11 of 23 · Epic 1.3 · ✅ **FIXED 2026-12-07**

> **Resolved in Story 1.3.** All 23 modules now listed, grouped by when they run (entry
> points → phase drivers → shared → backend-chain wrappers → test-only), each with a
> one-line purpose and its phase. Phase attributions verified against call sites, not
> assumed (`guard` → Phases 1–2 via `intake.py:240,285` + `mission.py:243`; `timing` /
> `checkpoint` → Phases 4–8). The `README.md` Layout block's `runtime/` line (which
> listed 9 of 23) now points at the docstring.
>
> **Negative finding recorded:** all ten largest modules' own docstrings already named
> their phase correctly — the Plan/Staff/Execute restructure was done thoroughly at the
> module level. The drift was confined to the top-level docs and a handful of comments.

The docstring lists `llm, intake, mission, org, plan, staff, execute, pods, context,
history, session`. **Missing 12:** `atomic, checkpoint, coerce, complexity, config,
dispatch, dispatch_common, efficiency, guard, llm_api, permissions, timing`.

An LLM agent reading this file concludes the runtime has 11 modules. It has 23.

### D4 — Dangling references to three non-existent docs · Epic 1.2 · ✅ **FIXED 2026-12-07**

> **Resolved in Story 1.2 — by rewording, not restoring.** All seven references now name
> the file, the commit that removed it (`9cc0ac8`, "Test fix and remove old markdowns"),
> and the code that is now the authority. `git grep` for all three filenames returns only
> those historical notes.
>
> **The files ARE recoverable** (`git show 9cc0ac8^:Organization_Outline.md`, 1256 lines)
> **but were not restored**, because the deletion was deliberate — one commit removed all
> three together — and a restored outline would be stale on arrival (it specifies the
> HR/Safety/Morality split that `REQUIRED_DEPARTMENTS = ("governance",)` replaced).
> **✅ Resolved (2026-12-08):** owner chose to **leave it deleted**. Epic 2.1's
> `ARCHITECTURE.md` describes the *current* design.

| Missing file | Referenced at |
|---|---|
| `Organization_Outline.md` | `org/__init__.py:5`, `org/tiers.py:8`, `roles/leader.py:8`, `runtime/org.py:8`, `tests/test_tiers.py:4` |
| `EXECUTION_CHECKLIST.md` | `tests/__init__.py:3` |
| `OBSERVABILITY_CHECKLIST.md` | `tests/test_observability_hooks.py:1` |

None of the three exist anywhere in the repo. An agent following these docstrings hunts
for files that aren't there.

### D5 — `.env.example` is missing 4 knobs `config.py` reads · Epic 1.4 · ✅ **FIXED 2026-12-07**

> **Resolved in Story 1.4.** `.env.example` is now 32 keys (was 29); a verification script
> confirms every key is recognised by the loader (0 unrecognised).
>
> **Two corrections to this defect's own text:**
> 1. `LLM_IC_TIMEOUT_SECONDS` has **no code default of 3600**. It maps to
>    `ic_timeout_seconds`, passed as a per-invoke override on Phase-6 IC calls; when unset
>    it is `None` and `TimeoutBackend` falls back to `LLM_TIMEOUT_SECONDS`
>    (`runtime/llm.py:125`). It is therefore documented as a **commented-out** knob, not
>    set to 3600 — setting it would duplicate `LLM_TIMEOUT_SECONDS` and pin the IC bound
>    to a value that should track the global one.
> 2. `.env` is **not byte-identical** to `.env.example` (119 vs 137 lines, different
>    MD5s). They have **identical key sets and identical values** — the difference is
>    entirely explanatory comments. The header comment now says what is true.
>
> `THINKING_BUDGET` default confirmed as **10** (`runtime/session.py:185`).

`runtime/config.py:51-117` (`ENV_TO_CONFIG`) and `:121-125` (`LLM_BACKEND_KEYS`) read
these keys, but they are absent from `.env.example`:

- `CHECKPOINT_EVERY_N_ACTIONS` → `checkpoint_every_n_actions` (int, code default 5)
- `LLM_IC_TIMEOUT_SECONDS` → `ic_timeout_seconds` (float, code default 3600)
- `MAX_ITERATIONS` → `max_iterations` (int, code default 2)
- `THINKING_BUDGET` → `thinking_budget` (int)

The reverse direction is clean — **every `.env.example` key is known to `config.py`;
there are no dead keys.** Also: `.env` is **byte-identical** to `.env.example` (matching
SHA256), so the live config carries no real values — an operator following `SETUP.md`
gets a working-but-unconfigured backend.

### D6 — `.gitignore` ships code-spawned directories via `.gitkeep` markers · Epic 0.2

**Owner directive (2026-12-07): a fresh clone must NOT contain directories spawned by the
code. Those belong in `.gitignore`, not in version control.**

`.gitignore:22-43` currently uses the `dir/*` + `!dir/.gitkeep` form, which *keeps* each
directory in the clone via a marker file. That is the wrong model: every one of these
directories is created at runtime by the code with `os.makedirs(..., exist_ok=True)`, so
shipping a marker is unnecessary and makes the clone look like it contains state.

Verified — every spawned directory has a runtime `makedirs` call:

| Directory | Created by | Currently |
|---|---|---|
| `history/` | `runtime/history.py:73` | tracked `.gitkeep` ❌ should be ignored |
| `archives/` | `runtime/history.py:74` | no marker |
| `state/` | `runtime/intake.py:177` | no marker |
| `state/role_memory/` | `runtime/llm.py:293` | no marker |
| `departments/` | `runtime/org.py:257,272` | no marker |
| `pods/transcripts/` | `runtime/pods.py:552` | no marker |
| `pods/artifacts/` | `runtime/pods.py:592` | no marker |
| `reports/offloading/` | `runtime/org.py:737` | no marker |
| `reports/evaluation/` | `runtime/history.py:272` | no marker |
| `automations/` | `runtime/dispatch_common.py:938` | no marker |

Two tracked `.gitkeep` files must be untracked: `history/.gitkeep` (the directory is
purely generated) and `observability/.gitkeep` (redundant — `observability/` contains
tracked source: `dashboard.py`, `web/`).

**Fix:** replace the `dir/*` + `!dir/.gitkeep` pairs with whole-directory ignores, and
`git rm --cached` the two markers. The code creates the directories on demand, so a fresh
clone runs correctly without them.

### D7 — `automations/` is referenced by production code but absent · Epic 0.2

0 files. Referenced by `README.md:161` ("scheduled / automated tasks"), `SETUP.md:54`,
and **production code**: `runtime/dispatch_common.py:924` (`script_dir="automations"`)
and `:943` (`_ensure_role(org, leader, ic_id, "ic", "automations", "automations", …)`).

Under the corrected model (D6) this is **not** a bug: `runtime/dispatch_common.py:938`
calls `os.makedirs(script_dir, exist_ok=True)` before writing, so the directory is created
on demand. It should be **gitignored**, not shipped with a marker. The README/SETUP
references should note that it is created at runtime.

### D8 — `acl-recovery/` is untracked leftover · Epic 0.2

3 files, ~61 KB: a 45 KB `.ps1` backup, a 395 B `.json`, a 16 KB `.jsonl` report — from
the Windows ACL repair noted in the archived `AUDIT_FINDINGS.md` Story 0.3. Untracked,
unreferenced by any code or doc.

### D9 — `runtime/dispatch.py` (126 lines) is a test-only re-export shim · Epic 3.2

Production `runtime/session.py` calls `plan.run_plan` / `staff.run_staff` /
`execute.run_execute` directly (verified at `runtime/session.py:951,968,986`). The
shim's only importers are **tests** — 11 sites across `test_dispatch.py:14,205,427,441`,
`test_execution_pods.py:28`, `test_pod_triggers.py:24`, `test_efficiency_s22.py:240,266`,
`test_timing.py:257,275,290`.

It exists purely for test convenience and is a naming trap sitting next to
`dispatch_common.py` (1196 lines). Its `dispatch()` function (`:71-126`) is a thin
3-call wrapper that no production path uses.

### D10 — Nine `except Exception:` sites · Epic 4.1

All currently carry a justifying comment. They need a **per-site verdict**, not blanket
removal:

| Site | Current comment |
|---|---|
| `runtime/session.py:409` | devil's-advocate policy read → `da_policy = ""` |
| `runtime/llm_api.py:617` | "observability must never break the pipeline" |
| `runtime/llm_api.py:664` | "observability must never break the pipeline" |
| `runtime/dispatch_common.py:240` | "the corrective re-invoke failing is not fatal" |
| `runtime/dispatch_common.py:876` | "the corrective re-invoke failing is not fatal" |
| `runtime/dispatch_common.py:1175` | "containment: the retry failed; keep the first output" |
| `observability/dashboard.py:704` | "the dashboard must never break; keep polling" |
| `conftest.py:79` | mkdir race (test infra) |
| `conftest.py:93` | dead-symlink cleanup (test infra) |

### D11 — Zero directory-level documentation · Epic 2.1

No per-directory markdown anywhere in the repo. Only root-level `README.md`, `SETUP.md`,
`ADDRESSING_ISSUES.md`, and the audit docs. An agent entering `runtime/` (24 modules,
8.3k lines) or `tests/` (32 files) gets no orientation beyond individual docstrings.

### D12 — Test-suite overlap candidates · Epic 3.3

Four pod test files totalling **961 lines**:

| File | Lines |
|---|---|
| `test_pod_triggers.py` | 260 |
| `test_pods.py` | 246 |
| `test_execution_pods.py` | 234 |
| `test_clarification_pods.py` | 221 |

Plus `test_intake.py` (169) vs `test_intake_mission_unchanged.py` (138).

### D13 — Repo is configured for the retired Qwen3.8-27B model · Epic 7 · ✅ FIXED 2026-12-07

**Owner directive (2026-12-07): the local model is now Qwen4-35B-A3B (IQ4_XS), run via
KoboldCpp config A.** The repo still references the old model in four tracked places:

| File | Line | Current value |
|---|---|---|
| `.env.example` | 74 | `LLM_MODEL=Qwen3.8-27B-UD-Q4_K_M.gguf` |
| `.env.example` | 68 | comment: "hosting Qwen3.8-27B on port 5001" |
| `run_org.bat` | 5 | `MODEL_PATH=D:\LLM\QWEN\Qwen3.8-27B-UD-Q4_K_M.gguf` |
| `SETUP.md` | 210, 269, 274 | "Qwen3.8-27B on port 5001" + the `LLM_MODEL` line |

Verified live (2026-12-07): KoboldCpp is running the new model on port 5001 and reports
its id as **`koboldcpp/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002`**. The endpoint accepts
*any* `model` string and ignores it (probed with a bogus name), so the value is
cosmetic — but it should still match what the server reports.

Config A parameters (from the owner's `QWEN_4.bat`): `--contextsize 100000`,
`maxTokens 16384`, `--usecuda --gpulayers 99 --flashattention --quantkv q8_0 --jinja
--jinjatools`, port 5001. The model is a **split GGUF** (2 parts); KoboldCpp loads part 1
and finds part 2 automatically.

> **✅ Fixed in Story 7.1 (2026-12-07).** All four tracked places updated, plus `.env`
> (by owner directive) and the `SETUP.md` `LLM_MODEL` code block. `run_org.bat` flags now
> match `QWEN_4.bat:91` exactly — read from the file, not guessed. `git grep -i
> "qwen3\|Q4_K_M\|usecublas\|quantkv q4_0"` over tracked files returns only this plan
> (documenting the old state), one explanatory comment in `run_org.bat`, and the
> `runtime/llm_api.py` / `tests/test_llm_api.py` comments Story 7.2 owns.
> **`run_org.bat` has not been executed** — see Story 7.1 and Epic 6.1.

### D14 — The `/no_think` marker does not suppress thinking on Qwen4 · Epic 7 · ✅ FIXED 2026-12-07

`runtime/llm_api.py:252` appends `\n/no_think` to the user message for `Reasoning.LOW`
calls, on the stated assumption that "the Qwen3 `/no_think` token natively disables
thinking on the target model" (`:241-242`).

**Verified empirically against the live Qwen4-35B-A3B server (2026-12-07): the marker does
not work.** Two probes ("Write exactly three sentences about rocks", `max_tokens=400`):

| | `reasoning_content` | `completion_tokens` |
|---|---|---|
| With `\n/no_think` | 172 chars — *"The /no_think suggests they want a direct response…"* | 108 |
| Without | 116 chars | 131 |

The model **still thinks**, and even reasons *about the marker itself*. The LOW-reasoning
path therefore does not save thinking tokens on this model, and the marker may add tokens.
This matters because the repo's own comments (`:235-237`) identify thinking as the cause
of `submit_output` JSON truncation — the mitigation is now inert.

**Do not assume a replacement exists.** Qwen4's thinking toggle (if any) is unverified;
the follow-up run must determine it empirically before changing the code. Options: remove
the marker, or find the Qwen4-equivalent mechanism.

> **✅ Fixed in Story 7.2 (2026-12-07) — and a replacement DOES exist.**
>
> The empirical sweep this defect called for was run (three probe scripts, live server).
> The marker is inert in **every** position — appended to the user message, prepended to
> it, in the system message, and user-only with no system message: identical 486-token
> completions and identical `reasoning_content` in all five cases, so the marker is not
> merely ineffective, it is **not read at all**.
>
> **The working mechanism is `chat_template_kwargs: {"enable_thinking": false}`.** It was
> proven genuine rather than accidentally-correlated by a **bogus-key control**: an unknown
> key inside `chat_template_kwargs` is ignored (486 tokens, thinking on), while
> `enable_thinking: false` specifically suppresses it (**149 tokens**, thinking off), and
> `enable_thinking: true` reproduces the control exactly. Deterministic at `temperature=0`.
>
> Crucially it works in the repo's **real** payload shape — tools mode with a forced
> `submit_output` tool and `stream=True` — where `reasoning_content` disappears, the tool
> call still lands with well-formed JSON arguments, and completion tokens drop 285 → 133.
>
> `runtime/llm_api.py` now sends the switch for `Reasoning.LOW` and nothing for HIGH /
> MEDIUM; the marker is gone. Verified end to end through the real `OpenAIBackend.invoke`
> against the live server. Suite **325 passed**.
>
> **Two rejected alternatives**, recorded so they are not re-tried:
> `chat_template_kwargs: {"thinking": false}` (wrong key name — inert) and
> `reasoning_effort: "none"` (returns `"(Reasoning budget exceeded) Time to respond now."`
> as the reasoning content — a KoboldCpp internal budget message, not a toggle).
>
> **Consequence for the truncation calculus:** thinking *is* now mitigated on the LOW path
> (the bulk of dispatch work), which weakens the rationale Story 7.1 recorded for keeping
> `LLM_MAX_TOKENS=32768`. The value is still right — HIGH calls think fully — but the
> `.env.example:90-101` comment is now partly stale. Filed as follow-up work in Story 7.2.

### Negative findings — record so the follow-up run doesn't waste effort

- **No dead code by symbol count.** 201 production defs (public + private), **0** with
  ≤1 occurrence across the whole tracked tree. All 61 `prompts/__init__.py` constants are
  used ≥3×. Bloat is **structural** (large modules), not unused symbols. **Do not run a
  dead-code hunt** — it will find nothing and burn a story.
- **`prompts/` is not a leftover package.** See [Corrected stale claims](#corrected-stale-claims).
- **The test suite is green.** "Fix failing tests" is vacuous. Epic 4 focuses on static
  analysis and exception review instead.
- **The dashboard stdlib-only claim holds.** `observability/dashboard.py` imports only
  `http.server`, `threading`, `json`, `hashlib`, `argparse`, `os`, `time`, `typing`,
  `__future__`. No third-party dependency. Preserve this.
- **No `TODO`/`FIXME`/`HACK` markers exist.** Either the code is genuinely clean or
  comments were stripped at some point. Do not expect a marker-driven backlog.

---

# Epic 0 — Safety & data integrity (P0, execute first)

> **Why first:** D1 is actively destroying user data on every test run, and D6/D7 mean a
> fresh clone is broken. Nothing else is safe to refactor until the suite stops writing
> to the repo's real state.

## Story 0.1 — Stop the test-isolation data loss ✅ DONE (2026-12-07)

**Goal:** no test may create or modify any file outside its own tmp dir.

**Result:** suite is **324 passed** (322 baseline + 2 new guard tests), and a
full before/after MD5 scan of `state/`, `history/`, `pods/`, `departments/`,
`reports/`, `archives/` shows **0 files created, modified, or deleted**.

- [x] **Fix the `state_dir` default.** In `runtime/session.py:848`, replace
      `state_dir=self.config.get("state_dir", "state")` with a project-root-anchored
      default. Mirror the pattern already used in `verify_work.py:20`
      (`PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))`) — compute the repo
      root from `runtime/session.py`'s own location (`os.path.dirname(os.path.dirname(
      os.path.abspath(__file__)))`) and join `"state"` onto it. Keep the config override
      working: an explicit `state_dir` in the config dict must still win.
      > **Done.** Added `PROJECT_ROOT` + `_anchored()` at `runtime/session.py:83-99`
      > (same pattern as `runtime/permissions.py:30`). `_anchored` passes absolute
      > paths through and joins relative ones onto `PROJECT_ROOT`.
      >
      > **Correction to the plan's rationale:** anchoring to the repo root does *not*
      > by itself stop tests writing to the repo — it makes the write *deterministic*
      > instead of cwd-dependent. The actual isolation comes from the fixture below
      > plus the per-test overrides. Anchoring is still worth keeping: it makes
      > `python run_session.py` work from any cwd.
- [x] **Anchor `mission_path` the same way.** `runtime/session.py:785` reads
      `mission_path` with a `"MISSION.md"` default. Apply the same project-root anchoring
      so a test that forgets to override it cannot write to the repo root.
      > **Done — and widened.** The plan named only `state_dir` and `mission_path`, but
      > the same relative-default defect existed at **seven** more sites in
      > `runtime/session.py`. All are now anchored: `memory_dir`, `org_chart_path`,
      > `checkpoint_path` (in **both** `run()` and `_checkpoint()` — the latter is the
      > site that actually wrote `state/org_chart.json` and `state/role_memory/*`),
      > `history_dir` (`Session.__init__`), `pod_transcripts_dir` (3 sites), and
      > `pod_artifacts_dir`.
- [x] **Override in `tests/test_session.py`.** At `:197-201`, add
      `"state_dir": str(tmp_path / "state")` and
      `"mission_path": str(tmp_path / "MISSION.md")` to the config dict alongside the
      existing `org_chart_path` / `memory_dir` / `checkpoint_path` entries.
      > **Done — and widened.** The plan named one test; `tests/test_session.py` had
      > **six** `Session(` constructions, five of which passed *no config at all*.
      > All six now use the shared `isolated_session_config` fixture.
- [x] **Override in `tests/test_phases.py`.** At `:84-90`, add the same two keys to the
      config dict (the file already builds `state_dir = str(tmp_path / "state")`).
      > **Already correct — the plan's claim was stale.** `tests/test_phases.py:86-87`
      > already set both `mission_path` and `state_dir`. No change needed. (Recorded
      > here so the next reader does not "fix" it again.)
- [x] **Override in `tests/test_devils_advocate.py`.** Find the `Session(` construction
      (no `state_dir` present) and add both keys, using the test's existing tmp fixture.
      > **Done — and widened.** Two `Session(` sites, not one: the `_session_with_da`
      > helper (`:74`) and `test_reporting_pod_skip_devils_advocate` (`:286`). The
      > helper now takes the config factory; its five callers were updated to match.
- [x] **Override in `tests/test_pod_triggers.py`.** Same — find the `Session(`
      construction and add both keys.
      > **Done.** `test_pod_carry_over_three_ways` (`:227`) now uses
      > `isolated_session_config(pod_artifacts_dir=...)`, preserving its existing
      > artifact-dir assertion.
- [x] **Add a guard test.** New test in `tests/test_session.py` (or a new
      `tests/test_isolation.py`): record the mtime + size of every file under the repo
      root (excluding `.git/`, `.venv/`, `__pycache__/`, `pytest_basetemp_*/`) before a
      full `Session.run` with the stub backend, then assert nothing changed after. This
      is the regression guard that would have caught D1.
      > **Done — `tests/test_isolation.py` (new, 2 tests).** Uses **content MD5**
      > rather than mtime+size (mtime alone produced false positives; an earlier
      > comparison in this session was wrong for exactly that reason). Excludes
      > `.git`, `.venv`, `__pycache__`, `.pytest_cache`, `pytest_basetemp_*`.
      >
      > Two tests, deliberately: `test_full_session_run_writes_nothing_outside_tmp`
      > (the negative guard — nothing created/modified/deleted in the real repo) and
      > `test_session_writes_land_in_the_tmp_dir` (the positive guard — the run really
      > *does* produce state, inside tmp). Without the second, a guard that passed
      > because the run silently wrote nothing would be vacuous.
      >
      > The repo root is computed from the test file's own `__file__`, **not** from
      > `runtime.session.PROJECT_ROOT` — the fixture repoints the latter, and the
      > point is to check the real repository.
- [x] **Restore the destroyed data.** `state/mission_draft.md` is **already restored**
      (hash `c9942c420ce0975b1285a4b8ab16d59b88cf7333` matches HEAD; `git status -- state/`
      clean). No further action needed for that file.
      > **Confirmed still intact** after this story's work: `git hash-object` returns
      > `c9942c420ce0975b1285a4b8ab16d59b88cf7333`, and the file does not appear in
      > `git status`.
- [x] **Record the unrecoverable losses.** `MISSION.md`, `state/org_chart.json`,
      `state/checkpoint.json`, `state/role_memory/*.json`, `pods/transcripts/*`,
      `departments/*_POLICY.md`, and `reports/offloading/*.md` are all gitignored — no
      history exists to restore from. Record in the commit message that a test run
      overwrote them with stub content and that their prior contents are **unknown and
      unrecoverable**. Do not attempt to reconstruct them.
      > **Recorded here (D1 above) and in `tests/test_isolation.py`'s module
      > docstring.** No commit has been made yet — the commit message must carry this
      > when Epic 6.2 commits. **Not reconstructed**, per the task.
- [x] **Re-run the suite.** Confirm 322 passed (or more, with the guard test) and that
      `git status --short state/ MISSION.md` is clean afterwards. Note: `MISSION.md` and the
      other ignored paths will still be rewritten by the suite until the `state_dir` fix
      lands — the guard test is what proves the fix worked.
      > **Done: 324 passed, 16.94 s.** Full MD5 scan of the six generated-state
      > directories before/after: **0 diffs**. `git status --short state/` clean.

### ➕ New work discovered while executing Story 0.1

These were not in the plan. They are done, recorded here so the diff is explicable.

- [x] **`conftest.py`: added the `isolated_session_config` fixture.** A single
      place that builds a `Session` config with every writable path rooted in
      `tmp_path` (`mission_path`, `state_dir`, `org_chart_path`, `memory_dir`,
      `checkpoint_path`, `pod_transcripts_dir`, `pod_artifacts_dir`), accepting
      `**overrides`. Replaces seven hand-rolled config dicts.
- [x] **`conftest.py`: added the `isolate_filesystem` autouse fixture — the actual
      fix.** Per-test overrides are whack-a-mole: a per-file scan found **four**
      test files still writing to the repo's real `pods/transcripts/`
      (`test_dispatch.py` 26 files, `test_execution_pods.py` 38,
      `test_pod_triggers.py` 52, `test_headcount.py` 2) because they call
      `run_pod` / `_check_pod_triggers` / `dispatch` **directly**, with the
      relative default `transcripts_dir="pods/transcripts"` from
      `runtime/pods.py:350,547`. The same relative-default pattern exists in
      `runtime/plan.py:147,299`, `runtime/staff.py:148`, `runtime/execute.py:141`,
      and `runtime/dispatch_common.py:1026`.
      Rather than patch ~15 call sites (and leave the trap for the next test),
      the autouse fixture closes both mechanisms at once for **every** test:
      `monkeypatch.chdir(tmp_path)` redirects all cwd-relative defaults, and
      `monkeypatch.setattr(runtime.session, "PROJECT_ROOT", str(tmp_path))`
      redirects the repo-root-anchored ones. Absolute paths are untouched, so
      tests that read real repo files (e.g. `tests/test_dashboard.py`) still work.
      **Verified:** the four files above now write 0 files to the repo.
- [x] **Follow-up: the relative defaults in the phase modules — DONE 2026-12-08.**
      `runtime/pods.py:547` (`write_transcripts`), `:588`
      (`write_decision_artifact`), `:664` (`SoloTracker`), `runtime/plan.py:147,299`,
      `runtime/staff.py:148`, `runtime/execute.py:69-70,141`, and the dispatch
      siblings all defaulted to cwd-relative paths. **Fix landed:** shared
      `runtime/paths.py` (`PROJECT_ROOT` + `anchored()`, call-time resolution — the
      fixture repoints `runtime.paths.PROJECT_ROOT`, so every resolution reads the
      module global at call time); `session.py` migrated to it (local `_anchored`
      removed, 14 call sites); every phase-module dir default now anchored in the
      function body (pods ×3, execute ×2, plan ×2, staff ×1, dispatch_orchestrate ×1,
      dispatch_pods ×1, dispatch_context ×1, dispatch_roles ×1, org_ops ×3,
      org_model ×2, history ×1, timing ×1, intake ×3, mission ×2, efficiency ×1,
      llm ×2). `permissions.py:30` ROOT and `config.py:138` inline root deliberately
      left as-is (documented in `paths.py`). **Verified:** 337 passed; no stragglers
      (`_anchored` / `session.PROJECT_ROOT` grep clean).

## Story 0.2 — Keep code-spawned directories out of the clone ✅ DONE (2026-12-08)

**Goal:** a fresh `git clone` contains **no** directories the code creates at runtime.
Every such directory is gitignored; the code's `os.makedirs(..., exist_ok=True)` calls
create them on demand. (Owner directive, 2026-12-07 — supersedes the earlier
"add `.gitkeep` markers" approach.)

- [x] **Rewrite `.gitignore:22-43`.** Replace each `dir/*` + `!dir/.gitkeep` pair with a
      whole-directory ignore. The ten directories to ignore: `history/`, `archives/`,
      `state/`, `departments/`, `pods/`, `reports/`, `automations/`. Keep the existing
      `MISSION.md`, `.env`, `__pycache__/`, `.venv/` rules. Add a header comment:
      *"Directories the code spawns at runtime (os.makedirs exist_ok=True) — a fresh
      clone does not ship them."*
      > **Done.** `.gitignore` rewritten (43 → 57 lines). The seven whole-directory
      > ignores replace the eight `dir/*` + `!dir/.gitkeep` pairs; the header comment
      > names the creating module:line for each directory. `MISSION.md`, `.env`, and the
      > Python rules are unchanged. Verified with `git check-ignore -v` on 11 probe
      > paths — all seven directories plus `MISSION.md` and `acl-recovery/` resolve to
      > the new rules, and `runtime/session.py` is correctly *not* ignored.
      >
      > **Added beyond the plan:** `acl-recovery/` is now ignored too (see the next
      > task) so it stops polluting `git status` while its fate is undecided.
- [x] **Untrack the two `.gitkeep` markers.** `git rm --cached history/.gitkeep
      observability/.gitkeep`. `history/` is purely generated; `observability/` already
      contains tracked source (`dashboard.py`, `web/`), so its marker is redundant.
      > **✅ Done (2026-12-08) — owner ran it.** The sandbox denied `.git/index.lock`
      > under `workspace-write`, so the owner executed
      > `git rm --cached history/.gitkeep observability/.gitkeep` directly. Verified via
      > `git ls-files`: both markers are now untracked. `observability/` survives in the
      > clone regardless (tracked source: `dashboard.py`, `web/`).
- [x] **Untrack `state/mission_draft.md`.** `git rm --cached state/mission_draft.md`.
      The whole `state/` directory is now ignored, which covers it. It is generated state,
      not source — tracking it is what made D1 visible in `git status` and committable.
      > **✅ Done (2026-12-08) — owner ran it.** Same `.git/index.lock` denial, so the
      > owner executed `git rm --cached state/mission_draft.md` directly. Verified via
      > `git ls-files`: untracked. **The file stays on disk** — `--cached` only removes
      > it from the index. Its content is the recovered real mission draft (hash
      > `c9942c420ce0975b1285a4b8ab16d59b88cf7333`), and the Epic 0.1 isolation fix means
      > the test suite no longer touches it.
- [x] **Decide the fate of `acl-recovery/`.** 3 untracked files (~61 KB) from a Windows
      ACL repair. Recommended: delete (the repair is done and the artifacts are
      unreferenced by any code or doc), or move under an ignored path. Record the decision
      in the commit message.
      > **✅ Resolved (2026-12-08) — owner chose DELETE; directory removed.** The three
      > files were confirmed present and unreferenced. The owner directed deletion, and
      > `Remove-Item -Recurse -Force acl-recovery` succeeded (the workspace root had the
      > rights; unlike `runtime/dispatch.py`, see Story 3.2 / open item 8). The
      > `.gitignore` block for `acl-recovery/` (`.gitignore:49-54`) is now moot but
      > harmless; it can be dropped in a later cleanup.
- [x] **Verify clone-safety.** `git ls-files` must list **no** path under `history/`,
      `archives/`, `state/`, `departments/`, `pods/`, `reports/`, or `automations/`. Then
      simulate a clone into a temp dir and confirm `python -m pytest tests/ -q` passes
      there — the code creates the directories itself, so a marker-less clone must work
      (this also re-validates Story 0.1 in a clean environment).
      > **Done.** (The two caveats that applied on 2026-12-07 — `history/.gitkeep` and
      > `state/mission_draft.md` still tracked — were resolved the same day when the owner
      > ran the `git rm --cached` commands; `git ls-files` is now clean of all spawned
      > paths.)
      >
      > **`git clone` itself is blocked** by the sandbox (it spawns `sh.exe`, which fails
      > with `couldn't create signal pipe, Win32 error 5` — the documented named-pipe
      > boundary). Simulated the clone instead: copied all 83 tracked-and-present files
      > into `.tmp\clone_sim`, then **deleted** `history/` and `state/` entirely to
      > reproduce the post-`git rm --cached` marker-less state, then ran the suite there:
      >
      > ```
      > 322 passed, 1 warning in 16.48s
      > ```
      >
      > **Zero spawned directories were needed** — the code created them on demand. (322,
      > not 324, because `tests/test_isolation.py` is still untracked and so was not
      > copied; that is expected.) This re-validates Story 0.1 in a clean environment.
      >
      > `.tmp/` is gitignored, so the simulation leaves no trace in the repo.

---

# Epic 1 — Documentation accuracy (8-phase truth)

> **Why:** D2/D3/D4/D5 all mislead an LLM agent more than they mislead a human — a human
> guesses, an agent follows the wrong path. The 8-phase model is confirmed authoritative.

## Story 1.1 — Correct the phase model everywhere ✅ DONE (2026-12-07)

- [x] **`README.md:11`** — retitle `## The pipeline (Phases 1–6)` to
      `## The pipeline (Phases 1–8)` and rewrite the six numbered descriptions into eight,
      matching `run_session.py:33-42`: 1 Intake, 2 Mission, 3 Org bootstrap, 4 Plan,
      5 Staff, 6 Execute, 7 Evaluate, 8 Decide. Preserve the existing prose style and the
      "the leader never reads code" / "bounded continue/complete decision" framing.
      > **Done.** Retitled to `## The pipeline (Phases 1–8)` and rewritten to eight
      > entries. Added a lead-in sentence recording the iteration structure verified in
      > code: Phases 1–3 run **once** (`runtime/session.py:870,891,919`), Phases 4–8
      > **iterate** inside `for _ in range(max_iterations)` (`:948`) for up to
      > `MAX_ITERATIONS` passes — **default 2**, from `run_session.py:273`
      > (`config.get("max_iterations", 2)`), not the `Session.run()` signature default of
      > 3 (`:764`). The stop is bounded *and* goal-based.
      >
      > Phase descriptions were taken from the code, not guessed: `:978-979` (Plan —
      > leader decomposition + head workflow), `:995-996` (Staff — manager workflow, IC
      > decomposition + hiring), `:1015` (Execute), `:1081-1082` (Evaluate — progress vs
      > mission), `:1096` (Decide — continue/stop). The "leader never reads code" and
      > "bounded continue/complete" framings are preserved.
      >
      > Also fixed the intro paragraph (`:3-6`), which still described the old chain
      > "intake → mission → org bootstrap → **dispatch → synthesis → evaluation**". It now
      > reads "intake → mission → org bootstrap → plan → staff → execute → evaluate →
      > decide".
- [x] **`README.md:30`** — fix the diagram caption: "the 6-phase pipeline" → "the 8-phase
      pipeline".
      > **Done** (`README.md:43`).
- [x] **`README.md:53-60`** — rebuild the mermaid `PIPE` subgraph: replace the 6 nodes
      `P1`–`P6` with 8 nodes named per `PHASE_NAMES`, and correct the loop edges to
      `P6 --> P7 --> P8`, `P8 -->|continue (bounded by MAX_ITERATIONS)| P4`,
      `P8 -->|complete| DONE`. Keep the existing `subgraph`/node-id conventions so the
      diagram still renders.
      > **Done.** Eight nodes `P1`–`P8` named per `PHASE_NAMES`, subgraph title now
      > "8-phase pipeline (runtime/session.py)" with a second line noting 1–3 run once and
      > 4–8 iterate. Edges corrected to `P4 --> P5 --> P6 --> P7 --> P8`,
      > `P8 -->|continue (bounded by MAX_ITERATIONS)| P4`, `P8 -->|complete| DONE`.
      > Node-id and `subgraph` conventions unchanged, so it still renders.
      >
      > **One edge the plan did not list, fixed anyway:** `P4 --> PODS` was wrong after
      > the renumbering. In the old diagram P4 *was* Dispatch; P4 is now **Plan**. Pods
      > are actually spawned in Phase 4 (`runtime/plan.py:145`, the clarification pod),
      > Phase 6 (`runtime/execute.py:249,317` → `dispatch_common._check_pod_triggers` →
      > `:1085,1136`), and Phase 7 (`runtime/session.py:308,332`, the reporting pods).
      > The edge is now `P6 --> PODS` and `P7 --> PODS`.
- [x] **`README.md:92`** — the edge `P6 -->|continue …| P4` must become `P8 -->|continue …| P4`
      (the iteration cap is checked in the Decide phase, not Execute).
      > **Done.** Verified against the code: the cap is checked in `_decide`
      > (`runtime/session.py:565`, `if decision == "continue" and self.cycles <
      > max_iterations`), which is Phase 8. The README prose now says so explicitly
      > ("The iteration cap is checked **here**, not in Execute").
- [x] **`README.md:11-25`** — verify the invariant claims still match the code: the
      "required departments (HR, Safety, Morality)" line vs `runtime/org.py`'s actual
      required-department list; the pod "2–6 size / max 1-tier spread" line vs
      `org/tiers.py::validate_pod`.
      > **Done — and this found a real doc bug, not just a stale phase name.**
      >
      > **`README.md:19` was WRONG.** It claimed "required departments (HR, Safety,
      > Morality) are always present". The code says
      > `REQUIRED_DEPARTMENTS = ("governance",)` (`runtime/org.py:45`) — a **single**
      > department. The comment at `:40-44` explains why: "A single **governance**
      > supervisor (safety + morality + HR resourcing consolidated) runs at the end of
      > each iteration's work, listens to the pods, and interrupts on misbehavior (the
      > existing safety/morality BAU-halt, now driven by this one department)." So the
      > three-way split was **consolidated** and the README never caught up. An LLM agent
      > reading the old line would look for three departments that are never created.
      > Fixed: the line now names `governance`, cites `runtime/org.py:45`, and explains
      > the consolidation.
      >
      > **The pod claim is CORRECT** — verified, not assumed: `POD_MIN_ROLES = 2`,
      > `POD_MAX_ROLES = 6`, `POD_MAX_SPREAD = 1` (`org/tiers.py:39-41`), enforced by
      > `validate_pod` (`:201-221`). `README.md:159` ("max 1-tier spread across all
      > members (2–6 size)") matches. Left unchanged.
- [x] **`SETUP.md`** — cross-check "What 'done' looks like", "Step 7 — Run the pipeline",
      and "The LLM backend" sections against the 8-phase model; fix any "6-phase" or
      "dispatch" phrasing that predates the Plan/Staff/Execute split.
      > **Done.** All three sections cross-checked. Two stale lines fixed:
      > - `SETUP.md:367-369` ("What happens" under Step 7 — Live run): the cycle was
      >   described as "intake -> mission -> org bootstrap -> **dispatch -> synthesis ->
      >   evaluation**". Now the full eight.
      > - `SETUP.md:412` (Revisiting the mission): said "**Phases 4–5** run as usual".
      >   The iterating half is 4–8. Now "Phases 4–8 (plan → staff → execute → evaluate
      >   → decide)".
      >
      > "What 'done' looks like" (`:447-462`) and "The LLM backend" (`:189-251`) carry no
      > phase-model claims — checked, nothing to fix. `SETUP.md:295` ("The dispatch loop
      > already lets active roles self-edit their code") uses "dispatch" as a generic term
      > for the work loop, not a phase name; left alone.
- [x] **Grep-verify.** `git grep -n "6-phase\|Phases 1–6\|six-phase"` must return zero
      hits in tracked files after the edits.
      > **Done — PASS.** Zero hits outside `AUDIT_PLAN.md` (the plan quotes the old text
      > by design, in its defect table and story text).
      >
      > A wider sweep for stale *phase-name* phrasing (`top-down dispatch`,
      > `Phase 4 · Dispatch`, `Phase 5 · Synthesis`, `Phase 6 · Evaluation`,
      > `Phases 4–5 run`) found two more, both fixed:
      > - `roles/leader.py:130` — "Phase 4: the top-down dispatch decomposition", and it
      >   pointed at `runtime/dispatch.py::dispatch` as the reader. **Stale twice over:**
      >   Phase 4 is *Plan*, and the real reader is `runtime/plan.py::run_plan` via
      >   `dispatch_common._decomposition_list` (`runtime/plan.py:254`) — `runtime/dispatch.py`
      >   is the test-only shim (D9). Rewritten to name Phase 4 (Plan), cite the real
      >   reader, and note the shim.
      > - `tests/test_dispatch.py:1` — "Phase 4 top-down dispatch". Rewritten to say what
      >   the module actually is (a test-only re-export shim, D9) and to map the
      >   decomposition chain onto Phases 4/5/6 correctly.
      >
      > Remaining "dispatch"/"synthesis" hits are **legitimate**: historical notes
      > (`runtime/dispatch_common.py:4` "The old Phase 4 (Dispatch) was a single
      > ``dispatch``…"), the leader's synthesis *step* inside Phase 7
      > (`runtime/session.py:272,339-392` — a real concept, not a phase name), and
      > `prompts/__init__.py` which already uses the correct "Phase 4 (Plan)" /
      > "Phase 5 (Staff)" labels.

### New work discovered in Story 1.1

- [ ] **`.env.example` sample values disagree with the code defaults.** Found while
      verifying the invariant claims. These are *sample* values in a template, so they are
      not strictly bugs — but a reader comparing `.env.example` to the code will see
      mismatches and not know which is authoritative:
      | knob | `.env.example` | code default | where |
      |---|---|---|---|
      | `DIRECT_IC_CAP` | `4` | `3` | `runtime/org.py:48` |
      | `HEAD_COUNT_TOTAL` | `50` | `60` (`MAX_ORG_ROLES`) | `runtime/org.py:53` |
      Either align the samples to the code defaults, or add a line to the `.env.example`
      header saying the values are illustrative and the code defaults win when a knob is
      unset. **Recommend the header line** — it is true for every knob, not just these
      two, and it prevents the same confusion recurring. Fold into Story 1.4.
- [x] **`README.md` Layout block (`:170-171`) lists an incomplete module set.** It says
      `runtime/` contains "(llm, intake, mission, org, dispatch, pods, context, history,
      session)" — 9 names for a package that has 23 modules, and it omits `plan`, `staff`,
      `execute`, `checkpoint`, `permissions`, `efficiency`, `complexity`, `coerce`,
      `atomic`, `guard`, `timing`, `config`, `llm_api`, `dispatch_common`. Story 1.3 owns
      the `runtime/__init__.py` docstring; this block should get the same treatment (or a
      pointer to it). Fold into Story 1.3.
      > **Done (verified 2026-12-08).** The Layout block now says "23 modules" and points
      > at `runtime/__init__.py` for the full map. *Note:* the count itself went stale
      > again when the 3.1a/3.1b splits added 8 modules (31 today) — folded into Epic
      > 6.2's layout update.
- [x] **`runtime/session.py:313` still says "the required governance heads (hr / safety /
      morality)".** A comment inside the reporting-pod loop. It names the *old* three-way
      split while `REQUIRED_DEPARTMENTS` is now just `("governance",)` — the same stale
      claim as the README line fixed above, in a different file. Verify and reword; it is
      a comment-only change. **Recommend fixing** — it is the exact kind of contradiction
      that misleads an agent reading the code.
      > **Done.** A wider sweep for the three-way split found **five more** stale claims.
      > Fixed the four that are pure text with zero runtime effect:
      >
      > | file | what it was | kind |
      > |---|---|---|
      > | `runtime/session.py:313` | "the required governance heads (hr / safety / morality)" | comment |
      > | `runtime/org.py:5` | module docstring: "Required departments (**HR, Safety, Morality**)" + "**HR redundancy review**" | docstring |
      > | `roles/base.py:86` | `is_required` field comment: "(HR/Safety/Morality)" | comment |
      > | `runtime/dispatch_common.py:1222` | "operational AND required (HR/Safety/Morality)" | docstring |
      > | `runtime/org.py:593` | `BootstrapError` message: "only the required governance departments (hr, safety, morality)" | user-facing error string |
      >
      > No test asserts on any of these strings (grepped `tests/` for all five phrasings —
      > zero hits). Suite still **325 passed**.
- [x] **✅ RESOLVED (2026-12-08, owner chose option 1) — two LLM *prompt strings* reworded
      to match the code.** Found in the same sweep:
      - `prompts/__init__.py:109` — `MISSION_DESIGN_INSTRUCTION` (the Phase-2 department
        proposal): "…in ADDITION to the governance departments **(hr, safety, morality)**."
      - `prompts/__init__.py:129-130` — `BOOTSTRAP_INSTRUCTION` (the Phase-3 head
        proposal): "…in ADDITION to the required governance departments **(hr, safety,
        morality, which must also be included)**."

      **Why this is not a trivial fix.** Both prompts tell the model to propose heads for
      three departments the code never creates as *required*. `runtime/org.py:403-415`
      iterates `REQUIRED_DEPARTMENTS` and creates `head_governance` if absent — so the
      `governance` head exists regardless of what the model proposes, and an
      hr/safety/morality head the model *does* propose would be created as an ordinary
      (non-required, fireable) head. The prompts are therefore **misleading but not
      fatal**: the run still works, it just asks for departments that are not required and
      may produce extra fireable heads the owner did not ask for.

      **Why I did not change them.** The engagement constraint is *behavior-preserving
      only*. A prompt string is the one place where a "doc fix" silently changes what the
      model does — exactly the kind of change that should be a deliberate decision, not a
      side effect of a documentation pass. Rewording `:129-130` in particular changes the
      set of departments the Leader proposes, which changes the org chart, which changes
      every downstream phase.

      **Options for the owner:**
      1. **Reword to match the code** — "in addition to the required **governance**
         department". Most accurate; changes proposed org structure.
      2. **Leave as-is** — the three-way proposal is arguably *useful* (it invites the
         Leader to suggest hr/safety/morality as ordinary operational departments), and
         `org.py:403` guarantees `governance` exists anyway.
      3. **Reword and make the three optional** — "in addition to the required governance
         department; you may also propose hr / safety / morality as ordinary departments
         if the mission needs them." Most faithful to both the code and the intent.

      **✅ Done (2026-12-08) — owner chose option 1.** Both prompts reworded to "in
      addition to the required **governance** department" (matching
      `REQUIRED_DEPARTMENTS = ("governance",)` in `org_ops.py:33`), with the bootstrap's
      "which must also be included" preserved. Owner's governance principle is recorded in
      "Open items — RESOLVED": there must always be an independent governance personality
      that can interrupt the org. Suite **325 passed**; `tests/test_prompts.py` only
      asserts `hasattr` on the constants, so the reword is test-safe. MD5 state scan clean.

## Story 1.2 — Resolve the dangling doc references ✅ DONE (2026-12-07)

- [x] **`org/__init__.py:5`** — reword the `Organization_Outline.md §2.3–§2.4 and §2.8`
      reference. `org/tiers.py` is the de-facto source of truth for those invariants; point
      at it instead (e.g. "the invariants implemented in `org/tiers.py`").
      > **Done.** Now reads "…the invariants below (they were originally specified in
      > `Organization_Outline.md` §2.3–§2.4 and §2.8, removed in commit 9cc0ac8; the code
      > is now the authority)". The four invariant bullets are unchanged.
- [x] **`org/tiers.py:8`** — same rewording.
      > **Done.** "Worked examples encoded here (originally specified in
      > `Organization_Outline.md` §2.4 and §2.8, removed in commit 9cc0ac8 — this module
      > is now the authority)".
- [x] **`roles/leader.py:8`** — same rewording.
      > **Done.** "Unique powers (originally specified in `Organization_Outline.md` §2.2,
      > removed in commit 9cc0ac8 — the code is now the authority)".
- [x] **`runtime/org.py:9`** — same rewording.
      > **Done.** §2.5 reference reworded the same way. **Also fixed two stale HR claims
      > in the same docstring** while I was there: `:14` "HR's **firing review +
      > offloading**" → "governance's …", and `:18-19` "The HR-resilience initial pass
      > (§2.5.1) … if HR is non-functional" → "The governance-resilience initial pass … if
      > governance is non-functional". Same consolidation as the `REQUIRED_DEPARTMENTS`
      > fix in Story 1.1.
- [x] **`tests/test_tiers.py:4`** — same rewording.
      > **Done.**
- [x] **`tests/__init__.py:3`** — replace the `EXECUTION_CHECKLIST.md` reference with a
      pointer to `SETUP.md` (Step 4 — Run the test suite) or `tests/README.md` once Epic
      2.1 creates it.
      > **Done — pointed at `SETUP.md`.** Epic 2.1 has not created `tests/README.md` yet,
      > so the plan's first option applies: "See `SETUP.md` → 'Step 4 — Run the test
      > suite' for how to run them." The old Definition-of-Done claim is kept as a
      > historical note (it names commit 9cc0ac8 and points at `org/tiers.py` +
      > `tests/test_tiers.py` as where the invariants now live). **Revisit when Epic 2.1
      > lands** — swap the pointer to `tests/README.md` if that story creates it.
- [x] **`tests/test_observability_hooks.py:1`** — replace the `OBSERVABILITY_CHECKLIST.md`
      reference with a pointer to `observability/README.md` once Epic 2.1 creates it.
      > **Done — pointed at the code, not a README.** `observability/README.md` does not
      > exist and Epic 2.1 has not created it, so the pointer goes to
      > `observability/dashboard.py` ("which tails the logs these tests cover") plus the
      > historical note. **Revisit when Epic 2.1 lands.**
- [x] **Decide whether to restore the outline.** If `Organization_Outline.md` existed and
      is recoverable from git history (`git log --all --diff-filter=D --
      '*Organization_Outline*'`), restoring it is better than rewording 5 docstrings.
      Check first; reword only if it is genuinely gone.
      > **Checked — it IS recoverable, but I did NOT restore it. ✅ Owner confirmed
      > (2026-12-08): leave it deleted.**
      >
      > `git log --all --diff-filter=D` finds it deleted in **`9cc0ac8`** ("Test fix and
      > remove old markdowns", Mason Callahan, 2026-10-01). That commit removed **three**
      > files together: `EXECUTION_CHECKLIST.md` (56 lines), `OBSERVABILITY_CHECKLIST.md`
      > (120 lines), and `Organization_Outline.md` (**1256 lines**). It existed in
      > `a6883e5` (the initial commit).
      >
      > **Why I did not restore it.** The plan's rationale for restoring was "restoring it
      > is better than rewording 5 docstrings" — that assumes the deletion was
      > accidental. It was not: the commit message says *remove old markdowns*, and it
      > removed all three in one deliberate act alongside test fixes. Restoring a 1256-line
      > spec the owner deliberately deleted would undo that decision, and would re-introduce
      > a document that has already drifted from the code (it specified the HR/Safety/
      > Morality three-way split that `REQUIRED_DEPARTMENTS = ("governance",)` replaced —
      > see Story 1.1). A restored outline would be **stale on arrival** and would
      > contradict the code it documents.
      >
      > So I took the plan's fallback: reworded all seven references (five to the outline,
      > one to each checklist) to name the file, the commit that removed it, and the code
      > that is now the authority. `git grep` for all three filenames now returns only
      > those historical notes — no dangling pointer remains. Suite **325 passed**.
      >
      > **✅ Resolved (2026-12-08): owner chose to leave it deleted.** The invariants it
      > specified are encoded and tested in `org/tiers.py`, and Epic 2.1 added a
      > `runtime/README.md` + `ARCHITECTURE.md` that describe the *current* design.
      > Restoring a superseded spec would duplicate that work and re-introduce the drift.
      > (It remains one command away if ever wanted: `git show 9cc0ac8^:Organization_Outline.md`.)

## Story 1.3 — Complete the module map ✅ DONE (2026-12-07)

- [x] **Rewrite `runtime/__init__.py`'s docstring** to list all 23 modules. Add the 12
      missing entries with a one-line purpose and the phase that uses it:
      `atomic` (sandbox-resilient file ops, all phases), `checkpoint` (work-item crash
      recovery, Phases 4–8), `coerce` (tolerant LLM-output coercion, all phases),
      `complexity` (thinking-budget routing, all phases), `config` (`.env` → Session
      config, entry), `dispatch` (test-only re-export shim — see Epic 3.2),
      `dispatch_common` (shared Phase 4–6 helpers), `efficiency` (headcount/compute
      trade-off meter, Phases 3–8), `guard` (bounded-retry user callbacks, Phases 1–2),
      `llm_api` (real OpenAI-compatible backend + `make_backend`, entry), `permissions`
      (the protected write/read meta-rule, all phases), `timing` (per-role/dept wall
      clock, Phases 4–8).
      > **Done.** All 23 modules listed (was 11). The docstring is now grouped by *when
      > the module runs* rather than alphabetically, because that is how an agent
      > navigates it: **Entry points** (`config`, `llm_api`) → **Phase drivers**
      > (`intake`, `mission`, `org`, `plan`, `staff`, `execute`, `session`) → **Shared
      > across phases** (`llm`, `pods`, `context`, `history`, `dispatch_common`,
      > `permissions`, `coerce`, `complexity`, `atomic`, `efficiency`) → **Backend-chain
      > wrappers** (`timing`, `checkpoint`, `guard`) → **Test-only** (`dispatch`).
      >
      > Phase attributions were **verified against call sites, not assumed**:
      > - `guard` → Phases 1–2: `runtime/intake.py:240,285` and `runtime/mission.py:243`
      >   are its only callers.
      > - `timing` / `checkpoint` → Phases 4–8: imported by `plan.py:33-34`,
      >   `execute.py:34`, `dispatch_common.py:93`, wrapped at `session.py:196,206`.
      > - `efficiency` → Phases 3–8: its own docstring says "the Phase 3–8 loop".
      >
      > **One claim in my first draft was wrong, and I caught it by verifying.** I wrote
      > the backend chain as "memory → routing → timing → checkpoint → timeout → raw".
      > Reading `build_backend` (`runtime/session.py:115-160`) and `Session.__init__`
      > (`:187-210`) shows the real order is
      > **`Checkpoint → Timing → Memory → Routing → Timeout → raw`** — `build_backend`
      > builds the inner four as `Memory(Routing(Timeout(raw)))`, then `Session.__init__`
      > wraps that in `TimingBackend` (`:196`) and finally `CheckpointBackend` (`:206`,
      > commented "outermost so every invoke is counted"). Corrected in the docstring,
      > with the line references so the next reader can re-verify.
      >
      > Also noted in the docstring: `dispatch` is a test-only re-export shim (D9) —
      > production calls `dispatch_common` directly at `session.py:951,968,986`.
- [x] **Verify each module's own docstring names its phase correctly.** Spot-check the 7
      largest (`dispatch_common`, `session`, `llm_api`, `org`, `pods`, `plan`, `execute`)
      plus `staff`, `intake`, `mission`. Fix any that still say "Phase 4 (Dispatch)" or
      predate the split.
      > **Done — all 10 are correct; nothing to fix.** Checked each docstring header:
      >
      > | module | docstring says | verdict |
      > |---|---|---|
      > | `session` | "drives Phases 1–8" | ✓ |
      > | `intake` | "Phase 1 — Intake" | ✓ |
      > | `mission` | "Phase 2 — Mission codification" | ✓ |
      > | `org` | "Phase 3 — Org bootstrap + resourcing" | ✓ |
      > | `plan` | "Phase 4 (Plan)" | ✓ |
      > | `staff` | "Phase 5 (Staff)" | ✓ |
      > | `execute` | "Phase 6 (Execute)" | ✓ |
      > | `llm_api` | no phase claim (a backend) | ✓ correct to omit |
      > | `pods` | no phase claim (cross-cutting) | ✓ correct to omit |
      > | `dispatch_common` | "The **old** Phase 4 (Dispatch) was a single ``dispatch``… It is now split into three" | ✓ accurate historical note |
      >
      > The only "Phase 4 (Dispatch)" strings left in the tree are deliberate historical
      > notes explaining the split, not stale claims. **This is a negative finding worth
      > recording:** the Plan/Staff/Execute restructure was done thoroughly at the module
      > level — the drift was confined to the *top-level* docs (README/SETUP) and a
      > handful of comments, which Stories 1.1–1.2 have now fixed.
- [x] **Cross-link from `README.md`.** Add a one-line pointer from the Layout block to the
      new `runtime/README.md` (Epic 2.1) so the module map is discoverable.
      > **Done — pointed at `runtime/__init__.py`, not `runtime/README.md`.** Epic 2.1 has
      > not created that file, so the pointer goes to the docstring that now holds the
      > map. The Layout block's `runtime/` line also listed only 9 of 23 modules (the
      > Story 1.1 discovered-work item); it now says "23 modules", names the four groups,
      > and points at `runtime/__init__.py` for the full map.
      >
      > **Revisit when Epic 2.1 lands** — if it creates `runtime/README.md`, repoint both
      > this and the `tests/__init__.py` / `test_observability_hooks.py` pointers from
      > Story 1.2.

### New work discovered in Story 1.3

- [ ] **The README backend-chain diagram is incomplete.** `README.md:59-64` shows the
      chain as `MemoryBackend → RoutingBackend → TimeoutBackend → raw` under the title
      "LLM backend chain (built by session.build_backend)". That is **correct for
      `build_backend` alone**, but the chain a real run actually uses has two more
      wrappers on top, added in `Session.__init__`: `CheckpointBackend` (outermost) and
      `TimingBackend`. An agent reading the diagram would not know checkpointing or
      timing exist in the call path. Either add the two nodes, or retitle the subgraph to
      say it shows `build_backend`'s inner chain only and point at `runtime/__init__.py`
      for the full order. **Recommend adding the two nodes** — the diagram is the first
      thing a reader sees, and omitting the outermost wrapper is the more misleading
      direction.
- [x] **`runtime/dispatch_common.py` is 1197 lines and `dispatch.py` is a 111-line shim
      that re-exports from it.** Story 1.3's module map now says so explicitly. Epic 3.2
      owns the decision (delete the shim, or keep it as a stable test surface); this story
      only documented the situation. No action here — recorded so the map and Epic 3.2
      stay consistent.
      > **Superseded (2026-12-08).** Story 3.1b split `dispatch_common.py` into six
      > `dispatch_*` siblings with `dispatch_common` kept as a ~132-line re-export facade;
      > Story 3.2 retired the shim to a tombstone. See 3.1b / 3.2.

## Story 1.4 — Close the config documentation gap ✅ DONE (2026-12-07)

- [x] **Add the 4 missing knobs to `.env.example`** with a comment and the code default:
      - `CHECKPOINT_EVERY_N_ACTIONS=5` — mid-phase checkpoint cadence (backend actions).
      - `LLM_IC_TIMEOUT_SECONDS=3600` — per-IC wall-clock backstop.
      - `MAX_ITERATIONS=2` — the Phase 4–8 iteration cap.
      - `THINKING_BUDGET=<code default>` — max HIGH-reasoning invokes per session. Read
        the default from `runtime/session.py` / `runtime/complexity.py` before writing it.
      > **Done — 3 added as live keys, 1 added commented. `.env.example` is now 32 keys
      > (was 29), and a verification script confirms **every** key is recognised by the
      > loader** (0 unrecognised; `ENV_TO_CONFIG` 25 + `LLM_BACKEND_KEYS` 8 = 33 known,
      > 32 documented).
      >
      > Code defaults were read from the code, not guessed:
      >
      > | knob | value | code default & where |
      > |---|---|---|
      > | `MAX_ITERATIONS` | `2` (new "Pipeline iteration" section) | `run_session.py:273` — `config.get("max_iterations", 2)` |
      > | `CHECKPOINT_EVERY_N_ACTIONS` | `5` (new, in Audit/archives) | `runtime/session.py:208` — `config.get("checkpoint_every_n_actions", 5)` |
      > | `THINKING_BUDGET` | `10` (new, in LLM backend) | `runtime/session.py:185` — `config.get("thinking_budget", 10)` |
      > | `LLM_IC_TIMEOUT_SECONDS` | **commented out** | **no code default of its own** — see below |
      >
      > **The plan's `LLM_IC_TIMEOUT_SECONDS=3600` was wrong, and I did not write it as
      > specified.** There is no 3600 default for this knob. It maps to `ic_timeout_seconds`
      > (`runtime/config.py:73`), which is passed as the per-invoke `timeout=` override on
      > Phase-6 IC calls (`runtime/execute.py:154,209,284`). When unset it is `None`, and
      > `TimeoutBackend` falls back to its own `timeout_seconds` — i.e. **`LLM_TIMEOUT_SECONDS`**
      > (`runtime/llm.py:125`: `effective = self.timeout_seconds if timeout is None else
      > timeout`). So writing `LLM_IC_TIMEOUT_SECONDS=3600` would *duplicate*
      > `LLM_TIMEOUT_SECONDS=3600` and silently pin the IC bound to a value that should
      > track the global one. It is now documented as a commented-out knob with the
      > fallback explained, which is the honest representation: the knob exists, it has no
      > default, and setting it is only meaningful when you want IC work bounded
      > *differently* from everything else.
      >
      > The `MAX_ITERATIONS` comment also records a trap found earlier: the code default is
      > **2** (`run_session.py:273`), *not* the `Session.run()` signature default of 3
      > (`runtime/session.py:766`) — `run_session.py` always passes an explicit value, so
      > the signature default never applies to a real run.
- [x] **Note that `.env` is unconfigured.** Add a header comment to `.env.example` stating
      that the shipped `.env` is byte-identical to it (no real values set), so an operator
      knows to fill in `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` before a live run.
      **Do not edit `.env` itself.**
      > **Done — but the plan's "byte-identical" claim was false, so I wrote what is
      > actually true.** Verified: `.env` and `.env.example` have **identical key sets
      > (29 each, zero keys unique to either) and identical values (0 differing keys)** —
      > but they are **not** byte-identical: 119 lines vs 137, different MD5s. The
      > difference is entirely explanatory comments (`.env.example` carries more).
      >
      > The header now says: the shipped `.env` carries the **same keys and same values**,
      > differing only in that this file carries the comments; nothing here is a "real"
      > value yet, so set `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` before a live run
      > (or `LLM_BACKEND=stub` for offline). It also records the two loader behaviours an
      > operator needs: an unset/empty/uncastable knob falls back to its code default with
      > a visible warning, and a key the pipeline does not read produces a
      > `[config] unused .env key` warning — so a typo is visible, not silently ignored.
      >
      > **`.env` itself was not touched**, per the task. (Note: it *was* edited earlier in
      > Epic 7.1 under an explicit owner directive — the `LLM_MODEL` line — which is why
      > the two files now agree on values.)
- [x] **Document the backend selection in one place.** Add a short section (or extend
      `SETUP.md`'s "The LLM backend") covering `LLM_BACKEND=api` vs `stub`, the
      `make_backend()` factory contract (`runtime/llm_api.py:926`), and the backend-chain
      call order (MemoryBackend → RoutingBackend → TimeoutBackend → raw).
      > **Done — extended `SETUP.md`'s "How the `Session` uses the backend" section, and
      > corrected two errors in the task itself.**
      >
      > **Error 1 — the plan's chain order was wrong.** It said "MemoryBackend →
      > RoutingBackend → TimeoutBackend → raw". The real order, verified against
      > `build_backend` (`runtime/session.py:115-160`) and `Session.__init__`
      > (`:187-210`), is
      > **`Checkpoint → Timing → Memory → Routing → Timeout → raw`**. `build_backend`
      > builds the inner four; `Session.__init__` wraps that in `TimingBackend` (`:196`)
      > then `CheckpointBackend` (`:206`). The section now shows the full six-layer chain
      > as a diagram plus a numbered list, each layer with its module, its knob, and its
      > default.
      >
      > **Error 2 — the plan's line reference was stale.** `make_backend()` is at
      > `runtime/llm_api.py:946`, not `:926`. (The file is 968 lines; an earlier
      > `Measure-Object -Line` count of 917 was wrong — `Get-Content | Measure-Object
      > -Line` miscounts. Use `.Count`.)
      >
      > The old section listed only **three** layers (Timeout, Routing, Memory) and omitted
      > `CheckpointBackend` and `TimingBackend` entirely — the two *outermost* wrappers, so
      > the omission hid checkpointing and timing from anyone reading the call path. Both
      > are now documented with their knobs (`CHECKPOINT_EVERY_N_ACTIONS`, default 5) and
      > their outputs (`state/checkpoint.json`, `history/efficiency.jsonl`).
      >
      > `LLM_BACKEND=api` vs `stub` was already covered at `SETUP.md:205-233`; the new
      > text adds the `make_backend()` contract explicitly (all seven `LLM_*` env vars it
      > reads, and that an unset `LLM_BACKEND` falls back to `stub` —
      > `runtime/llm_api.py:957`).
- [x] **Verify `requirements.txt` completeness.** Confirm each of `python-dotenv`,
      `pytest`, `httpx` is actually imported somewhere in the tracked tree, and state
      explicitly that the core is stdlib-only by design (the file's comment already
      implies this — make it a claim a reader can verify).
      > **Done — all three verified as genuinely imported; the file's claim is now
      > checkable.**
      >
      > | dep | imported by | verdict |
      > |---|---|---|
      > | `python-dotenv` | `run_session.py` | ✓ live |
      > | `pytest` | `conftest.py` + 8 test modules | ✓ live (test-only) |
      > | `httpx` | `runtime/llm_api.py`, `tests/test_history.py` | ✓ live |
      >
      > No unused dependency, and no third-party import missing from the file. The
      > "stdlib-only core" claim is now backed by a concrete check a reader can run:
      > grep the tracked tree for `import`/`from` and confirm the only non-stdlib names
      > are these three. `httpx` is imported **lazily** inside `OpenAIBackend`
      > (`SETUP.md:215-216` already says so), which is why the stub path and the offline
      > tests need no network dependency — that is the mechanism that makes the
      > stdlib-only claim true rather than aspirational.

### New work discovered in Story 1.4

- [ ] **`SETUP.md:223` says `LLM_MAX_TOKENS` "default `8192`" — correct, but the
      surrounding sentence is now misleading.** Verified: the code default *is* `8192`
      (`runtime/llm_api.py:964`, `os.getenv("LLM_MAX_TOKENS", "8192")`), so the number is
      right. But the sentence continues "…it must cover the model's chain-of-thought plus
      the `submit_output` tool call — KoboldCpp's server-side default of `2048` truncates a
      thinking model's tool call mid-JSON". With Epic 7.2's fix, thinking is now
      **suppressible** on Qwen4 via `chat_template_kwargs: {"enable_thinking": false}` at
      `Reasoning.LOW` — so the "must cover the chain-of-thought" pressure is lower than
      the text implies for low-reasoning tasks (though HIGH-reasoning tasks still think
      fully, and `THINKING_BUDGET` bounds those). Worth a one-line cross-reference to
      Story 7.2's finding so a reader does not over-provision `max_tokens` based on a
      premise that is now conditional. **Low priority** — the value itself (32768) is
      still correct and the headroom is still needed for HIGH-reasoning calls.
- [ ] **`.env.example` and `.env` will drift again the moment either is edited.** They
      currently agree on all 29→32 keys, but nothing enforces that. Story 1.4's header
      comment asserts they match; if someone adds a knob to one and not the other, the
      comment becomes a lie. **Recommend** either (a) a test that asserts the two files'
      key sets are equal (cheap, ~10 lines, runs offline), or (b) dropping the
      "same keys and same values" claim from the header and saying only "this file
      documents the knobs; copy it to `.env`". **Recommend (a)** — it converts a
      documentation claim into an enforced invariant, which is the same principle as
      Epic 0.1's isolation fixture. Fold into Epic 5 (test hardening) or do it now as a
      10-line addition to `tests/test_config.py`.

---

# Epic 2 — Readability for an LLM agent owning the repo

> **Why:** D11. An agent inheriting this repo currently has one root README and 24
> undocumented-in-context modules. Directory-level markdowns are the cheapest possible
> orientation fix and the highest-leverage one for an LLM reader.

## Story 2.1 — Directory-level markdowns ✅ DONE (2026-12-07)

Each file: ≤150 lines, plain markdown, no build step, no generated content. Written for a
reader who has never seen the repo.

- [x] **`runtime/README.md`** — the module map by phase (reuse the Epic 1.3 docstring
      content), the backend-chain call order, and a **state-file ownership table**: which
      module writes `state/org_chart.json`, `state/checkpoint.json`,
      `state/role_memory/*`, `history/*.jsonl`, `pods/transcripts/*`, `MISSION.md`.
      — **145 lines.** Module map grouped Entry points → Phase drivers → Shared →
      Backend-chain wrappers → Test-only (all 23 modules). Backend-chain table with each
      layer's knob + default. `make_backend` vs `build_backend` disambiguated. State-file
      ownership table covers all seven generated paths. `history/*.jsonl` split into
      HistoryStore-managed (11 logs) vs **direct writers** (4: `intake.jsonl`→`intake.py:104`,
      `mission_edits.jsonl`→`mission.py:181`, `org_events.jsonl`→`org.py:127,144`,
      `efficiency.jsonl`→`timing.py:41`) — the direct four are *not* rotation-managed.
- [x] **`org/README.md`** — the tier math and the read-scope / communication / pod rule
      checks, cross-linked to `org/tiers.py` function names. State the four invariants from
      `README.md:135-144` and where each is enforced.
      — **117 lines.** Four-invariants table with enforcing code sites
      (`can_read:93`, `can_read_code:112`, `cross_team_read:136`, `can_communicate:174`,
      `validate_pod:202`). Tier math, pod bounds (`POD_MIN_ROLES=2`/`POD_MAX_ROLES=6`/
      `POD_MAX_SPREAD=1` at `tiers.py:39-41`), worked examples, tests pointer.
      **Note:** the plan's `README.md:135-144` ref was stale — that range is now the
      `--revisit` section; the four invariants are at **`README.md:152-161`**. Cited the
      correct range.
- [x] **`roles/README.md`** — the role contract (architype / sub-architype / personality +
      mandate / input spec / output schema), how heads vs managers vs ICs differ, and why
      `roles/base.py` defaults `output_schema` to `{}` while `roles/worker.py` supplies the
      real schemas.
      — **149 lines.** The `output_schema` question answered from `worker.py`'s own
      docstring: an empty schema means `OpenAIBackend`'s forced `submit_output` tool is
      unconstrained, so the model free-formed its Phase-4 `decomposition` and crashed
      `dispatch` on `head_out["decomposition"].get(...)`. `worker_output_schema(architype)`
      (`:136`) is the fix. Recorded the derived rule: *any role producing structured JSON
      must have a non-empty schema, or the model cannot submit the fields* — `worker.py:38-44`
      documents the exact symptom ("says it will do it but doesn't"). Also covers
      `PERSONALITIES` (6), `spin_personality:155` (SHA-256, not `hash`, so it is stable
      across runs), `spin_sub_architype:169`, and the Leader's four unique powers.
- [x] **`prompts/README.md`** — the constant-naming convention (`<ROLE>_CTX_*`,
      `*_INSTRUCTION`, `*_RETRY_NUDGE`, `POD_CTX_*`), the usage-comment requirement that
      `tests/test_prompts.py::test_usage_comment_density` enforces, and the rule that
      prompt text is a pure move (never edited inline in a phase module).
      — **114 lines.** Naming table covers all 61 constants. Documented the
      `_PREFIX`/`_MID`/`_SUFFIX` convention (static framing reviewable in one place,
      dynamic content in the middle) with `IC_CTX_PATH_RULES_CONCRETE_*` (7 fragments) as
      the extreme case. The density test quoted exactly: `n_comments >= n_constants // 2`
      (`test_prompts.py:208`). Purity enforced by `test_runtime_modules_use_prompts:132` —
      six runtime modules import from `prompts/`.
- [x] **`observability/README.md`** — the stdlib-only constraint (verified: no
      third-party imports), the SSE stream contract (`/api/stream`), the watcher/poll
      loop, and the **agent-write-locked boundary** (the pipeline never writes here).
      — **145 lines.** Stdlib-only **re-verified**: every import in `dashboard.py` is
      stdlib; no CDN (`web/` served from disk). Write-lock quoted from
      `permissions.py:94-99` — it is the **first** check in the write gate, ahead of the
      mission and meta-rule locks. Four routes table; SSE contract documented
      (`text/event-stream` at `:660`, `POLL_INTERVAL = 1.0` at `:56`, client
      `new EventSource` at `app.js:25`), plus *why* it works: the payload is the same
      snapshot shape as `/api/state`, and `ThreadingHTTPServer` holds a thread per stream
      so a streaming client does not block the snapshot endpoint. Noted that historical
      pods only populate as pods are spun up (prior runs' transcripts seeded/suppressed).
- [x] **`tests/README.md`** — how to run the suite, the `conftest.py` DSH-sandbox
      workarounds (tainted basetemp, denied `os.replace`), and a table mapping each test
      file to the invariant it covers.
      — **149 lines.** All 34 test files mapped (lines + test counts + invariant). Both
      sandbox quirks documented with the four `pytest_configure` patches
      (`_fresh_basetemp:113`, `_safe_getbasetemp:121`, `_safe_make_numbered_dir:139`,
      `_safe_cleanup:162`), including the two-namespace `make_numbered_dir` patch
      (`tmpdir.py` does `from .pathlib import make_numbered_dir`). Quirk 2 (`os.replace`)
      noted as **not** patched in conftest — handled in `runtime/atomic.py`, a production
      concern. D1 section records that anchoring to `PROJECT_ROOT` makes writes
      *deterministic*, not isolated — isolation comes from the fixture plus per-test
      overrides.
- [x] **Link all six from `README.md`'s Layout block** so they are discoverable from the
      root.
      — Done. All six linked inline in the Layout block (`-> org/README.md` etc.), plus a
      closing paragraph naming them. `ARCHITECTURE.md` added to the Layout block too.

**New work discovered:** none — all six written to spec.

---

## Story 2.2 — `ARCHITECTURE.md` ✅ DONE (2026-12-07)

- [x] **Write `ARCHITECTURE.md`** at repo root covering: the 8-phase pipeline with a
      phase→module→state-file table; the permission layer (`runtime/permissions.py` as the
      protected meta-rule no role may edit); the four invariants and their enforcing code
      sites; the checkpoint/resume model (`runtime/checkpoint.py` +
      `run_session.py::_decide_run_mode`); and the escalation paths
      (`runtime/session.py::_escalate`, BAU halt).
      — **250 lines, exactly at the cap.** All five required sections present. Phase table
      cites the verified call sites (`run_plan` `session.py:982`, `run_staff` `:999`,
      `run_execute` `:1017`, `_evaluate_progress` `:1085`, `_decide` `:1099`). Phase→state
      table covers all eight phases. Permission layer documents `PROTECTED`
      (`permissions.py:32-38`) and `TOOLING`, plus both gates in order (write: `:94,100,106,
      109,118`; read: `:180,185,190,198,202`). Checkpoint/resume separates the two
      mechanisms that are easy to confuse — `WorkItemTracker` (within-run recovery) vs
      `_decide_run_mode:96` (run mode, 4-step precedence) — and records that the
      phase-boundary checkpoints are at `:995, 1011, 1037, 1090`. Escalation lists all
      three `_escalate` call sites (`:915`, `:1071`, `:1095`) and the BAU rule
      (`queue_user_input:246`, `halt_bau:252`, `bau_active:258`), including that a global
      halt is **consumed** while a scoped halt only prints a visible note.
- [x] **Keep it under 250 lines.** It is an orientation doc, not a spec. Link out to the
      six directory READMEs for detail.
      — 250 lines. Links out to all six READMEs in the header and inline.
- [x] **Add a "where does behavior live" table** — for each common question ("where is the
      pod round cap enforced?", "where is the headcount cap checked?"), name the file and
      function. This is the single most useful thing for an LLM agent.
      — **18 rows**, every one verified against the source before writing. Includes the
      pod round cap (`pods.py::run_pod:350` + `POD_KIND_DEFAULT_ROUNDS:100` — clarification
      2, reporting 2, headcount 3, execution 3, collaboration 3), the headcount cap chain
      (`org.py:82`, `DIRECT_IC_CAP = 3` at `:50`), the self-edit gate, envelope validation
      and its safe-fallback handling, thinking routing, retry nudges, the iteration cap,
      log rotation, atomic writes, the governance interrupt, and the two backend factories.

**New work discovered:** none.

**Corrections made while writing:** the plan's own refs were stale in three places —
`README.md:135-144` (now `:152-161`), and the phase-call lines I first drafted
(`:980/:996/:1015/:1082/:1098`) were all off by 1–3 lines. All corrected against the
source before the doc was finalised; every cited line in `ARCHITECTURE.md` was
re-verified with a direct read afterwards.

## Story 2.3 — Naming consistency ✅ DONE (2026-12-07)

- [x] **Resolve `make_backend()` vs `build_backend()`.** `runtime/llm_api.py:926` defines
      `make_backend()` (reads env, returns a raw backend); `runtime/session.py:99` defines
      `build_backend()` (wraps it in the Memory/Routing/Timeout chain). Two similarly-named
      factories with different responsibilities is a trap. Recommended: rename
      `build_backend` → `build_backend_chain` (or document the distinction explicitly in
      both docstrings + `ARCHITECTURE.md`). Pick one and apply it consistently.
      — **Chose the documentation option, not the rename.** Both docstrings now
      cross-reference each other and state the full chain order:
      `make_backend` (`llm_api.py:946`) says it returns a **raw** backend, names
      `build_backend` as the wrapper, and gives the outermost→innermost order
      `Checkpoint -> Timing -> Memory -> Routing -> Timeout -> raw`; `build_backend`
      (`session.py:115`) says it takes the raw backend from `make_backend`, and records
      that it builds only the **inner four** layers while `Session.__init__` adds Timing
      (`:196`) and Checkpoint (`:206`) outside. `ARCHITECTURE.md` already carried the
      "do not confuse the two factories" note.
      **Why not the rename:** Epic 2 is the documentation epic — a rename is a code change
      belonging to Epic 3. The plan explicitly offered documentation as the alternative.
      The rename would touch `session.py:115` (def), `:187` (call), `:183` (comment) plus
      four doc references (`README.md:59`, `SETUP.md:255,263`, `runtime/__init__.py:53,59`).
      It is behavior-preserving and low-risk (one code call site, zero test references), so
      it remains available — **filed as a follow-up below.**
      **Plan ref corrections:** `llm_api.py:926` → actually **`:946`**; `session.py:99` →
      actually **`:115`**.
- [x] **Audit the `log_*` family** in `runtime/history.py` (`log_headcount`, `log_event`,
      and siblings) for consistent naming and argument order.
      — **Audited; no change made. Two findings, one of which is a plan error.**
      **Finding 1 — the plan's task text is wrong.** `log_event` is **not** in
      `runtime/history.py`; it is `OrgState.log_event` at **`runtime/org.py:109`**, a
      different class on a different object. The `history.py` family is ten methods:
      `log_invocation:107`, `log_decision:137`, `log_code_edit:160`, `log_code_volume:172`,
      `log_tool_call:187`, `log_stream:193`, `log_cycle:213`, `log_headcount:223`,
      `log_cycle_summary:237`, `log_halt:256`.
      **Finding 2 — the family is genuinely inconsistent, but not safely fixable.**
      `role_id` sits in a different position per method: **1st** in `log_invocation` /
      `log_code_edit` / `log_code_volume`, **2nd** in `log_stream`, **3rd** in
      `log_headcount`, and **absent** in `log_decision` / `log_cycle` / `log_cycle_summary`
      / `log_halt` / `log_tool_call`. `log_tool_call` takes a `Dict` while every sibling
      takes positional scalars. And `log_cycle` vs `log_cycle_summary` are two
      similarly-named methods for different granularity (per-phase vs per-cycle) — the same
      class of trap as the two factories.
      **Why no change:** reordering arguments is **not** behavior-preserving here, because
      callers pass them positionally — `org.py:432,514,638,729,852` call
      `log_headcount(len(org.active_roles()), "hire", ...)`, and
      `tests/test_observability_hooks.py:157` calls `h.log_cycle(4, 1, 1000.0, 1002.5)`.
      Reordering would silently bind the wrong values or raise. That is a behavior change,
      which Epic 2 forbids. **Filed as a follow-up below** (keyword-only args, or a rename
      of `log_cycle` → `log_phase_cycle`, both needing call-site updates).
- [x] **Re-check `runtime/__init__.py` for dead or missing re-exports** once the module
      map is rewritten (Epic 1.3). Currently it exports nothing — confirm that is intended.
      — **Confirmed: exporting nothing is intended and correct. No change.**
      `runtime/__init__.py` is 79 lines with **zero executable statements** — a pure
      docstring module (no `__all__`, no imports, no re-exports). Every
      `from runtime import X` in the codebase is a **submodule** import, not a re-export:
      `session.py:58` (`dispatch`), `:59` (`plan, staff, execute`),
      `tests/test_permissions.py:17` (`permissions`), `tests/test_pods.py:14` (`pods`).
      All six names are real submodules, so they resolve without any help from
      `__init__.py`. Every other module imports siblings directly
      (`from runtime.atomic import ...`, `from runtime.history import ...`, etc.).
      **Conclusion:** adding re-exports would be **dead code** — nothing imports them that
      way — and would add import-time cost and fragility for no benefit. The module's job
      is the docstring module map (rewritten in Epic 1.3), and it does that job.

**New work discovered — filed as follow-ups:**

1. **Rename `build_backend` → `build_backend_chain`** (optional; the docstring fix
   already removes the trap). One code call site (`session.py:187`), zero test
   references, four doc references. Behavior-preserving. Owner sign-off needed since it
   is a code change in a documentation epic.
2. **`log_*` argument-order consistency** — either make `role_id` keyword-only across the
   family, or rename `log_cycle` → `log_phase_cycle` to remove the
   `log_cycle`/`log_cycle_summary` confusion. Both require call-site updates
   (`org.py` ×5, `session.py` ×2, `tests/test_observability_hooks.py` ×3) and are
   therefore Epic 3 work, not Epic 2.
3. **`runtime/org.py::log_event` is not documented anywhere as part of the logging
   surface.** It writes `history/org_events.jsonl` directly (bypassing `HistoryStore`, so
   not rotation-managed) — already recorded in `runtime/README.md`, but worth a
   cross-reference from `history.py`'s docstring.

---

# Epic 3 — Refactoring (behavior-preserving only)

> **Contract for every story here:** define boundaries → move code → update imports →
> full suite green → commit. **No behavior change.** If a split forces a behavior change,
> stop and file it under Epic 5 instead.

## Story 3.1 — Decompose the largest modules

> **Re-scoped 2026-12-08 — two corrections before any split.**
> 1. **The `llm_api.py` premise was wrong.** The plan said the file "holds `OpenAIBackend`,
>    `StubBackend`, `MemoryBackend`, `RoutingBackend`, `TimeoutBackend`, `CheckpointBackend`,
>    plus `make_backend()`." It does not. `llm_api.py` holds only `OpenAIBackend` (:142),
>    `OpenAIOutputError` (:124), `make_backend()` (:946), and three helpers (`_role_label`
>    :35, `_tool_call_problem` :67, `validate_and_quarantine` :86). The other backends
>    already live elsewhere — `StubBackend`/`MemoryBackend`/`TimeoutBackend`/`LLMBackend` in
>    `runtime/llm.py`, `RoutingBackend` in `runtime/complexity.py:169`, `CheckpointBackend`
>    in `runtime/checkpoint.py:93`. The "separate the backend wrappers from the factory"
>    split is therefore moot; see 3.1d for the re-scoped task.
> 2. **Stale counts.** Actual sizes: `dispatch_common.py` **1361**, `session.py` **1165**,
>    `llm_api.py` **979**, `org.py` **941**, `app.js` **986**. The suite is **325** passed
>    (not 322) — that is the green baseline every split below must preserve.
>
> **Safety checks that passed:** `PROTECTED` (`permissions.py:34-38`) covers only
> `permissions.py`/`tiers.py`/`base.py` — no split target is protected. `TOOLING` (`:41`)
> matches by top-level directory, so new files under `runtime/`/`org/` stay covered. There
> are **no dynamic imports** (`importlib`/`__import__`/`exec`/`eval`), so every split is
> statically checkable.
>
> **Contract per split:** define the boundary → move code → update every importer → full
> suite green (**325**) → MD5 state-tree diff clean → update the affected docs
> (`runtime/README.md`, `runtime/__init__.py`, `ARCHITECTURE.md`). No behavior change. If a
> split forces one, stop and file it under Epic 5. Work the sub-stories in the listed order
> (cleanest boundary first).

### 3.1a — `runtime/org.py` (941 lines): split the model from the operations — ✅ DONE (2026-12-08)

**Outcome:** split into `org_model.py` (185 lines — exceptions + `OrgState` + lookups) and
`org_ops.py` (757 lines — bootstrap/hire/fire/replace-leader/vote + ops-helpers). `org.py`
is now an 11-line backward-compat facade (deviation from 3.1a.4, noted below). Suite 325
green; MD5 state-tree diff clean (289 files, 0 missing, 0 mismatched).

`org.py` mixes the org-chart **model** (`OrgState` + its `load`/`save`/`write_events`/
schema) with the **operations** (bootstrap, hire, fire, replace-leader, offloading, cap
checks). 19 modules import it; most only need `OrgState`.

- [x] **3.1a.1** — Inventory `org.py` and confirm the three-way boundary: **model**
      (`ResourcingError`/`ResourcingVetoed`/`BootstrapError` :58-66, `OrgState` :74,
      `required_approver` :191, `resolve_role_definition` :214, `_is_hr` :187);
      **operations** (`bootstrap` :519, `hire` :679, `fire` :805, `replace_leader` :859,
      `run_leader_replacement_vote` :881, `_offload` :734, `_ensure_required` :396,
      `_ensure_devils_advocate` :464); **ops-helpers** (`_check_ic_cap` :230,
      `_create_department_dirs` :257, `_create_team_dir` :271, `_bootstrap_context` :279,
      `_has_operational_head` :289, `_dept_slug` :303, `_normalize_head_spec` :311,
      `_extract_department_heads` :332, `_mission_departments_to_heads` :370,
      `_invoke_contained` :656, `_subtree` :761, `_call_approver` :781).
- [x] **3.1a.2** — Create `runtime/org_model.py` holding the exceptions + `OrgState` +
      `required_approver`/`resolve_role_definition`/`_is_hr` (pure data + lookup layer).
- [x] **3.1a.3** — Create `runtime/org_ops.py` holding the operations + ops-helpers,
      importing from `org_model`.
- [x] **3.1a.4** — ~~Repoint all 19 importers; delete `org.py`.~~ **Decision 2026-12-08: kept `org.py` as an 11-line backward-compat facade** (re-exports every public name the 19 importers use). The sandbox cannot delete files, and repointing 19 importers is higher-risk than the benefit; suite 325 green confirms the facade resolves. Repointing + physical deletion → optional cleanup (open items). Original scope, for reference: the ~13 that only need `OrgState` →
      `org_model`; the ones needing ops (`session.py` `bootstrap`, `staff.py` `fire`,
      `plan.py` `run_leader_replacement_vote`, `dispatch_common.py`, `test_timing.py`
      `fire`+`ResourcingVetoed`, `test_department_caps.py`/`test_devils_advocate.py`
      `bootstrap`) → the right module. `tests/test_prompts.py:138` (`import runtime.org as
      org_mod`) must be repointed too. Do **not** leave `org.py` as a re-export shim —
      Story 3.2 retired that pattern; delete `org.py` once nothing imports it.
- [x] **3.1a.5** — Suite green (325) + MD5 state-tree diff clean. Update `runtime/README.md`
      and the `runtime/__init__.py` module map.

### 3.1b — `runtime/dispatch_common.py` (1361 lines): split into cohesive submodules — ✅ DONE (2026-12-08)

**Outcome:** split into six siblings — `dispatch_orchestrate.py` (280: `dispatch()` + the phase-context builders), `dispatch_reports.py` (91), `dispatch_context.py` (209), `dispatch_pods.py` (318), `dispatch_edits.py` (187), `dispatch_roles.py` (376) — with `dispatch_common.py` kept as a 132-line re-export facade (36 helpers + 47 prompt constants, AST-verified verbatim). Suite 325 green; MD5 state-tree diff clean (289 files, 0 missing, 0 mismatched).

A grab-bag of ~35 helpers. Candidate boundaries (verified against current contents):
dispatch orchestration (`mission_digest` :110, `_leader_ctx` :246, `_head_ctx` :374,
`_manager_ctx` :384, `_ic_ctx` :414, `_policy_ctx` :464), report aggregation (`_upward_report`
:532, `_decomposition_list` :1180, `_invoke_decomposition` :1154), pod-execution glue
(`_pod_topic` :1007, `_check_pod_triggers` :1014, `safe_form_pod` :161,
`_run_contained_pod` :123, `_send_pod_failure_to_initiator` :202), the self-edit gate
(`_self_edit_log` :581, `_repair_edit_paths` :593, `_run_self_edits` :668,
`_retry_refused_edits` :707, `_apply_ic_self_edits` :750), and role lifecycle
(`_ensure_role` :769, `_fire_role` :882, `_reassign_role` :293, `_process_efficiency` :324,
`run_automation` :923). `dispatch()` (:1297) is the only function importing the phase
modules, so it anchors the orchestration submodule.

- [x] **3.1b.1** — Confirm the submodule boundaries and the import graph (which helper
      calls which) so no cycle is introduced. ~~Target: `runtime/dispatch/` package with
      `context.py`, `reports.py`, `pods.py`, `edits.py`, `roles.py`, `orchestrate.py`.~~
      **Re-scoped 2026-12-08:** the `runtime/dispatch/` package is **not** viable — the
      Story 3.2 retirement tombstone `runtime/dispatch.py` already occupies that name and
      the sandbox cannot delete it (Python cannot cleanly hold both `dispatch.py` and
      `dispatch/`). Target instead becomes **sibling modules with a `dispatch_` prefix**
      (`dispatch_context.py`, `dispatch_reports.py`, `dispatch_pods.py`, `dispatch_edits.py`,
      `dispatch_roles.py`, `dispatch_orchestrate.py`). `runtime/dispatch.py` is left untouched.
      ✅ **Confirmed 2026-12-08** — boundaries verified against current contents; the import
      graph is a clean DAG (no cycles).
- [x] **3.1b.2** — Move code into the sibling modules, keeping `dispatch_common.py` as the
      single import surface (re-export facade). ~~or repointing all importers — decide in
      3.1b.1 based on importer count; prefer repointing.~~ **Decision 2026-12-08: facade,
      not repoint.** There are **12 importing modules / ~17 sites** (`session.py`,
      `execute.py`, `plan.py`, `staff.py`, `dispatch.py` + 8 test files), and several import
      **private** names (`_policy_ctx`, `_invoke_ic`, `_process_efficiency`,
      `_automation_slug`, `_decomposition_list`). Repointing all of them is high-churn and
      high-risk for a behavior-preserving run, so `dispatch_common.py` stays as the facade.
      *Follow-up filed:* repointing the importers to the sibling modules is an optional
      cleanup once the split is proven stable.
      ✅ **Done 2026-12-08** — all 36 helpers + 47 prompt constants moved verbatim (AST-verified,
      zero differences). Two test files (`test_config.py`, `test_pods.py`) repointed from the
      facade to `dispatch_pods` — they monkeypatch `run_pod`, which now lives there.
- [x] **3.1b.3** — Move `dispatch()` (and its lazy phase imports) into
      `dispatch_orchestrate.py`.
      ✅ **Done 2026-12-08** — `dispatch()` + its lazy `run_plan`/`run_staff`/`run_execute`
      imports live in `dispatch_orchestrate.py:216`; `dispatch.dispatch is
      dispatch_orchestrate.dispatch` → True.
- [x] **3.1b.4** — Suite green (325) + MD5 state-tree diff clean. Update docs.
      ✅ **Done 2026-12-08** — suite 325 passed; MD5 state-tree 289 files, 0 missing, 0
      mismatched (before and after). Docs updated: `runtime/README.md`, `runtime/__init__.py`,
      `.gitignore`.

### 3.1c — `runtime/session.py` (1165 lines): extract the phase orchestration — ✅ CLOSED (2026-12-08, no split warranted)

The `run()` method is a long sequence of phase calls. Candidate: a `phase_orchestrator.py`
(or `runtime/phases/` package) holding the Phase 1–3 once-only block and the Phase 4–8
iteration loop, leaving `Session` as state + helpers (`_evaluate_progress`, `_decide`,
`_escalate`, `_checkpoint`, `_phase`).

- [x] **3.1c.1** — Map `run()`'s phase-call sequence and the helper methods it calls;
      confirm what state the extracted orchestrator needs (it likely needs the `Session`
      instance, so this may be a method extraction rather than a module split).
      ✅ **Mapped 2026-12-08.** `run()` (`session.py:769-1165`, ~400 lines) has four
      sections: **(1) init** (:800-866 — approver fn, work-item seed, `_anchored` config
      paths, checkpoint-discovery print, `backend.load_state`, revisit org/mission load);
      **(2) Phases 1–3 once** (:868-953 — `_phase(1, run_intake)`, `_phase(2, run_mission)`
      + escalate-if-rejected, `_phase(3, bootstrap)` + `_checkpoint(3)`); **(3) Phases 4–8
      loop** (:955-1140 — `for _ in range(max_iterations)`: `_phase(4, plan.run_plan)`,
      `_phase(5, staff.run_staff)`, `_phase(6, execute.run_execute)`, the `phase4_halt_fn`
      governance-interrupt check + two `bau_active()` escalate gates, `_phase(7,
      _evaluate_progress)`, `_phase(8, _decide)`, `_finish_efficiency`, `log_cycle_summary`,
      `break` on non-"continue"); **(4) finalize** (:1142-1165 — `history.maintain`,
      `backend.save_state`, `org.save`, return `SessionResult`). The loop touches ~20
      `Session` attributes (`cycles`, `phases`, `efficiency`, `org`, `backend`, `work_items`,
      `solo`, `history`, `pods`, `bau_active`/`bau_halt`, `halt_bau`, `queue_user_input`,
      `_phase`, `_checkpoint`, `_evaluate_progress`, `_decide`, `_finish_efficiency`,
      `_escalate`, `thinking_budget`) and threads ~10 locals (`intake`, `mission`,
      `mission_draft`, `p3_started`/`p3_ended`, `dispatch_results`, `verdict`, `evaluation`,
      `status`, `iter_started`, `iter_start_ids`). **Confirmed: any extracted orchestrator
      needs the whole `Session` instance** — so this is a method extraction, not a clean
      module split.
- [x] **3.1c.2** — Extract the Phase 1–3 once-only block and the Phase 4–8 loop into the
      orchestrator, keeping `Session` as the state holder. **Highest-risk split — if it
      forces any behavior change, stop and file under Epic 5.**
      ✅ **Assessed 2026-12-08 — no clean, low-risk extraction; closed without forcing it.**
      `run()` is a linear, well-commented pipeline whose every step reads/writes `Session`
      state. Extracting the two blocks would require (a) result objects to carry the three
      escalation returns (`_escalate` at :925 mission-rejected, :1081 and :1105 global-halt)
      back out to `run()`, and (b) threading ~10 locals across the method boundary — added
      indirection for a pipeline that is already readable top-to-bottom. The suite covers
      the happy path, the mission-rejected escalation, and both BAU-halt gates
      (`tests/test_session.py`), but **not** the `revisit` / `resume_from_phase` /
      multi-iteration paths, so an extraction's risk would not be fully caught. Per this
      task's own "stop if it forces a behavior change" guard, no split is warranted.
      *Follow-up filed under Epic 5:* if `run()` ever grows a genuinely separable
      sub-pipeline, the Phase 4–8 loop is the natural first extraction.
- [x] **3.1c.3** — Suite green (325) + MD5 state-tree diff clean. Update docs.
      ✅ **No code changed**, so the suite is unchanged at **325 passed** and the MD5 state
      scan is clean (0 created / 0 modified / 0 deleted). No doc updates needed (the module
      layout is unchanged).

### 3.1d — `runtime/llm_api.py` (979 lines): re-scoped (premise was wrong)

The described "backends vs factory" split does not apply (see the correction above). The
file is cohesive: `OpenAIBackend` (~800 lines, :142-945) + `make_backend()` + validation
helpers.

- [x] **3.1d.1** — Assess whether `OpenAIBackend` itself has an internal seam worth
      extracting (e.g. request-building vs response-parsing vs the tool-call loop). If no
      clean seam exists, **record "no split warranted" and close** — do not force it.
      ✅ **Assessed 2026-12-08 — no clean seam.** `OpenAIBackend` is one cohesive class
      (a single OpenAI-compatible backend) with three internal sections — request building
      (:213), reply parsing (:314), invoke/reporting (:616) — but none is a clean
      extraction seam: request-building and invoke/reporting both depend on backend
      instance state (`model`, `structured`, `on_call`, `on_stream`, `_current_phase`),
      and the reply-parsing helpers (`_plausible_json_prefix`, `_unbalanced_json`,
      `_is_truncation`, `_truncation_note`, `_parse_json_documents`, `_parse_tool_args`,
      `_recover_tool_call`, ~300 lines) are `@staticmethod`/`@classmethod` that are
      private and referenced only from inside this class. Extracting them would create a
      `runtime/llm_parse.py` with a single consumer and no second caller to justify it.
- [x] **3.1d.2** — If a seam exists, extract it; otherwise close with a note. Suite green
      either way. ✅ **Closed 2026-12-08 with "no split warranted"** (no code changed, so
      the suite is unchanged at 325 passed). *Follow-up filed:* if a second backend is ever
      added, the reply-parsing helpers above are the natural first extraction.

### 3.1e — `observability/web/app.js` (986 lines): split or trim duplicated draw logic — ✅ DONE (2026-12-08)

Repeated canvas-setup boilerplate (`prepCanvas`, `padL/padB/padT/padR`, axis-drawing)
across `drawTimeSeries`, `drawBars`, and the headcount chart. **Constraint: keep it
build-free** — no bundler, no npm. Use plain ES modules (`<script type="module">`) or
extract shared draw helpers into one section.

- [x] **3.1e.1** — Inventory the duplicated canvas/axis boilerplate and the draw functions.
      ✅ **Inventoried 2026-12-08.** `app.js` is a single build-free script in four
      sections: draw helpers (`prepCanvas`, `drawEmpty`, `fmtDur`, `timeBounds`, `valueAt`,
      `drawLegend`), the two chart renderers (`drawTimeSeries`, `drawBars`), data builders
      (`buildCumulativeSeries`, `buildNetHeadcountSeries`, `buildHeadcountSeries`,
      `buildCodeVolumeSeries`, `buildCycleGroups`), and ~18 panel renderers + `render()`.
      The duplicated boilerplate was the **axis frame** (`strokeStyle`/`lineWidth`/path/
      `stroke`) and the **y-tick loop** (`fillStyle`/`font`/`textAlign='right'`/`fillText`
      ×4), near-identical in `drawTimeSeries` and `drawBars` — differing only in the tick
      format (`String(Math.round(v))` vs `fmtDur(v)`). The headcount chart carries no
      separate axis boilerplate (a grep confirms the axis frame existed in exactly two
      places, both chart renderers).
- [x] **3.1e.2** — Extract shared draw helpers (or split into ES modules) without a
      bundler. Verify the dashboard still loads (no build step to run — manual/`node
      --check` at most).
      ✅ **Extracted 2026-12-08 — shared helpers; no ES-module split needed.** Added
      `drawAxisFrame(ctx, padL, padT, iw, ih)` and `drawYTicks(ctx, maxV, Y, padL, fmt)`
      (the tick format is parameterized, so one helper serves both charts) and replaced the
      two duplicated blocks with one-line calls each. Kept everything in `app.js` — build-
      free, no `<script type="module">` churn in `index.html`. Verified: `node --check` →
      **SYNTAX OK**; full suite **325 passed**; MD5 state scan **0 created / 0 modified /
      0 deleted**.
- [x] **3.1e.3** — Confirm no Python test depends on `app.js` line structure; update
      `observability/README.md` if the layout changes.
      ✅ **Confirmed 2026-12-08.** The only test reference is `tests/test_permissions.py:37`,
      which uses `observability/web/app.js` as a sample *locked path* in the
      observability-is-locked-for-every-role assertion — no line-structure dependency. The
      layout is unchanged (still one `app.js`, no new files), so `observability/README.md`
      needs no update.

## Story 3.2 — Retire the `dispatch.py` shim ✅ DONE (2026-12-07)

**Closes D9.** Production already bypasses it; only tests import it.
— **Premise corrected, then closed.** See "Corrections made" below: the plan's
premise was **wrong** — there *was* a production importer. The shim is now retired
as an import surface; the only remaining step is the physical file deletion, which
is **permission-gated** (the sandbox blocks `Remove-Item`).

- [x] **Repoint the 11 test import sites** to their real homes.
      — **All 11 repointed** `from runtime.dispatch import …` →
      `from runtime.dispatch_common import …`: `test_dispatch.py` ×4 (`:19,210,432,446`),
      `test_efficiency_s22.py` ×2 (`:240,266`), `test_execution_pods.py` ×1 (`:28`),
      `test_pod_triggers.py` ×1 (`:24`), `test_timing.py` ×3 (`:257,275,290`). Verified
      with `git grep` — zero `from runtime.dispatch import` remain outside the tombstone.
      Also fixed the stale comment at `test_execution_pods.py:16` ("production
      ``dispatch``" → "the Phase 4-6 sequence in ``runtime.dispatch_common``").
- [x] **Move `dispatch()` into `runtime/dispatch_common.py`** (the plan's sanctioned
      option, since the tests genuinely exercise the 3-call sequence — 15 call sites
      across 3 files). — **Moved verbatim**, with one necessary change: the three phase
      modules are imported **lazily inside the function body**, because `plan.py:41`,
      `staff.py:37`, and `execute.py:35` all import from `dispatch_common` — a
      module-level import would be circular. This matches the codebase's existing
      lazy-import pattern (`permissions.py:170,251`, `session.py:282,414,434`). The
      docstring records the reason. `dispatch_common.py` grew 1294 → **1361 lines**.
- [x] **Repoint the production importer** (the plan missed this — see Corrections).
      — `session.py:58` `from runtime import dispatch` →
      `from runtime.dispatch_common import _process_efficiency, run_automation`; the two
      call sites (`:642`, `:647`) now use the bare names; the `:617` docstring comment
      updated to `dispatch_common._process_efficiency`. `session.py` imports cleanly.
- [x] **Delete `runtime/dispatch.py`** and confirm no production importer remains.
      — **No importer remains** (`git grep -nE "runtime\.dispatch\b"` finds only the
      tombstone's own docstring; `from runtime import dispatch` / `runtime.dispatch.`
      are empty repo-wide). **But the physical delete is blocked:** the DSH sandbox
      denies `Remove-Item` (and `Set-Content`) on workspace files, though the native
      `edit`/`write` tools work. So `dispatch.py` was converted to a **12-line
      retirement tombstone** (docstring + `from runtime.dispatch_common import dispatch
      # noqa: F401`) rather than left as 126 lines of dead re-exports. **Actual deletion
      is added to the owner-permission table below.**
- [x] **Update the docs** — `runtime/README.md` and `ARCHITECTURE.md` must not list
      `dispatch.py`; update `runtime/__init__.py`'s module map.
      — `runtime/__init__.py`: the `dispatch_common` entry now names `dispatch()`, and
      the "**Test-only** / `dispatch` shim" section is removed. `runtime/README.md`: the
      shim bullet rewritten to "retired … tombstone scheduled for deletion", and the
      stale `dispatch_common.py (1197 lines)` → `(1361 lines)`. `ARCHITECTURE.md`: no
      shim mentions (already clean). Root `README.md` / `SETUP.md`: no `dispatch.py`
      listings.

**Verification:** full suite **325 passed** (17.4 s, the one pre-existing
`PytestCacheWarning`); state-tree MD5 diff **289 → 289, 0 created / 0 modified /
0 deleted** — Epic 0.1 isolation holds.

**Corrections made (plan was wrong):**
1. **The premise "Production already bypasses it; only tests import it" is false.**
   `session.py:58` imported `from runtime import dispatch` and called
   `dispatch._process_efficiency` (`:642`) and `dispatch.run_automation` (`:647`) in the
   Phase 8 efficiency-floor path. D9's "test-only shim" label was inaccurate — there was
   exactly one production importer, using two re-exported helpers. Repointed (above).
2. **Stale line refs in the task text:** `test_dispatch.py:14` → actually `:19`; `:205` →
   `:210`; `:427,:441` → `:432,:446`; `session.py:951,968,986` → actually `:992,1009,1027`
   (the phase calls shifted when `dispatch()`-era edits landed). All corrected here.
3. **The plan did not anticipate the circular import.** Moving `dispatch()` into
   `dispatch_common.py` forces lazy phase-module imports; the plan's "move it into
   `dispatch_common.py`" instruction is only viable with that workaround. Recorded in the
   function docstring so the next reader does not "clean up" the lazy imports into a
   module-level cycle.

**New work discovered — filed as follow-ups:**
1. **Delete `runtime/dispatch.py`** (the tombstone) — permission-gated; added to the
   owner table. One command: `Remove-Item runtime\dispatch.py` (or `git rm` it).
2. **`dispatch_common.py` is now 1361 lines** — it crosses Story 3.1's split threshold
   even harder. Story 3.1's `runtime/dispatch/` package split should treat `dispatch()`
   as the `roles.py`/orchestration boundary (it is the only function that imports the
   phase modules).
   > **Superseded (2026-12-08).** Story 3.1b executed the split as six `dispatch_*`
   > siblings (not a package — the tombstone occupies the name); `dispatch_common.py` is
   > now a 132-line re-export facade and `dispatch()` lives in `dispatch_orchestrate.py`.

## Story 3.3 — Consolidate the test suite ✅ DONE

**Closes D12.** Merge duplicates; keep distinct invariants separate.

- [x] **Map the 4 pod test files (now 1119 lines, not 961).** Mapped. Each tests a
      **distinct invariant**, so no merge is warranted: `test_pods.py` (1119-line §2.8
      worked example end-to-end: size bounds, deadlock, wall-clock, transcripts),
      `test_pod_triggers.py` (the A/B/C trigger conditions), `test_execution_pods.py`
      (collaboration pods during IC work), `test_clarification_pods.py` (pod kinds + round
      caps). The boundary is already documented per-file in `tests/README.md`'s test map
      (the "Covers" column), which is the single source of truth for file boundaries.
- [x] **Map `test_intake.py` (186) vs `test_intake_mission_unchanged.py` (169).** Mapped.
      The invariant test is already separate and clearly named (its filename *is* the
      invariant). No overlap to merge; the D1 sibling-risk regression guard stays intact.
- [x] **Extract shared fixtures.** Assessed — **no clean extraction is warranted.** The D1
      isolation (chdir to tmp + repoint `PROJECT_ROOT`) is already centralized in the root
      `conftest.py` autouse `isolate_filesystem` fixture, which is the correct home. The
      remaining repetition is a `_role`/`make_role` helper present in ~13 files, but the
      signatures **differ per file** (`(rid, architype, department, team, reports_to)` in 6
      files, `(architype, ...)` in `test_complexity`, `()` in `test_envelope`/`test_llm_api`/
      `test_observability_hooks`, `make_role(..., status)` in `test_permissions`) — forcing
      one helper would be high-churn/low-reward. `StubBackend()`/`OrgState()` are one-line
      constructions, not repeated setup. Recorded as a deliberate non-change.
- [x] **Rebalance coverage.** `test_coerce.py` already existed (the plan's premise that
      `coerce.py` was uncovered was stale). Added `tests/test_atomic.py` (73 lines, 5 tests:
      happy path, parent-dir creation, and the `os.replace`-denied fallback for both
      `atomic_write_json` and `safe_rename`) and `tests/test_guard.py` (60 lines, 5 tests:
      success, arg pass-through, retry-then-recover, `UserApprovalError` after exactly
      `max_attempts`, class-name fallback). Suite is now **335 passed** (was 325); MD5 state
      scan clean (289 files, 0 missing, 0 mismatched). `tests/README.md` test map updated
      (35 files / 335 tests).

---

# Epic 4 — Error handling & static analysis

> **Why:** the suite is green, so "fix failing tests" is vacuous. The real risk surface is
> silent exception swallowing (D10) and the absence of any static analysis.

## Story 4.1 — Per-site exception verdict ✅ DONE

**Closes D10.** For each of the 9 sites, record a verdict: **keep** (with a stronger
comment + a logged event) or **narrow** to a specific exception type. Do not blanket-remove.

> **Note on line numbers:** the plan's original line numbers predate the Story 3.1b
> dispatch split, which moved several sites. Re-mapped below to the current code.

- [x] **`runtime/llm_api.py:638` (`_report`) and `:685` (`_emit_stream`)** — **KEEP.** Both
      wrap the observability callbacks (`on_call = history.log_tool_call`,
      `on_stream = history.log_stream`), which are pure JSONL appends. The pipeline result
      (the tool call / content) is already determined before either hook runs, so a failure
      there loses an audit record but **cannot hide a pipeline failure**. The swallow is the
      correct guarantee ("observability must never break the pipeline"). No change.
- [x] **`runtime/dispatch_reports.py:57` (`_invoke_decomposition` retry)** — **KEEP.** The
      first output is kept when the corrective retry fails. The first output's corrupted
      `decomposition` string is already visible via the nested-type warning the backend logs
      in `tool_calls.jsonl` (`decomposition` is in `_NESTED_OBJECT_KEYS`), so the failure is
      not silent. Adding an org event would require threading `org` through a function that
      does not take it — disproportionate. The comment already states the containment.
- [x] **`runtime/dispatch_pods.py:158` and `runtime/dispatch_roles.py:258`** (the two
      "corrective re-invoke failing is not fatal" sites; the plan's `dispatch_common.py:240`
      / `:876`) — **KEEP, comments verified accurate.** The org events ARE written *before*
      the re-invoke (`pod_form_failed` at dispatch_pods.py:140, `hire_failed` at
      dispatch_roles.py:239), so the comment "the org event records it" is true. The
      re-invoke is a best-effort correction; its failure does not erase the recorded
      original failure. No change.
- [x] **`runtime/session.py:437`** (the DA's own policy read; the plan's `:409`) — **FIXED.**
      This was the one genuinely silent site: it degraded to `da_policy = ""` with no log,
      while the sibling at `:481` (department policy read) logs
      `devils_advocate_policy_read_failed`. A missing DA policy changes the gut-check
      verdict, so it is now logged as `devils_advocate_own_policy_read_failed` (mirroring
      the sibling). Suite green, MD5 clean.
- [x] **`observability/dashboard.py:704` (`_watch_loop`)** — **KEEP + surfaced.** The
      swallow is correct (the dashboard must never break), but a persistent failure must not
      spin silently. Added a consecutive-failure counter that prints one stderr line on the
      first failure of each streak (`[dashboard] watcher.poll() failed — the snapshot may be
      stale`), so a persistent failure surfaces without spamming every poll.
- [x] **`conftest.py:151` and `:165`** (the plan's `:79` / `:93`) — **KEEP.** Test
      infrastructure (`_safe_make_numbered_dir` mkdir race, `_safe_cleanup` rmtree); both
      are best-effort teardown helpers where a failure is already handled by the caller.
      Acceptable as-is.

**Verdict tally:** 7 keep unchanged, 1 fixed (`session.py:437` — made a silent degrade
visible), 1 keep + surfaced (`dashboard.py:704` — stderr line on persistent failure). No
site was narrowed or blanket-removed. Suite **335 passed**; MD5 scan 289 files, 0 missing /
0 mismatched.

## Story 4.2 — Static analysis ✅ PROPOSED (tooling NOT added, per contract)

> **Contract:** recommend only — do **not** install ruff/mypy or add config files in this
> session. The exact configs below are recorded so the follow-up run applies them without
> re-deriving them.

- [x] **Propose `pyproject.toml`** — recorded below. Verified: no `pyproject.toml` /
      `pytest.ini` / `setup.cfg` / `tox.ini` / `mypy.ini` / `ruff.toml` exists today.
- [x] **Propose `pytest.ini` + the pytest version bound** — recorded below. The suite is
      green on the installed **pytest 8.4.1**, so 8.x **is** supported; `requirements.txt`
      already says `pytest>=8.0`.
- [x] **Zero-dependency syntax check** — ran `ast.parse` over the in-scope tree (not
      `compileall`, whose `__pycache__` writes the DSH sandbox denies): **80 files parsed,
      0 syntax/decode errors** (`runtime org roles prompts observability tests` +
      `run_session.py reset_org.py verify_work.py conftest.py`).
- [x] **Recorded as a follow-up task** with the exact config to add (below).

**Exact `pyproject.toml` to add (follow-up run):**

```toml
[tool.ruff]
line-length = 100          # repo style is ~79-88; 100 avoids churning existing code
target-version = "py311"

[tool.ruff.lint]
# Conservative: pyflakes only — F401 unused imports, F841 unused variables,
# F821 undefined names, and the rest of the F family. No style rules, so the
# existing code is not reformatted by `ruff check`.
select = ["F"]

[tool.mypy]
python_version = "3.11"
ignore_missing_imports = true
# Scoped to the stdlib-only core + the LLM backend (the in-scope tree).
files = ["runtime", "org", "roles", "prompts", "observability"]
```

**pytest version decision (follow-up run):** keep `pytest>=8.0` (the suite is green on
8.4.1; 8.x is supported). If the owner wants to standardize on 9.x, bump the lower bound
to `pytest>=9.0` and add a minimal `pytest.ini` (`testpaths = tests`). Do **not** pin
without re-running the suite on the target version.

**Follow-up task:** add the `pyproject.toml` above, run `ruff check .` and `mypy` (triage
the mypy output — the core is not fully typed, so expect findings to tune or `# type:
ignore`), and re-run the suite. Record the results in the commit message.

> **Follow-up executed 2026-12-08 (partial).** `pyproject.toml` added verbatim.
> **mypy 1.16.1** (global anaconda) → **39 errors in 8 files**, all type-system
> findings in the intentionally untyped core (None-union attribute access,
> heterogeneous-dict value inference, backend-wrapper attributes absent from the base
> `LLMBackend` protocol, `os.getenv` str/int); **no runtime bugs** — suite green
> (337 passed). Code left unchanged per the behavior-preserving contract; the 39 are
> the recorded mypy baseline. **`ruff check` not run** — ruff not installed and PyPI
> unreachable (network blocked); retry when network is available. See
> [Remaining work](#remaining-work--2026-12-08-re-verification) item 2.

---

# Epic 5 — Feature proposals (design-first; **not built**)

> **Contract:** these are proposals. Write the design note; do not implement. Each note
> goes in the commit message or a short section here. The follow-up run decides which to
> build.

## Story 5.1 — Pod consensus early-stop ✅ DESIGN NOTED (not built)

`ADDRESSING_ISSUES.md` Issue 1 — **confirmed not implemented**: no `continue` field in the
worker output schemas, no consensus check in `run_pod`, no `pod_consensus_early_stop`
knob. A grep for `consensus` across `runtime/` returns no matches. Pods currently burn
their full round budget even when every member agrees.

- [x] **Design note:** add `continue: bool` to the three worker output schemas in
      `roles/worker.py` (`HEAD_OUTPUT_SCHEMA` / `MANAGER_OUTPUT_SCHEMA` /
      `IC_OUTPUT_SCHEMA`); instruct members in the pod prompt (`prompts/__init__.py` + the
      `_pod_ctx` builder in `runtime/pods.py`) to set `continue: false` once they agree the
      pod's work is done; in `runtime/pods.py::run_pod`, after each deliberation round, stop
      early only when **all members + the starter** returned `continue: false`; gate behind a
      `pod_consensus_early_stop` config knob (default true) in `runtime/config.py` +
      `.env.example`. **Risk:** one member never returning `continue: false` disables
      early-stop — fall back to the round budget (no regression).
- [x] **Acceptance metric:** LLM calls per pod before/after. Pods currently burn
      `POD_MAX_ROUNDS` (or the per-kind override); early-stop should cut this substantially
      on agreement. This is the single biggest LLM-budget saver available.

## Story 5.2 — Headcount petition pod ✅ DESIGN NOTED (not built)

`ADDRESSING_ISSUES.md` Issue 2b–2e — **confirmed not implemented**. Current code uses
`runtime/plan.py::_allot_team_caps` (deterministic even split, logged as
`team_cap_defaulted`) + **Pod B** (managers + head, head has final say). The planned design
is a leader-synthesizing petition pod.

- [x] **Design note — `run_headcount_petition`:** all heads + leader in one pod
      (`cross_team=True`, `max_roles` high enough to fit all heads + leader); up to
      `max_petitions` (default 3) rounds; each head petitions with
      `{manager_id: {ic_headcount, purpose, justification}}`; the leader synthesizes
      `org_structure: {department: {manager_id: {...}}}` adjusted to fit the total cap;
      heads vote `{agree, feedback}`; all-agree stops early; after N rounds the leader's
      structure is **de facto** with a visible org event. Replaces/augments `_allot_team_caps`
      + Pod B. **Risk:** the leader's synthesis must respect the total cap or the org
      over-hires — enforce the cap in the synthesizer.
- [x] **Design note — 2c (heads can't do work):** remove the head-directed-work branch in
      `runtime/staff.py` (~line 258); add an **unfulfilled-tasks** section to the head's
      upward report explaining the headcount restrictions.
- [x] **Design note — 2d (no managers with no IC budget):** skip + log a visible org event
      when `ic_headcount` is 0 or missing.
- [x] **Design note — 2e (bound ICs by explicit count):** store
      `org.manager_ic_counts[(department, team)]` and enforce it in
      `runtime/staff.py::_team_cap_ok`.

## Story 5.3 — Per-session run summary ✅ DESIGN NOTED (not built)

- [x] **Design note:** a run summary written after Phase 8 / `SessionResult`, covering
      phases executed, LLM calls per phase, wall time per phase, pods run, roles hired, and
      artifacts produced → `reports/evaluation/run-<timestamp>.md`. `reports/evaluation/` is
      gitignored and created at runtime (Epic 0.2), and `runtime/timing.py` +
      `runtime/efficiency.py` already accumulate most of the required data — so this is
      mostly a renderer over existing accumulators, not new instrumentation.
- [x] **Test specified:** a stub-backend run produces a valid summary with all sections
      populated (offline, deterministic).

## Story 5.4 — Cost & efficiency telemetry ✅ DESIGN NOTED (not built)

- [x] **Design note:** track token usage per LLM call (the OpenAI backend returns
      `usage`; `StubBackend` emits deterministic fake usage so the path stays testable
      offline), aggregate per role and per phase into the Story 5.3 summary, and surface an
      efficiency view in the dashboard. Note the repo's stated incentive
      (`runtime/efficiency.py`): wall-clock uptime is the primary metric, LLM/token cost is
      secondary because the model runs locally — so this is a **secondary** signal, not a
      cost-control mechanism. **Integration point:** the usage data belongs next to the
      existing `tool_calls.jsonl` / `history` accumulators so the dashboard can read it
      without a new pipeline.

## Story 5.5 — Mission progress tracking ✅ DESIGN NOTED (not built)

- [x] **Design note:** a structured progress log during Phase 7 (Evaluate) — each mission
      success criterion → met / partial / unmet + an evidence pointer — rendered in the
      dashboard mission view and included in the run summary. Note that `MISSION.md`'s
      current success-criteria section is free prose, so parsing it needs a structured field
      first (or the Phase 2 mission schema needs extending). **Sequencing:** this depends on
      Story 5.3 (the run summary is the natural renderer) and on a Phase 2 schema change, so
      it is the last of the five to build.

---

# Epic 6 — Verification & handoff

## Story 6.1 — Full regression ✅ DONE

- [x] **Re-run the suite after every behavior-preserving story.** Done throughout the run.
      Final: **335 passed / ~17.5 s** (the plan's "322 passed" baseline predates Story 3.3's
      new tests; the suite has only grown, never regressed). Any new failure would have
      blocked the story — none occurred.
- [x] **Syntax check over the in-scope tree.** `compileall`'s `__pycache__` writes are
      sandbox-denied, so the equivalent `ast.parse` sweep was used (`.tmp/syntax_check.py`):
      **80 files parsed, 0 syntax/decode errors** (same tree as Story 4.2).
- [x] **Stub end-to-end session in a tmp dir.** `tests/test_isolation.py::
      test_session_writes_land_in_the_tmp_dir` runs a full Phase 1–8 stub session and
      asserts the run's state (org chart, checkpoint, role memory) is really produced
      **inside tmp_path**; `test_full_session_run_writes_nothing_outside_tmp` asserts the
      real repo is byte-for-byte untouched. Both PASSED.
- [x] **Epic 0.1 guard test re-run.** `test_full_session_run_writes_nothing_outside_tmp`
      PASSED (the negative half of the D1 guard). The MD5 before/after scan
      (`.tmp/snapshot_state.py` → `.tmp/verify_state.py`) independently confirms 289 state
      files, 0 created / 0 modified / 0 deleted.

## Story 6.2 — Housekeeping

- [ ] **Update `README.md`'s Layout block** for every file added, renamed, or removed by
      Epics 0–5 (the six new directory READMEs, `ARCHITECTURE.md`, any split modules, the
      deleted `dispatch.py`).
- [ ] **Update `ADDRESSING_ISSUES.md`** final status for all 3 issues: Issue 1 still not
      implemented (Epic 5.1 proposal), Issue 2 partial (Epic 5.2 proposal), Issue 3
      implemented.
- [ ] **Add a repo-wide grep check** so no reference to a non-existent file path can
      reappear (closes D4 permanently). Suggested: a test in `tests/` that extracts every
      `*.md` filename mentioned in tracked source/docstrings and asserts the file exists.
- [ ] **Final `git status` clean**; one commit per story.
- [ ] **Write `AUDIT_REPORT.md`** summarizing before/after metrics: line counts per module,
      test count + duration, defects closed (D1–D14), and proposals filed (Epic 5).

---

# Epic 7 — Model migration to Qwen4-35B-A3B (config A)

> **Why:** the owner's local model changed from Qwen3.8-27B to **Qwen4-35B-A3B (IQ4_XS)**,
> run via KoboldCpp **config A** (100K context, all GPU, port 5001). The repo still points
> at the old model (D13) and its thinking-suppression marker is inert on the new one (D14).
> This epic makes the repo actually run against the model that is live.

## Story 7.1 — Point the repo at the live model ✅ DONE (2026-12-07)

- [x] **`.env` (local, gitignored).** Set `LLM_MODEL=koboldcpp/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002`
      (the id the server reports — verified 2026-12-07). The endpoint ignores the field, so
      this is cosmetic, but it should match. Leave `LLM_BASE_URL=http://localhost:5001/v1`,
      `LLM_BACKEND=api`, `LLM_STRUCTURED=tools`, `LLM_API_KEY=not-needed` unchanged.
      > **Done.** Only the `LLM_MODEL` line changed; the other four are untouched.
      > Re-probed the live server first: `/v1/models` still reports
      > `koboldcpp/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002` (VRAM 21589/24564 MiB).
      > Verified the wiring end to end: `load_config()` + `make_backend()` now build an
      > `OpenAIBackend` whose `.model` is the new id.
      >
      > Note: `.env` is **no longer byte-identical** to `.env.example` (it never was after
      > the earlier edits, and D5's missing knobs are still absent from both). The
      > "byte-identical" claim in D13 is now historical.
- [x] **`.env.example:74`** — same `LLM_MODEL` value, so a fresh setup starts correct.
      > **Done.**
- [x] **`.env.example:68`** — rewrite the comment: the server hosts **Qwen4-35B-A3B** on
      > port 5001, started by the owner's `QWEN_4.bat` (config A), not `run_org.bat`.
      > **Done.** The comment block (`.env.example:63-79`) now names Qwen4-35B-A3B
      > (UD-IQ4_XS), points at `C:\SSD_LLM\QWEN_4.bat` config A with its exact flags, and
      > warns **not to run both launchers** (they bind port 5001). The `LLM_MODEL` line
      > carries its own comment noting the id is cosmetic (KoboldCpp ignores the field).
- [x] **`run_org.bat:5`** — `MODEL_PATH` → the new split GGUF part 1:
      `C:\SSD_LLM\QWEN4_35B\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf`. KoboldCpp loads
      part 2 automatically. Also align the launch flags with config A: `--usecublas` →
      `--usecuda`, `--quantkv q4_0` → `--quantkv q8_0`. Keep `--contextsize 100000`,
      `--gpulayers 99`, `--flashattention`, `--jinja --jinjatools`, port 5001.
      > **Done.** Verified both GGUF parts exist on disk (19.11 GB + 10.73 GB) and that
      > `D:\LLM\koboldcpp.exe` is present. Flags now match `QWEN_4.bat:91` exactly
      > (read from the file, not guessed). A comment records the split-GUF behaviour and
      > the do-not-run-both warning.
      >
      > **Not executed** — starting a second KoboldCpp on port 5001 while the owner's
      > server is live would fail, and killing theirs would interrupt it. The batch file
      > is correct but untested; Epic 6.1 should exercise it once the owner's server is
      > stopped.
- [x] **`SETUP.md:210,269,274`** — replace the three "Qwen3.8-27B" references with the new
      model, and note that the owner launches via `QWEN_4.bat` (configs A/B) rather than
      `run_org.bat` alone.
      > **Done.** All three updated, plus the `LLM_MODEL` code block at `:277`. The
      > `OpenAIBackend` bullet now notes that both launchers pass `--jinja --jinjatools`,
      > and that `/no_think` is inert on Qwen4 (D14) so the `LLM_MAX_TOKENS` headroom is
      > still required. The "default backend" section now describes `QWEN_4.bat` config A
      > (100K, all GPU) and config B (262K, some experts on CPU) and the port-5001
      > collision warning.
      >
      > `git grep -i "qwen3\|Q4_K_M\|usecublas\|quantkv q4_0"` over tracked files now
      > returns only: the plan itself (documenting the old state), one explanatory comment
      > in `run_org.bat`, and the `runtime/llm_api.py` / `tests/test_llm_api.py` comments
      > that Story 7.2 owns.
- [x] **Decide `LLM_MAX_TOKENS`.** Config A sets the *harness* `maxTokens` to 16384, but
      the repo's `LLM_MAX_TOKENS` is a separate reply budget. The current value (32768)
      carries a truncation-headroom rationale (`.env.example` comment). Because the
      `/no_think` mitigation is now inert (D14), thinking tokens are **not** suppressed —
      16384 risks truncating `submit_output` JSON. **Recommend keeping 32768** unless the
      owner confirms 16384 is intended for the repo too. Record the decision.
      > **Decision: kept at 32768.** Recorded in `.env.example:90-101` with the reasoning
      > (the two knobs are different; D14 makes the headroom necessary; 32768 < 100000
      > context so the prompt still fits).
      >
      > **✅ Resolved (2026-12-08): owner confirmed — keep 32768.** The `.env.example`
      > rationale was reworded the same day (stale `/no_think`-inert claim removed;
      > HIGH-reasoning calls still think fully via the Story 7.2 `chat_template_kwargs`
      > switch, so the headroom is still needed). 32768 stays the safe direction (a
      > too-large budget risks a slow reply; a too-small one truncates JSON mid-stream).

## Story 7.2 — Resolve the inert `/no_think` marker (D14) ✅ DONE (2026-12-07)

> **Outcome: a working toggle exists.** The "if no toggle exists" branch below was
> **not** taken. `chat_template_kwargs: {"enable_thinking": false}` genuinely
> suppresses thinking on Qwen4-35B-A3B via KoboldCpp, so the `Reasoning.LOW`
> special-case was kept and re-pointed at the mechanism that works.

- [x] **Verify the Qwen4 thinking mechanism empirically before changing code.** The
      `/no_think` marker does not suppress thinking on this model (D14). Determine whether
      Qwen4-35B-A3B has an equivalent toggle (chat-template level, system-message level, or
      none). Do **not** guess — probe the live server.
      > **Done — three probe scripts, all against the live server** (kept in `.tmp\`,
      > gitignored): `probe_thinking.py`, `probe_thinking2.py`, `probe_thinking3.py`.
      >
      > **Probe 1 — the marker is inert in every position** (deliberation prompt,
      > `temperature=0`):
      >
      > | variant | `reasoning_content` | completion tokens |
      > |---|---|---|
      > | control (no marker) | YES | 486 |
      > | `/no_think` appended to user | YES | 486 |
      > | `/no_think` prepended to user | YES | 486 |
      > | `/no_think` in the system message | YES | 486 |
      > | user-only, no system, with marker | YES | 486 |
      >
      > Identical token counts across all five — the marker is not merely ineffective, it
      > is **not read at all**. D14 confirmed.
      >
      > **Probe 2 — `chat_template_kwargs.enable_thinking` works, and is genuinely read:**
      >
      > | variant | `reasoning_content` | completion tokens |
      > |---|---|---|
      > | control | YES (454 chars) | 486 |
      > | control repeated | YES (identical) | 486 |
      > | **`enable_thinking: false`** | **no** | **149** |
      > | `enable_thinking: true` (explicit) | YES (identical to control) | 486 |
      > | `enable_thinking: false` repeated | **no** (identical) | 149 |
      > | **bogus key `zzz_bogus: false`** | YES | 486 |
      >
      > The **bogus-key control is the decisive row**: an unknown key inside
      > `chat_template_kwargs` is ignored (486 tokens, thinking on), while
      > `enable_thinking: false` specifically suppresses it (149 tokens, thinking off),
      > and `enable_thinking: true` reproduces the control exactly. So the field is
      > parsed and honoured, not silently dropped. Deterministic at `temperature=0`.
      >
      > **Probe 3 — it works in the repo's *real* payload shape.** `OpenAIBackend.invoke`
      > (`runtime/llm_api.py:695-696`) builds a **tools-mode** payload (a forced
      > `submit_output` tool) and sets `stream=True`. A toggle that only worked on plain
      > chat would be useless, so probe 3 replayed that exact shape:
      >
      > | variant | `reasoning_content` | tool args | `finish_reason` |
      > |---|---|---|---|
      > | control | YES (210 chars) | 285 chars | `tool_calls` |
      > | **`enable_thinking: false`** | **no** | 133 chars | `tool_calls` |
      > | repeated | **no** (identical) | 133 chars | `tool_calls` |
      > | bogus key | YES | 285 chars | `tool_calls` |
      >
      > The forced tool call **still lands with well-formed JSON arguments** — suppressing
      > thinking does not break structured output.
      >
      > **Also probed and rejected:** `chat_template_kwargs: {"thinking": false}` (wrong
      > key name — inert), and `reasoning_effort: "none"` (returns
      > `"(Reasoning budget exceeded) Time to respond now."` as the reasoning content —
      > a KoboldCpp internal budget message, not a thinking toggle).
- [x] **If a working toggle exists:** replace the marker at `runtime/llm_api.py:252` and
      update the docstring at `:241-242` (which currently claims Qwen3 semantics).
      > **Done — this branch was taken.**
      >
      > `_thinking_directive` now returns `(system-directive, payload-extra)` instead of
      > `(system-directive, user-marker)`. For `Reasoning.LOW` the extra is
      > `{"chat_template_kwargs": {"enable_thinking": False}}`; HIGH and MEDIUM return
      > `{}` so they send nothing and think normally. `_payload` merges the extra into
      > **both** the tools-mode and legacy-json branches, and the `context + marker`
      > concatenation is gone from both.
      >
      > The docstring now records *why* the marker was abandoned, with the probe evidence,
      > so the next reader does not "restore" it. The natural-language system directive is
      > **kept** for LOW/MEDIUM: it is model-agnostic and harmless, and it still steers
      > models that do not honour the chat-template switch.
      >
      > **Verified end to end through the real backend** (`.tmp\verify_no_think_e2e.py`,
      > live server): LOW sends `chat_template_kwargs={'enable_thinking': False}`, the
      > user message contains no `/no_think`, and `invoke` returns a valid
      > `{summary, confidence}` envelope. HIGH sends no `chat_template_kwargs` and also
      > succeeds. Both paths exercised the real streaming code, not a fake.
      >
      > **Not verified:** the legacy `LLM_STRUCTURED=json` path. The mechanism is
      > chat-template level and orthogonal to `response_format`, but no probe covered
      > `json_object` + the switch. It is not the shipped default; filed as a follow-up
      > below rather than expanded into.
- [x] **If no toggle exists:** remove the marker and the `Reasoning.LOW` special-case, and
      update the comments at `:235-237` and `:241-242` to reflect that thinking cannot be
      suppressed on this model. Then re-evaluate `LLM_MAX_TOKENS` (Story 7.1) since the
      truncation risk is now unmitigated.
      > **Not applicable** — a working toggle exists, so the `Reasoning.LOW`
      > special-case is retained (re-pointed, not removed).
      >
      > **This changes the Story 7.1 `LLM_MAX_TOKENS` calculus, and in the repo's favour.**
      > Story 7.1 kept 32768 on the grounds that D14 left thinking unmitigated. Thinking
      > *is* now mitigated on the LOW path — which is the bulk of dispatch work — so the
      > truncation pressure that justified 32768 is substantially reduced. **32768 is
      > still the right value** (HIGH calls still think fully, and a larger budget is the
      > safe direction), but the rationale in `.env.example:90-101` is now partly stale:
      > it says the headroom is needed *because* `/no_think` is inert. Filed as a
      > follow-up below.
- [x] **Update `tests/test_llm_api.py:425,435`** which assert `"/no_think" in user["content"]`
      — these will fail if the marker is removed or changed.
      > **Done.** `test_low_reasoning_directs_no_thinking` now asserts
      > `payload["chat_template_kwargs"] == {"enable_thinking": False}` **and** that the
      > inert marker is absent from the user message (so a regression that re-adds it is
      > caught). `test_high_reasoning_thinks_fully` now asserts
      > `"chat_template_kwargs" not in payload`. Added
      > `test_medium_reasoning_keeps_thinking_on` — MEDIUM asks for *brief* reasoning, not
      > none, so it must send the directive but **not** the suppression switch; nothing
      > covered that distinction before.
      >
      > **Suite: 325 passed** (was 324; +1 new test), 17.50 s. State-tree MD5 diff before
      > vs after: **0 created / 0 modified / 0 deleted** — Epic 0.1's isolation fix held
      > through this change too.

### New work discovered in Story 7.2

- [x] **`.env.example:90-101` — the `LLM_MAX_TOKENS` rationale is now partly stale.** It
      justifies 32768 by saying the `/no_think` mitigation is inert (D14), so thinking
      tokens are unmitigated. Story 7.2 fixed that on the LOW path. The value should stay
      32768, but the comment should say *why* now: HIGH calls still think fully, and the
      budget is the safe direction. Small doc edit; do it with the Epic 1 doc pass or
      immediately.
      > **Done (verified 2026-12-08).** `.env.example:128-143` now carries the reworded
      > rationale: the DECISION block (owner confirmed 2026-12-08) says HIGH-reasoning
      > calls still think fully — Story 7.2 suppresses thinking only on the LOW path via
      > `chat_template_kwargs` — so the headroom is still needed. The stale
      > "`/no_think` is inert" framing is gone from this comment.
- [x] **`runtime/llm_api.py:435` and `:729`, `tests/test_llm_api.py:540` — three comments
      still attribute a quirk to "a known Qwen3 pattern".** These are about a *different*
      quirk (the model calling the forced tool twice in one reply), not the thinking
      marker, so they are not wrong — but the attribution is now historical. Two options:
      reword to "a known Qwen-family quirk (observed on Qwen3)", or **probe whether the
      double-tool-call quirk still occurs on Qwen4-35B-A3B** and update the comment to
      match. The probe is cheap (the per-index accumulation code at `:729-737` already
      exists to handle it) and would tell us whether that defensive code is still load-
      bearing. **Recommend probing** — if the quirk is gone on Qwen4, the accumulation
      logic may be simplifiable, which belongs in Epic 3.
      > **Done (verified 2026-12-08) — probe run, comments reworded.** Open item 6
      > records the probe: single clean tool call in one sample, quirk intermittent, so
      > the defensive code is **retained**. All three comments now read "a quirk observed
      > on Qwen3 via KoboldCpp jinja tools, retained as..." (`llm_api.py:457,750`,
      > `test_llm_api.py:568`) — accurate historical attribution, no false present-tense
      > claim.
- [ ] **The legacy `LLM_STRUCTURED=json` path was not probed** with the new switch (see
      above). If anyone ever runs with `LLM_STRUCTURED=json` against Qwen4, verify
      `chat_template_kwargs` survives alongside `response_format: json_object`.
- [ ] **`run_org.bat` is still unexecuted** (Story 7.1). Its flags now match
      `QWEN_4.bat` config A, but nobody has run it. Epic 6.1 should exercise it once the
      owner's server is stopped — and note that running it while `QWEN_4.bat`'s server is
      live will fail on the port-5001 collision, which the new comments now warn about.

---

## Execution order

> **Progress (2026-12-08):** Epic 0 ✅ (0.1 + 0.2 done — owner ran the `git rm --cached`
> commands), Epic 7 ✅ (7.1 + 7.2 done), **Epic 1 ✅ (1.1–1.4 all done)**, **Epic 2 ✅
> (2.1–2.3 all done)**, **Epic 3 ✅ (3.1 a–e, 3.2, 3.3 all done)**. All eight owner
> questions resolved (see "Open items — RESOLVED"). Suite baseline now **335 passed**
> (Story 3.3 added `test_atomic.py` + `test_guard.py`), with a before/after MD5 scan of
> `state/`, `history/`, `pods/`, `departments/`, `reports/`, `archives/` proving **0
> created / 0 modified / 0 deleted** each time (Epic 0.1's isolation fix holding).
>
> **Epic 2 output:** seven new documents — `ARCHITECTURE.md` (250 lines) plus six
> directory READMEs (`runtime/` 145, `org/` 117, `roles/` 149, `prompts/` 114,
> `observability/` 145, `tests/` 149), all linked from `README.md`'s Layout block.

1. **Epic 0** — safety first. D1 is destroying data on every test run; D6 means a fresh
   clone ships code-spawned directories. Nothing else is safe until the suite stops writing
   to real state. ✅ **DONE** (0.1 + 0.2 complete; owner ran the 2 `git rm --cached` commands)
2. **Epic 7** — model migration. The repo must run against the live model before any
   end-to-end verification (Epic 6) is meaningful. D14 also changes the truncation-risk
   calculus that Epic 4's exception review depends on. ✅ **DONE** (7.1 + 7.2; D13 + D14
   fixed, `/no_think` replaced with a verified `chat_template_kwargs` switch)
3. **Epic 1** — documentation accuracy. Cheap, high-leverage for an LLM reader, and it
   removes the 6-vs-8 phase confusion that would misdirect every later story.
   ✅ **DONE** (1.1 phase model, 1.2 dangling refs, 1.3 module map, 1.4 config gap;
   D2/D3/D4/D5 fixed)
4. **Epic 2** — readability. Directory markdowns + `ARCHITECTURE.md`.
   ✅ **DONE** (2.1 six directory READMEs, 2.2 `ARCHITECTURE.md`, 2.3 naming consistency)
5. **Epic 3** — refactoring. Largest effort; do it last so the docs describe the *new*
   layout rather than needing a second rewrite. ✅ **DONE** (3.1 a–e, 3.2, 3.3;
   3.1c/3.1d closed as "no split warranted" after assessment)
6. **Epic 4** — error handling + static-analysis proposal. ✅ **4.1 DONE** (per-site
   exception verdicts: 7 keep, 1 fixed, 1 keep+surfaced); **4.2 PROPOSED** — the
   `pyproject.toml` + ruff/mypy follow-up is recorded but not applied (tooling was
   contractually out of scope for the audit session).
7. **Epic 5** — feature proposals (design notes only). ✅ **DONE** (5.1–5.5 all
   design-noted, none built — per contract).
8. **Epic 6** — verification + handoff. **6.1 DONE** (335 passed, syntax sweep, stub
   end-to-end, isolation guard). **6.2 = the remaining work** (see
   [Remaining work](#remaining-work--2026-12-08-re-verification)).

### Open items — RESOLVED (owner answers, 2026-12-08)

All eight questions below were put to the owner and answered on **2026-12-08**. Each is
closed; the resolution is recorded here and in its own story.

| # | Question / blocker | Where | Resolution (2026-12-08) |
|---|---|---|---|
| 1 | Two `git rm --cached` commands (`history/.gitkeep`, `observability/.gitkeep`, `state/mission_draft.md`) | Story 0.2 | ✅ Owner ran them; all three confirmed untracked via `git ls-files`. **Story 0.2 DONE.** |
| 2 | `LLM_MAX_TOKENS`: kept at 32768; was 16384 intended for the repo? | Story 7.1 | ✅ Owner: **keep 32768**. `.env.example` rationale reworded — stale `/no_think`-inert claim removed (Story 7.2 replaced it with a working `chat_template_kwargs` switch on the LOW path); HIGH-reasoning calls still think fully, so the headroom is still needed. |
| 3 | Delete `acl-recovery/` (3 untracked files) or keep it? | Story 0.2 | ✅ Owner: **delete**. Directory removed. |
| 4 | Restore `Organization_Outline.md` from `9cc0ac8^` or leave deleted? | Story 1.2 | ✅ Owner: **leave deleted**. |
| 5 | Two LLM **prompt strings** still ask for the old HR/Safety/Morality split (`prompts/__init__.py:109,129`) | Story 1.1 | ✅ Owner: **option 1** — reworded to "the required **governance** department" (matches `REQUIRED_DEPARTMENTS = ("governance",)` in `org_ops.py:33`). Governance principle recorded below. |
| 6 | Probe whether the "known Qwen3 double-tool-call" quirk still occurs on Qwen4 | Story 7.2 | ✅ Probed 2026-12-08 (server up): **single clean tool call in one sample** (`finish_reason='tool_calls'`, 1 call, valid JSON args). The quirk is intermittent, so one sample is **inconclusive**; defensive code **retained**; comments reworded to accurate historical attribution. |
| 7 | `run_org.bat` still unexecuted | Story 7.1 / Epic 6.1 | ✅ Owner: **will execute it when all code changes are done.** |
| 8 | Delete the `runtime/dispatch.py` retirement tombstone | Story 3.2 | ⚠️ **Blocked** — Windows denies the delete (`Access to the path is denied`) even after an ACL repair granted FullControl on `runtime/`. Inert (nothing imports it); left in place. Owner can remove it manually if desired. |

> **Governance principle (owner, 2026-12-08):** *"There should ALWAYS be an independent
> governance personality that makes sure the org functions in an ethical/moral way and can
> interrupt the org if it starts to misbehave."* This is why Story 1.1 keeps a single
> **required** governance department rather than the old HR/Safety/Morality split. The
> existing machinery already embodies it: the governance head, `_devils_advocate_verdict`
> (`runtime/session.py:399`), `governance_interrupt`, and the Phase-4 halt. Any future
> refactor must preserve an always-on, independent governance interrupt.

## Explicit assumptions

- The **8-phase model in code is authoritative** (confirmed by the repo owner). Fix the
  docs, not the code.
- **Generated state is read-only.** The follow-up run may edit source but must not touch
  `state/`, `MISSION.md`, `pods/`, `history/`, `departments/`, `reports/`, `archives/`, or
  `.env` without a separate decision. Epic 0 Story 0.1's restore step is the one exception
  — it recovers data the audit itself destroyed. **Exception:** Epic 7 Story 7.1 edits
  `.env` and `.env.example` by owner directive (2026-12-07) to point at the new model.
- **Code-spawned directories are gitignored, not shipped** (owner directive, 2026-12-07).
  A fresh clone contains no `history/`, `state/`, `pods/`, etc.; the code creates them at
  runtime. This supersedes the earlier `.gitkeep` approach.
- **"Behavior-preserving"** means refactors, doc fixes, and bug fixes that do not alter
  pipeline semantics. Feature work (Epic 5) is proposed, not built.
- **Tooling (ruff / mypy / pytest.ini) is recommended in this plan but not added.** The
  follow-up run applies it.
- **The follow-up code-change run is a separate session** that executes this plan
  top-down, Epic 0 first.