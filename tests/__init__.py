"""tests — unit tests for the Organization codebase.

These are authored to run offline (deterministic `StubBackend`, temp
directories) and require only `pytest`. See `SETUP.md` → "Step 4 — Run the test
suite" for how to run them.

(Historically each test targeted a Definition of Done in
`EXECUTION_CHECKLIST.md`; that file was removed in commit 9cc0ac8. The
invariants it listed are now encoded in `org/tiers.py` and enforced by
`tests/test_tiers.py`.)
"""
