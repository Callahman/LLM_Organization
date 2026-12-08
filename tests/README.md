# `tests/` — the test suite

35 test files, **335 tests**, ~17 s. Offline and deterministic: a
`StubBackend`, temp directories, no network, no live model.

```
python -m pytest tests/ -q
```

`pytest` is the only dependency needed to run them (`requirements.txt`). The
suite is the repo's regression gate — if a change breaks a test here, the change
changed behavior.

---

## How to run it

From the repo root. `conftest.py` auto-loads (pytest loads the rootdir
`conftest.py` for every run), so there is nothing to configure. Two things it
does that matter: it **points `--basetemp` at a fresh directory inside the
session workspace** when none was given (`pytest_configure`, `:169-181`) — the
system temp dir is a fixed location that gets tainted and stays tainted — and it
**redirects every repo-relative write into the test's own tmp dir** via the
autouse `isolate_filesystem` fixture (`:43-73`), the fix for defect D1.

---

## The `conftest.py` DSH-sandbox workarounds

The DSH file sandbox has two quirks that break pytest out of the box (documented
in the `conftest.py` docstring, `:1-34`).

### Quirk 1 — tainted basetemp

A directory created with an **explicit mode** (`mkdir(mode=0o700)`) or on which
`Path.resolve()` was called becomes inaccessible: the sandbox denies file writes,
directory scans, and subdirectory creation inside it — and **the denial persists
across processes**. pytest's `TempPathFactory.getbasetemp()` does
`basetemp.mkdir(mode=0o700)` then `basetemp.resolve()`, and `make_numbered_dir`
does `new_path.mkdir(mode=0o700)` — so `tmp_path` fails with `PermissionError`
once the basetemp is tainted.

Four patches in `pytest_configure` (`:169-181`):

| Patch | What it changes |
|---|---|
| `_fresh_basetemp` (`:113`) | A fresh, never-reused basetemp in the cwd — a used subdirectory may itself be tainted, and creating children inside a tainted directory is denied |
| `_safe_getbasetemp` (`:121`) | Default-mode mkdir, **no `Path.resolve()`** (the path is already absolute) |
| `_safe_make_numbered_dir` (`:139`) | Default-mode mkdir (an explicit mode taints the directory) |
| `_safe_cleanup` (`:162`) | Session-finish dead-symlink cleanup becomes best-effort |

`make_numbered_dir` is patched in **two** namespaces (`tmpdir_mod` and `pmod`)
because `tmpdir.py` does `from .pathlib import make_numbered_dir` — patching only
one leaves the other binding the original (`:177-180`).

**The logic is harmless in a non-sandboxed environment**, so this is not a
sandbox-only hack; it is simply safer everywhere.

### Quirk 2 — denied atomic renames

`os.replace` (the write-tmp-then-swap rename) is intermittently denied. The
**code** handles this in `runtime/atomic.py` (falling back to a direct write /
copy+remove). `conftest.py` does not patch this — it is a production concern.

---

## Defect D1 — the isolation fixture

`isolate_filesystem` (`conftest.py:43-73`) is **autouse**, so it applies to every
test. It exists because the suite used to rewrite the repository's real generated
state (`state/`, `MISSION.md`, `pods/transcripts/`, `departments/`, `reports/`,
`history/`) on every run, destroying user data. Two mechanisms made that
possible: `runtime.session` resolved its default paths against the process **cwd**
(and several tests built a `Session` without overriding them), and the phase
modules carry relative defaults such as `transcripts_dir="pods/transcripts"`.

The fixture closes both at once:

```python
monkeypatch.chdir(tmp_path)                                      # cwd-relative
monkeypatch.setattr(session_mod, "PROJECT_ROOT", str(tmp_path))  # repo-anchored
```

**Absolute paths are untouched**, so tests that read real repo files (for example
`tests/test_dashboard.py`) keep working. `tests/test_isolation.py` (2 tests) are
the **guards** — they assert the fixture holds, so a future test cannot
reintroduce D1 by forgetting an override. The companion
`isolated_session_config` fixture (`:76-110`) builds a `Session` config in which
**every** writable path is rooted in the test's tmp dir.

> **Note for anyone extending the suite:** anchoring to `PROJECT_ROOT` does *not*
> by itself stop tests writing to the repo — it makes writes *deterministic*.
> Isolation comes from the fixture plus the per-test overrides.

---

## Test map

