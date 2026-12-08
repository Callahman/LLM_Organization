"""Unit tests for `runtime/atomic.py` — the sandbox-resilient write/rename
helpers (Story 3.3 coverage rebalance).

`atomic_write_json` and `safe_rename` fall back to a direct write / copy+remove
when the DSH sandbox denies the atomic `os.replace`. The fallback is the whole
point of the module — a denied rename must still persist/move the content and
never crash the run — so these tests cover the happy path AND the fallback
(`os.replace` monkeypatched to raise). Both paths are exercised because the
helpers are "visible, never silent": the content lands either way.
"""

import json
import os

from runtime import atomic


def test_atomic_write_json_writes_valid_json(tmp_path):
    path = str(tmp_path / "out.json")
    returned = atomic.atomic_write_json(path, {"a": 1, "b": [2, 3]})
    assert returned == path
    with open(path, encoding="utf-8") as f:
        assert json.load(f) == {"a": 1, "b": [2, 3]}
    # the tmp file is consumed (renamed, or cleaned up on the fallback path)
    assert not os.path.exists(path + ".tmp")


def test_atomic_write_json_creates_missing_parent_dirs(tmp_path):
    path = str(tmp_path / "nested" / "dir" / "out.json")
    atomic.atomic_write_json(path, {"x": True})
    assert os.path.exists(path)


def test_atomic_write_json_falls_back_when_rename_denied(tmp_path, monkeypatch):
    path = str(tmp_path / "out.json")

    def deny_replace(src, dst):
        raise PermissionError("sandbox denied the atomic rename")

    monkeypatch.setattr(atomic.os, "replace", deny_replace)
    returned = atomic.atomic_write_json(path, {"persisted": True})
    # the content is still persisted via the direct-write fallback ...
    assert returned == path
    with open(path, encoding="utf-8") as f:
        assert json.load(f) == {"persisted": True}
    # ... and the tmp file is cleaned up even on the fallback path
    assert not os.path.exists(path + ".tmp")


def test_safe_rename_moves_file(tmp_path):
    src = tmp_path / "a.txt"
    dst = tmp_path / "b.txt"
    src.write_text("hello", encoding="utf-8")
    returned = atomic.safe_rename(str(src), str(dst))
    assert returned == str(dst)
    assert dst.read_text(encoding="utf-8") == "hello"
    assert not src.exists()


def test_safe_rename_falls_back_when_rename_denied(tmp_path, monkeypatch):
    src = tmp_path / "a.txt"
    dst = tmp_path / "b.txt"
    src.write_text("moved", encoding="utf-8")

    def deny_replace(s, d):
        raise PermissionError("sandbox denied the rename")

    monkeypatch.setattr(atomic.os, "replace", deny_replace)
    returned = atomic.safe_rename(str(src), str(dst))
    # the file is still moved via the copy + remove fallback
    assert returned == str(dst)
    assert dst.read_text(encoding="utf-8") == "moved"
    assert not src.exists()