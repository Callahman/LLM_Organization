"""Repo-root path anchoring — the single source of truth for PROJECT_ROOT.

``PROJECT_ROOT`` is the repo root (the parent of ``runtime/``). ``anchored()``
resolves a possibly-relative path against it, so a caller that forgets to pass
an absolute path still writes into the repo — never into whatever cwd the
process happens to be in (the defect-D1 class of bug, at the phase-module
level: audit Story 0.1 follow-up).

Who uses it:

- ``runtime.session`` anchors every default filesystem path through it
  (its former private ``_anchored`` helper moved here);
- the phase modules (``pods``, ``plan``, ``staff``, ``execute``, the
  ``dispatch_*`` siblings, ``org_ops``, ``org_model``, ``history``, ``timing``,
  ``intake``, ``mission``, ``efficiency``, ``llm``) resolve their relative
  directory defaults through it at **call time**.

Call-time matters: the test fixture (``conftest.py::isolate_filesystem``)
repoints ``PROJECT_ROOT`` at each test's tmp dir, so every resolution must read
the module global dynamically (``paths.anchored(...)`` inside the function
body) rather than snapshot it at import time (``from runtime.paths import
PROJECT_ROOT``) or a precomputed default (``dir=anchored("pods/transcripts")``
in a signature). Absolute paths pass through unchanged, so a caller that
already anchored (``Session``) is unaffected.

Note: ``runtime/permissions.py:ROOT`` and the ``.env`` lookup in
``runtime/config.py`` compute the same root inline; they predate this module
and are left as-is (identical computation, no behavior change).
"""

import os

# The repo root, computed from this file's location
# (runtime/paths.py -> parent = LLM_Organization).
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def anchored(path: str) -> str:
    """Return *path* as absolute, resolved against ``PROJECT_ROOT``.

    Absolute paths pass through unchanged; relative paths are joined onto
    ``PROJECT_ROOT`` (read at call time so the test fixture can repoint it).
    """
    if os.path.isabs(path):
        return path
    return os.path.join(PROJECT_ROOT, path)