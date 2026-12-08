# `prompts/` — the pipeline's prompt constants

One file: `__init__.py` (423 lines, 61 top-level constants).

Every string the pipeline sends to the model lives here. **Prompt text is a pure
move** — it is never edited inline in a phase module. When a prompt changes, it
changes here, and the change is visible in one diff instead of scattered across
six runtime modules.

Six runtime modules import from here: `dispatch_common.py`, `intake.py`,
`mission.py`, `org.py`, `pods.py`, `session.py`.

---

## Naming convention

Constants are grouped by **what they are**, not by which phase uses them. The
suffix tells you how the constant is consumed:

| Pattern | Meaning | Example |
|---|---|---|
| `<ROLE>_CTX_*` | A **part** the role's context builder composes | `IC_CTX_PREFIX`, `HEAD_CTX_DIGEST`, `MANAGER_CTX_POLICY` |
| `*_CTX_INSTRUCTION` | The instruction block for a role's context | `LEADER_CTX_INSTRUCTION`, `POLICY_CTX_INSTRUCTION` |
| `*_INSTRUCTION` | A whole-phase instruction | `MISSION_INSTRUCTION`, `DECIDE_INSTRUCTION`, `EVALUATE_INSTRUCTION` |
| `*_RETRY` / `*_RETRY_NUDGE` | The corrective nudge appended on a failed invoke | `IC_RETRY_NUDGE`, `DECOMPOSITION_RETRY_NUDGE`, `BOOTSTRAP_RETRY` |
| `*_CORRECTION_*` | The self-edit correction flow | `SELF_EDIT_CORRECTION_PREFIX` / `_MID` / `_SUFFIX` |
| `POD_CTX_*` | Pod conversation scaffolding | `POD_CTX_HEADER_PREFIX`, `POD_CTX_AGENDA_LABEL` |
| `POD_UPWARD_REPORT_*` | The pod's upward report shape | `POD_UPWARD_REPORT_PREFIX` / `_MID` / `_SUFFIX` |
| `*_RULES` / `*_RULE` | A standing rule appended to a context | `INTAKE_RULES`, `OUTPUT_BATCHING_RULE` |

### The `_PREFIX` / `_MID` / `_SUFFIX` convention

A context built from several parts is split into named fragments rather than one
long string:

```
IC_CTX_INSTRUCTION_PREFIX  +  <dynamic content>  +  IC_CTX_INSTRUCTION_SUFFIX
```

This exists so the **dynamic content stays in the middle** and the static
framing is reviewable in one place. `IC_CTX_PATH_RULES_CONCRETE_*` is the
extreme case — seven fragments (`_BARE`, `_CONCRETE_PREFIX`, `_CONCRETE_MID`,
`_CONCRETE_END`, `_CONCRETE_SUFFIX`, `_CONCRETE_TAIL`) because the path rules are
composed differently per role kind.

**Practical consequence:** if you change a prompt's framing, you may need to
change a `_PREFIX` *and* a `_SUFFIX`, and the test that checks composition will
catch a mismatch.

---

## The usage-comment requirement

`tests/test_prompts.py::test_usage_comment_density` (`:194`) enforces that the
module carries a usage comment for each *group* of prompt parts:

```python
assert n_comments >= n_constants // 2
```

It counts top-level assignment lines (`^[A-Z][A-Z0-9_]*\s*=`) against comment
lines, and requires **at least half** the constants to be covered by a nearby
comment. The rest are grouped under the same comment as a preceding part.

**Why this matters:** a 423-line file of bare strings is unusable without
annotations. The comment above a group says *which builder composes it and when*.
If you add a batch of constants, add a comment per group or the density test
fails.

Two companion tests:
- `test_prompts_module_has_usage_comments` (`:179`) — comments exist at all.
- `test_prompt_constants_are_nonempty_strings` (`:122`) — no constant is empty.

---

## The purity tests

`tests/test_prompts.py` has seven tests. The two that enforce the *architecture*
(not just the content):

- **`test_runtime_modules_use_prompts`** (`:132`) — the runtime modules actually
  import and reference the prompts. This is what stops a phase module from
  growing a private inline prompt: if you move a string out of `prompts/` and
  inline it, this test notices the reference disappeared.
- **`test_prompts_module_exports_expected_constants`** (`:115`) — the expected
  constants are present.

Together with `test_intake_context_uses_intake_rules` (`:169`), they make the
"prompts live in `prompts/`" rule **enforced rather than aspirational**.

---

## Editing rules

1. **Change text here, never in a phase module.** Inlining a prompt breaks
   `test_runtime_modules_use_prompts`.
2. **Keep a constant a pure string.** No f-strings, no interpolation, no
   conditionals — the dynamic content is composed by the caller from the
   `_PREFIX`/`_MID`/`_SUFFIX` fragments.
3. **Add a usage comment per group** when you add constants (the density test).
4. **A prompt change is a behavior change.** Unlike a code comment, editing one
   of these strings changes what the model does. Treat it with the same care as a
   logic change — and note that the repo's two remaining stale
   HR/Safety/Morality references (`:109`, `:129`) were deliberately **not**
   reworded during the Epic 1 documentation pass for exactly this reason. See
   the owner question in `AUDIT_PLAN.md` → Story 1.1.

---

## See also

- [`../runtime/README.md`](../runtime/README.md) — the phases that consume these.
- [`../roles/README.md`](../roles/README.md) — the roles each context is built for.
- [`../tests/README.md`](../tests/README.md) — the test map.