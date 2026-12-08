# AUDIT_BASELINE — LLM Organization repo

Metrics captured at the start of the audit (2026-12-04, America/New_York) so
every later story can be measured against a fixed reference point.

## Environment

| Item | Value |
|---|---|
| OS | Windows (NTFS), PowerShell 7 |
| Python | 3.11.13 (venv `.venv\Scripts\python.exe`) |
| pytest | 9.1.1 (pluggy 1.6.0, anyio 4.15.1) |
| Time zone | America/New_York |

## Code size (79 in-scope files)

| Measure | Lines |
|---|---|
| **Grand total (all listed files)** | **19,281** |
| In-scope total (excludes `pytest_out.txt`, `MISSION.md` state file) | 19,260 |
| `runtime/` (25 modules) | 8,302 |
| `tests/` (34 files) | 6,367 |
| `observability/` (dashboard + web UI) | 2,215 |

By language: Python 16,969 · Markdown 722 · JavaScript 935 · CSS 493 ·
HTML 109 · BAT 36.

### Largest files (refactor targets — Epic 4)

| Lines | File |
|---|---|
| 1,196 | `runtime\dispatch_common.py` |
| 1,055 | `runtime\session.py` |
| 935 | `observability\web\app.js` |
| 898 | `runtime\llm_api.py` |
| 842 | `runtime\org.py` |
| 678 | `observability\dashboard.py` |
| 643 | `runtime\pods.py` |
| 569 | `tests\test_llm_api.py` |
| 493 | `observability\web\style.css` |
| 480 | `tests\test_dispatch.py` |
| 452 | `tests\test_org.py` |
| 397 | `runtime\plan.py` |
| 394 | `prompts\__init__.py` |
| 351 | `SETUP.md` |
| 321 | `runtime\execute.py` |

## Test suite baseline

Command: `python -m pytest tests/ -v --durations=20`

| Measure | Value |
|---|---|
| **Result** | **322 passed, 0 failed, 0 skipped, 0 xfail** |
| Warnings | 1 (environmental — see below) |
| Wall time | 15.48 s |

### Top durations

| s | Test |
|---|---|
| 4.19 | `tests\test_history.py::test_coordinated_timeout_caps_httpx_read` (intentional timeout test) |
| 1.29 | `tests\test_pod_triggers.py::test_pod_carry_over_three_ways` |
| 0.91 | `tests\test_phases.py::test_cycle_bounded_by_max_iterations` |
| 0.80 | `tests\test_session.py::test_full_chain_hires_managers_and_ics` |
| 0.71 | `tests\test_phases.py::test_cycle_repeats_on_continue` |
| 0.64 | `tests\test_phases.py::test_cycle_bounded_by_smaller_cap` |
| 0.54 | `tests\test_session.py::test_scoped_bau_halt_during_phase4_continues` |
| 0.53 | `tests\test_dashboard.py::test_http_state_and_index` |
| 0.52 | `tests\test_dashboard.py::test_http_stream_sends_sse` |
| 0.48 | `tests\test_session.py::test_full_pipeline_completes` |

All remaining tests run in 0.08–0.37 s.

### Environmental warning (NOT a code defect)

```
PytestCacheWarning: could not create cache path
D:\LLM\LLM_Organization\.pytest_cache\v\cache\nodeids: [WinError 5] Access is denied
```

The `.pytest_cache/` directory is locked under the sandbox; the warning is a
byproduct of the environment, not of the code. Do not "fix" code for it.

## Runtime artifacts (on disk, gitignored)

| Artifact | Count / size |
|---|---|
| `pods/transcripts/pod-*.md` | 186 files |
| `state/role_memory/*.json` | 8 files (devils_advocate 1.3 KB, head_analytics 4.2 KB, head_governance 2.0 KB, ic1 2.0 KB, ic2 2.7 KB, leader 5.9 KB, mgr1 4.3 KB) |
| `state/org_chart.json` | 5,912 B |
| `state/checkpoint.json` | 147 B |
| `state/mission_draft.md` | 206 B (TRACKED — the only tracked state file) |
| `departments/*_POLICY.md` | 3 files (analytics 21 B stub, governance 72 B stub, devils_advocate 1.0 KB) |
| `reports/offloading/` | 2 files (auto-send-daily-report.md 109 B, mgr1.md 86 B) |
| `history/last_tool_call.json` | 4,739 B |
| `archives/` | 0 items (no `.gitkeep` despite the gitignore pattern) |

## Git state at audit start

10 modified files (uncommitted work), 339 insertions / 94 deletions:

| File | Role of the pending change |
|---|---|
| `runtime/pods.py` | "Fix 2" — pod invoke-failure containment (`had_failure` / `failure_reason` flags) |
| `runtime/dispatch_common.py` | "Fix 2" — `pod_failed` org event on contained pod failure |
| `runtime/plan.py` | "Fix 2" — `headcount_pod_failed` org event |
| `tests/test_dispatch.py` | "Fix 1" — prose-recovery outcome test (`prose_recovered`) |
| `tests/test_observability_hooks.py` | Dashboard headcount/SSE hooks |
| `observability/dashboard.py` | Dashboard headcount rendering / SSE stream |
| `observability/web/app.js` | Frontend headcount rendering |
| `observability/web/index.html` | Frontend layout for headcount views |
| `observability/web/style.css` | Styling for new views |
| `state/mission_draft.md` | **Test-run contamination** (reverted to HEAD — see findings) |

Untracked: `AUDIT_PLAN.md`, `AUDIT_FINDINGS.md`, `AUDIT_BASELINE.md`,
`audit_baseline_lines.txt`, `audit_baseline_tests.txt`,
`pytest_basetemp_1796418989018_508/` (deleted during Story 0.3),
`pytest_out.txt` (deleted during Story 0.3).

## Scope exclusions

`.venv\`, `__pycache__/`, `.pytest_cache/`, `pytest_basetemp_*/` are excluded
from the audit (environment, not code).