| File | Lines | Tests | Covers |
|---|---|---|---|
| `test_atomic.py` | 73 | 5 | `runtime/atomic.py` — atomic write/rename + the sandbox-denied fallback |
| `test_checkpoint.py` | 176 | 11 | `runtime/checkpoint.py` — work-item checkpointing + crash recovery |
| `test_clarification_pods.py` | 275 | 17 | Pod types, capped iterations, the reporting / clarification pods |
| `test_coerce.py` | 51 | 3 | `runtime/coerce.py` — tolerant coercion of LLM structured output |
| `test_complexity.py` | 173 | 15 | `runtime/complexity.py` — the "thinking" routing |
| `test_config.py` | 69 | 2 | Every `.env` knob is consumed (or warns) |
| `test_context.py` | 81 | 5 | `runtime/context.py` — memory + bounded prompt construction |
| `test_dashboard.py` | 337 | 16 | `observability/dashboard.py` |
| `test_department_caps.py` | 146 | 4 | Department caps in the Mission phase (Phase 2) |
| `test_department_policy.py` | 183 | 6 | The department policy is authored by the department head |
| `test_devils_advocate.py` | 318 | 12 | The "devil's advocate" role — a leader's direct report |
| `test_dispatch.py` | 537 | 15 | `runtime/dispatch_common.py` — the Phase 4-6 dispatch sequence (D9) |
| `test_doc_references.py` | 120 | 1 | Every `*.md` path referenced in tracked source/docs exists (closes D4) |
| `test_efficiency_s22.py` | 271 | 16 | The efficiency trade-off in the Phase 3–6 loop |
| `test_envelope.py` | 113 | 8 | Live-path envelope validation + tool_call quarantine |
| `test_execution_pods.py` | 271 | 7 | The execution pods (A/B/C) + the collaboration pod |
| `test_guard.py` | 60 | 5 | `runtime/guard.py` — bounded-retry guard for user-approval callbacks |
| `test_hardening.py` | 93 | 4 | Hardening — timeouts + log rotation |
| `test_headcount.py` | 138 | 6 | The headcount cap chain (top to bottom) |
| `test_history.py` | 141 | 6 | `runtime/history.py` — audit trail + archives |
| `test_intake.py` | 186 | 5 | `runtime/intake.py` — the Phase 1 clarifying Q&A loop |
| `test_intake_mission_unchanged.py` | 169 | 6 | Intake (Phase 1) + Mission (Phase 2) largely unchanged |
| `test_isolation.py` | 141 | 2 | **Test-isolation guards — defect D1** |
| `test_llm_api.py` | 702 | 32 | The real backend (`runtime/llm_api.py`), offline |
| `test_memory.py` | 188 | 9 | `MemoryBackend` — per-role isolated memory |
| `test_mission.py` | 153 | 5 | `runtime/mission.py` — codification + permission flow |
| `test_observability_hooks.py` | 250 | 11 | The observability data hooks the dashboard reads |
| `test_org.py` | 509 | 17 | `runtime/org.py` — org bootstrap + resourcing |
| `test_permissions.py` | 253 | 20 | The permission layer (`runtime/permissions.py`) |
| `test_phases.py` | 195 | 4 | The **8-phase structure** + the bounded self-improving loop |
| `test_pod_triggers.py` | 285 | 6 | The pods A/B/C multi-trigger |
| `test_pods.py` | 286 | 11 | `runtime/pods.py` — the §2.8 worked example end-to-end |
| `test_prompts.py` | 210 | 7 | Prompts live in `prompts/` with usage comments |
| `test_session.py` | 297 | 8 | `runtime/session.py` — the full Phase 1–8 pipeline |
| `test_tiers.py` | 188 | 15 | `org/tiers.py` — the visibility/communication/pod invariants |
| `test_timing.py` | 304 | 14 | Invoke timing + the efficiency panel |

---

## Conventions

- **Offline only.** No test may reach the network. `httpx` is imported lazily by
  `OpenAIBackend`, and `tests/test_llm_api.py` fakes it.
- **Deterministic.** The `StubBackend` scripts per role; no randomness, no
  clock-dependent assertions.
- **No test writes to the repo.** The autouse fixture guarantees it;
  `test_isolation.py` proves it.
- **A prompt change is a behavior change** — see
  [`../prompts/README.md`](../prompts/README.md).

**See also:** [`../runtime/README.md`](../runtime/README.md) (module map + state-file
ownership) · [`../org/README.md`](../org/README.md) (invariants) · [`../roles/README.md`](../roles/README.md) (role contract) · [`../ARCHITECTURE.md`](../ARCHITECTURE.md) (phase→module→state).