"""Backward-compatible facade (Epic 3.1b). The dispatch helpers were split
into cohesive sibling modules (``dispatch_context.py``,
``dispatch_reports.py``, ``dispatch_pods.py``, ``dispatch_edits.py``,
``dispatch_roles.py``, ``dispatch_orchestrate.py``). New code should import
from those directly; this facade exists so the existing
``from runtime.dispatch_common import ...`` call sites keep working.

The split is a **pure move** — no helper's body, docstring, or logic changed.
The sibling modules form a DAG (no import cycle):

    dispatch_orchestrate  (the prompt-context builders + ``dispatch()``)
        ^                     ^
        |                     |
    dispatch_context      dispatch_pods / dispatch_reports
    (policy I/O, the        (pod glue; the bounded upward
     contained IC invoke,    report + the decomposition
     ``generate_head_       reader)
     policies``)
        ^
        |
    dispatch_edits / dispatch_roles  (the self-edit gate; the role lifecycle)
"""


from __future__ import annotations


# --- The dispatch helpers (they live in the sibling modules) ----------------

from runtime.dispatch_orchestrate import (  # noqa: F401
    mission_digest,
    _leader_ctx,
    _head_ctx,
    _manager_ctx,
    _ic_ctx,
    _policy_ctx,
    dispatch,
)
from runtime.dispatch_reports import (  # noqa: F401
    _upward_report,
    _invoke_decomposition,
    _decomposition_list,
)
from runtime.dispatch_context import (  # noqa: F401
    _read_policy,
    _write_policy,
    _work_path,
    _file_type,
    _invoke_ic,
    _ic_pre_read,
    generate_head_policies,
)
from runtime.dispatch_pods import (  # noqa: F401
    _run_contained_pod,
    safe_form_pod,
    _send_pod_failure_to_initiator,
    _task_types,
    _pod_topic,
    _check_pod_triggers,
)
from runtime.dispatch_edits import (  # noqa: F401
    _self_edit_log,
    _repair_edit_paths,
    _run_self_edits,
    _retry_refused_edits,
    _apply_ic_self_edits,
)
from runtime.dispatch_roles import (  # noqa: F401
    _efficiency_panel_text,
    _reassign_role,
    _process_efficiency,
    _ensure_role,
    _send_hire_failure_to_initiator,
    _fire_role,
    _automation_slug,
    run_automation,
)


# --- The prompt parts the dispatch composes ---------------------------------
# Re-exported so the old ``runtime.dispatch_common`` namespace keeps resolving
# them (the sibling modules import the ones each of them actually uses).

from prompts import (  # noqa: F401
    AUTOMATION_CTX_MID,
    AUTOMATION_CTX_PREFIX,
    AUTOMATION_CTX_SUFFIX,
    DECOMPOSITION_RETRY_NUDGE,
    HEAD_CTX_DIGEST,
    HEAD_CTX_INSTRUCTION,
    HEAD_CTX_OBJ,
    HEAD_CTX_PREFIX,
    IC_CTX_CLAR_PREFIX,
    IC_CTX_DIGEST,
    IC_CTX_INSTRUCTION_MID,
    IC_CTX_INSTRUCTION_PREFIX,
    IC_CTX_INSTRUCTION_SUFFIX,
    IC_CTX_PATH_RULES_BARE,
    IC_CTX_PATH_RULES_CONCRETE_END,
    IC_CTX_PATH_RULES_CONCRETE_MID,
    IC_CTX_PATH_RULES_CONCRETE_PREFIX,
    IC_CTX_PATH_RULES_CONCRETE_SUFFIX,
    IC_CTX_PATH_RULES_CONCRETE_TAIL,
    IC_CTX_POLICY,
    IC_CTX_PREFIX,
    IC_CTX_TASK,
    IC_CTX_WORK_DIR,
    IC_CTX_WRITE_ALL,
    IC_RETRY_NUDGE,
    LEADER_CTX_DIGEST,
    LEADER_CTX_INSTRUCTION,
    LEADER_CTX_NO_INVENT,
    OUTPUT_BATCHING_RULE,
    MANAGER_CTX_CLAR_PREFIX,
    MANAGER_CTX_DIGEST,
    MANAGER_CTX_INSTRUCTION,
    MANAGER_CTX_OBJ,
    MANAGER_CTX_POLICY,
    MANAGER_CTX_PREFIX,
    POLICY_CTX_CLAR_PREFIX,
    POLICY_CTX_DIRECTIVE,
    POLICY_CTX_EXISTING,
    POLICY_CTX_INSTRUCTION,
    POLICY_CTX_OBJ,
    POLICY_CTX_PREFIX,
    POD_UPWARD_REPORT_MID,
    POD_UPWARD_REPORT_PREFIX,
    POD_UPWARD_REPORT_SUFFIX,
    SELF_EDIT_CORRECTION_MID,
    SELF_EDIT_CORRECTION_PREFIX,
    SELF_EDIT_CORRECTION_SUFFIX,
)