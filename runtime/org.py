"""Backward-compatible facade (Epic 3.1a). The org-chart **model** lives in
`runtime/org_model.py`; the **operations** (bootstrap/hire/fire/replace-leader/
offloading) live in `runtime/org_ops.py`. New code should import from those
modules directly; this facade exists so existing `from runtime.org import ...`
call sites keep working."""

from runtime.org_model import OrgState, ResourcingError, ResourcingVetoed, BootstrapError, required_approver, resolve_role_definition  # noqa: F401
from runtime.org_ops import bootstrap, hire, fire, replace_leader, run_leader_replacement_vote, REQUIRED_DEPARTMENTS, DIRECT_IC_CAP, MAX_ORG_ROLES  # noqa: F401
# The bootstrap prompts stay reachable from this module: `tests/test_prompts.py`
# asserts `hasattr(runtime.org, "BOOTSTRAP_INSTRUCTION"/"BOOTSTRAP_RETRY")`.
from prompts import BOOTSTRAP_INSTRUCTION, BOOTSTRAP_RETRY  # noqa: F401