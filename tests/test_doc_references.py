"""Guard against dangling ``*.md`` references (defect D4, permanently closed).

D4 was three docstrings pointing at files that do not exist
(``Organization_Outline.md``, ``EXECUTION_CHECKLIST.md``,
``OBSERVABILITY_CHECKLIST.md`` — deliberately removed in commit 9cc0ac8). An
LLM agent following those pointers hunts for files that are not there.

This test extracts every ``*.md`` filename token from the tracked source and
docs and asserts each one resolves to a real file somewhere in the repo, with
three documented exemptions:

1. **Historical references** — the three removed files are still *named* (as
   history) in reworded docstrings; they are allowlisted with the reason.
2. **Runtime-generated paths** — ``MISSION.md``, ``state/mission_draft.md``
   and ``*_POLICY.md`` are created by the pipeline at runtime (Epic 0.2: a
   fresh clone does not ship them), so they are not expected in the repo.
3. **Template fragments** — tokens containing ``{``/``}``/``<``/``>`` are
   f-string / placeholder fragments (``f"{dept.upper()}_POLICY.md"``), not
   references. The ``\\b`` boundary in the token regex also keeps
   ``hashlib.md5(...)`` from matching as ``hashlib.md``.

Scope: ``.py`` and ``.md`` files. ``AUDIT_PLAN.md`` and ``audit-archive/``
are excluded — they are the audit's own historical record and quote old
filenames by design. ``tests/`` is excluded because its ``.md`` mentions are
fixture data (e.g. ``departments/analytics/pipelines/extractor.md``), not
documentation pointers. Generated-state directories (``state/``, ``history/``,
``departments/``, ...) are excluded — they are runtime output, not source.
"""

from __future__ import annotations

import os
import re

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Never scanned: not source, or the audit's own historical record.
SKIP_DIRS = {
    ".git", ".venv", "__pycache__", ".pytest_cache", ".tmp",
    "audit-archive", "tests",
    # generated runtime state (Epic 0.2: created at runtime, not shipped)
    "state", "history", "pods", "departments", "reports", "archives",
    "automations",
}
SKIP_FILES = {"AUDIT_PLAN.md"}

# A filename token ending in ".md" at a word boundary (so "hashlib.md5" does
# not match as "hashlib.md").
MD_TOKEN = re.compile(r"[A-Za-z0-9_./\\-]+\.md\b")

# Deliberately removed in commit 9cc0ac8 ("Test fix and remove old markdowns");
# the remaining references are historical notes naming the file and the commit
# that removed it (audit Story 1.2). Allowlisted, not dangling.
HISTORICAL_REMOVED = {
    "Organization_Outline.md",
    "EXECUTION_CHECKLIST.md",
    "OBSERVABILITY_CHECKLIST.md",
}

# Created by the pipeline at runtime; a fresh clone does not ship them
# (Epic 0.2). Not expected to exist in the repo. "POLICY.md" is the bare
# conceptual name for the runtime-generated `<DEPT>_POLICY.md` files
# (e.g. "the head's POLICY.md" in roles/worker.py).
RUNTIME_GENERATED = {
    "MISSION.md",
    "mission_draft.md",
    "POLICY.md",
}


def _scanned_files():
    """Every .py/.md file outside the skip lists."""
    out = []
    for dirpath, dirnames, filenames in os.walk(REPO_ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            if not fn.endswith((".py", ".md")) or fn in SKIP_FILES:
                continue
            out.append(os.path.join(dirpath, fn))
    return out


def _all_basenames():
    """Every file basename in the repo (for resolution), excluding VCS/venv
    noise. Generated-state dirs ARE included here: a reference to a
    runtime-generated file that happens to exist on this machine still
    resolves — the exemption lists above are what keep the test clone-safe."""
    names = set()
    for dirpath, dirnames, filenames in os.walk(REPO_ROOT):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in {".git", ".venv", "__pycache__", ".pytest_cache"}
            and not d.startswith("pytest_basetemp_")
        )
        names.update(filenames)
    return names


def test_no_dangling_md_references():
    known = _all_basenames()
    dangling = []
    for path in _scanned_files():
        rel = os.path.relpath(path, REPO_ROOT)
        with open(path, encoding="utf-8", errors="replace") as f:
            for lineno, line in enumerate(f, 1):
                for m in MD_TOKEN.finditer(line):
                    token = m.group(0)
                    if any(c in token for c in "{}<>"):
                        continue  # template fragment, not a reference
                    base = os.path.basename(token.replace("\\", "/"))
                    if base in HISTORICAL_REMOVED:
                        continue
                    if base in RUNTIME_GENERATED or base.endswith("_POLICY.md"):
                        continue
                    if base not in known:
                        dangling.append(f"{rel}:{lineno}: {token}")
    assert not dangling, (
        "dangling .md reference(s) — the file does not exist anywhere in the "
        "repo (defect D4 class):\n  " + "\n  ".join(dangling)
    )