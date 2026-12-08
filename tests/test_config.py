""" (Config consumption) — every .env knob is consumed (or warns).

(a) A plumb-ed knob (POD_MAX_ROUNDS) actually reaches its consumer (run_pod).
(b) An unknown/typo'd knob (not in ENV_TO_CONFIG / LLM_BACKEND_KEYS) triggers
    the "unused .env key" warning (visible, not silently ignored).
"""

from __future__ import annotations

from roles.base import Role
from runtime.org import OrgState
from runtime.llm import StubBackend


def _role(rid, architype, department="", team="", reports_to=None):
    return Role(id=rid, architype=architype, department=department,
                team=team, reports_to=reports_to)


def _roles():
    head = _role("head", "department_head", "analytics")
    mgr = _role("mgr", "manager", "analytics", "pipelines", "head")
    ic = _role("ic", "ic", "analytics", "pipelines", "mgr")
    return head, mgr, ic


def test_pod_max_rounds_plumbed(monkeypatch, tmp_path):
    """Set POD_MAX_ROUNDS=5 in the env; assert the config dict has
    pod_max_rounds == 5 AND a run_pod call uses it (via a stub that records
    max_rounds)."""
    monkeypatch.setenv("POD_MAX_ROUNDS", "5")
    from runtime.config import load_config
    config = load_config()
    assert config["pod_max_rounds"] == 5
    # A run_pod call uses it (via a stub that records max_rounds). _check_pod_triggers
    # (and its run_pod lookup) live in runtime.dispatch_pods after the Epic 3.1b
    # split (runtime.dispatch_common is now a re-export facade).
    import runtime.dispatch_pods as d
    head, mgr, ic = _roles()
    org = OrgState(history_dir=str(tmp_path))
    for r in (head, mgr, ic):
        org.add_role(r)
    backend = StubBackend()
    recorded = []
    def fake_run_pod(backend, pod, max_rounds=3, transcripts_dir=None, **kw):
        recorded.append(max_rounds)
        pod.decision = "ok"
        return pod
    monkeypatch.setattr(d, "run_pod", fake_run_pod)
    d._check_pod_triggers(
        backend, org, mgr, ["ic"],
        {"cross_team": True, "objective": "test"},
        [], [], [], [], None, str(tmp_path), str(tmp_path),
        config=config,
    )
    # The run_pod call uses max_rounds=5 (the config value, not the default 3).
    assert 5 in recorded


def test_unknown_knob_warns(monkeypatch, capsys):
    """Set an unknown/typo'd knob in the .env file; assert the "unused .env key"
    warning is printed (capture stderr)."""
    import runtime.config as c
    # Mock _read_env_file_keys to return a key that is NOT in ENV_TO_CONFIG /
    # LLM_BACKEND_KEYS (a typo'd knob — POD_MIN_ROLE is missing the trailing S),
    # so the "unused .env key" warning fires.
    monkeypatch.setattr(c, "_read_env_file_keys", lambda: {"POD_MIN_ROLE"})
    c.load_config()
    captured = capsys.readouterr()
    assert "unused .env key: POD_MIN_ROLE" in captured.err


def _env_file_keys(path):
    """The KEY names set in a .env-style file (comments and blanks ignored)."""
    keys = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            keys.add(line.split("=", 1)[0].strip())
    return keys


def test_env_keys_are_documented_knobs():
    """Every key in the live `.env` is a documented knob in `.env.example`
    (audit Story 1.4 follow-up — converts the header's documentation claim
    into an enforced invariant).

    Direction matters: `.env` may legitimately LAG `.env.example` (a knob
    documented later falls back to its code default until set — the shipped
    `.env` carries 29 of the 32 documented keys as of 2026-12-08), but it may
    never carry a key the documentation does not know: that is either a typo
    or a knob removed from `.env.example`, and both are visible bugs (the
    loader would warn "unused .env key"). Skipped when `.env` is absent (a
    fresh clone has none)."""
    import os

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    example = os.path.join(root, ".env.example")
    env = os.path.join(root, ".env")
    if not os.path.exists(env):
        import pytest

        pytest.skip(".env not present (fresh clone) — nothing to compare")
    documented = _env_file_keys(example)
    live = _env_file_keys(env)
    undocumented = live - documented
    assert not undocumented, (
        f".env carries keys not documented in .env.example: {sorted(undocumented)}"
        " — either a typo, or .env.example is missing a knob"
    )
