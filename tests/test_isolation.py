"""Test-isolation guards — defect **D1**.

D1 was a live data-loss defect: running the suite rewrote the repository's
real generated state (``state/``, ``MISSION.md``, ``pods/transcripts/``,
``departments/``, ``reports/``, ``history/``), destroying user run data. The
tracked casualty (``state/mission_draft.md``) was recovered from git; the
gitignored files had no history and are **unknown and unrecoverable**.

These tests are the regression guard. They assert that a full pipeline run
touches nothing outside the test's own tmp dir. If the isolation fixture in
``conftest.py`` is ever removed or weakened, or a new code path starts writing
to a cwd-relative default, these fail.

The repo root is computed from this file's location, **not** from
``runtime.paths.PROJECT_ROOT`` — the fixture repoints that at the tmp dir,
and the whole point is to check the *real* repository.
"""

import hashlib
import os

from roles.leader import make_leader
from runtime.llm import StubBackend
from runtime.session import Session

# The real repository root (tests/test_isolation.py -> parent -> parent).
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Directories that legitimately change during a test run and are not run
# state: version control, the virtualenv, bytecode caches, pytest's own
# caches, and the per-run basetemp the root conftest creates in the cwd.
_EXCLUDED_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache"}


def _snapshot(root):
    """Map every file under *root* to ``(size, content-hash)``, skipping the
    excluded directories. Returns a dict keyed by absolute path."""
    result = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _EXCLUDED_DIRS
                       and not d.startswith("pytest_basetemp_")]
        for name in filenames:
            path = os.path.join(dirpath, name)
            try:
                with open(path, "rb") as f:
                    digest = hashlib.md5(f.read()).hexdigest()
                result[path] = (os.path.getsize(path), digest)
            except OSError:
                # A file that cannot be read (locked, vanished mid-scan) is
                # not run state; ignore it rather than fail the guard.
                continue
    return result


def _leader_script_full():
    """The Leader is invoked in Phases 1, 2, 3, 4, 7, 8 (the work phases 5-6
    do not invoke the leader), in order."""
    return [
        {"confidence": 0.9, "questions": []},          # Phase 1: converge
        {"mission_draft": {"purpose": "a data pipeline",
                           "success_criteria": ["works"]}},  # Phase 2
        {"org_recommendation": {"department_heads": [
            {"id": "head_analytics", "department": "analytics"}]}},  # Phase 3
        {"decomposition": {"department_objectives": [
            {"head_id": "head_analytics",
             "objective": "build the pipeline"}]}},   # Phase 4: plan
        {"verdict": "complete"},                       # Phase 7: evaluate
        {"verdict": "complete"},                       # Phase 8: decide
    ]


def test_full_session_run_writes_nothing_outside_tmp(
        tmp_path, isolated_session_config):
    """A complete Phase 1-8 run with the stub backend must not create or
    modify a single file in the real repository."""
    before = _snapshot(REPO_ROOT)

    backend = StubBackend()
    backend.set_script("leader", _leader_script_full())
    backend.set_script("head_analytics", [
        {"decomposition": {"team_objectives": []}},
    ])
    user_answer_fn = lambda qs: "a weekly report"
    user_permission_fn = lambda draft: {"decision": "approve", "feedback": ""}
    approver_fn = lambda approver, action, role: {"decision": "approve",
                                                  "rationale": "ok"}
    session = Session(backend, make_leader(),
                      config=isolated_session_config(),
                      history_dir=str(tmp_path / "history"))
    result = session.run(
        "build a data pipeline",
        user_answer_fn, user_permission_fn, approver_fn,
        max_iterations=3,
    )
    assert result.status == "complete", "the guard run must actually complete"

    after = _snapshot(REPO_ROOT)

    created = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    modified = sorted(p for p in set(before) & set(after)
                      if before[p] != after[p])

    assert not created, f"the run created files in the repo: {created}"
    assert not removed, f"the run deleted files from the repo: {removed}"
    assert not modified, f"the run modified files in the repo: {modified}"


def test_session_writes_land_in_the_tmp_dir(tmp_path, isolated_session_config):
    """The positive half of the guard: the run's state really is produced —
    inside ``tmp_path``, not the repo. (A guard that only checked for absence
    would also pass if the run silently wrote nothing at all.)"""
    backend = StubBackend()
    backend.set_script("leader", _leader_script_full())
    backend.set_script("head_analytics", [
        {"decomposition": {"team_objectives": []}},
    ])
    user_answer_fn = lambda qs: "a weekly report"
    user_permission_fn = lambda draft: {"decision": "approve", "feedback": ""}
    approver_fn = lambda approver, action, role: {"decision": "approve",
                                                  "rationale": "ok"}
    config = isolated_session_config()
    session = Session(backend, make_leader(), config=config,
                      history_dir=str(tmp_path / "history"))
    session.run(
        "build a data pipeline",
        user_answer_fn, user_permission_fn, approver_fn,
        max_iterations=3,
    )

    # Every configured write path is inside tmp_path...
    for key in ("mission_path", "state_dir", "org_chart_path", "memory_dir",
                "checkpoint_path", "pod_transcripts_dir", "pod_artifacts_dir"):
        assert os.path.commonpath([str(tmp_path), os.path.abspath(config[key])
                                   ]) == str(tmp_path), \
            f"config[{key!r}] escapes tmp_path: {config[key]}"

    # ...and the run actually produced state there.
    assert os.path.exists(config["org_chart_path"])
    assert os.path.exists(config["checkpoint_path"])
    assert os.listdir(config["memory_dir"])