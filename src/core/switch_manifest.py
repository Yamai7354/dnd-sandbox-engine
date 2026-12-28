"""Host-owned feature-switch manifest and dependency validator (DND-080).

Ensures:
- Non-disableable core invariants (``revision_integrity``, ``inventory_integrity``,
  ``player_privacy``) cannot be turned off.
- Supported domain/subsystem modes (``disabled`` | ``shadow`` | ``deterministic`` | ``active``)
  are validated against their dependencies.
- Stale switch updates (mismatched ``expected_hash``) are rejected cleanly.
- Exact config hash is persisted with saves and replay reports.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from .governance.switches import GovernanceSwitches

NON_DISABLEABLE_GUARANTEES = frozenset(
    {
        "revision_integrity",
        "inventory_integrity",
        "player_privacy",
        "branch_isolation",
    }
)

SWITCH_DEPENDENCIES: dict[str, list[str]] = {
    "use_creative_jurisdiction": ["use_domain_coordination"],
    "enable_llm_reasoning": ["use_subjective_knowledge"],
}


def compute_switch_hash(switches: GovernanceSwitches) -> str:
    payload = switches.model_dump()
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def get_switch_manifest(switches: GovernanceSwitches) -> dict[str, Any]:
    return {
        "config_hash": compute_switch_hash(switches),
        "mode": switches.mode,
        "non_disableable": sorted(NON_DISABLEABLE_GUARANTEES),
        "dependencies": SWITCH_DEPENDENCIES,
        "effective_switches": switches.model_dump(),
        "shadow_commits_allowed": False,
        "live_inference_opt_in": bool(switches.enable_llm_reasoning),
        "msr_dependency": False,
    }


def validate_switch_update(
    current: GovernanceSwitches,
    patch: dict[str, Any],
    *,
    expected_hash: str | None = None,
) -> tuple[bool, str, GovernanceSwitches | None]:
    """Reject stale updates, attempts to disable core invariants, and dependency breaks."""
    current_hash = compute_switch_hash(current)
    if expected_hash is not None and expected_hash != current_hash:
        return False, f"stale_switch_hash:expected={expected_hash},current={current_hash}", None

    for key in NON_DISABLEABLE_GUARANTEES:
        if key in patch and patch[key] is False:
            return False, f"cannot_disable_invariant:{key}", None

    data = current.model_dump()
    data.update(patch)
    try:
        candidate = GovernanceSwitches.model_validate(data)
    except Exception as exc:
        return False, f"invalid_switch_config:{exc}", None

    for field, deps in SWITCH_DEPENDENCIES.items():
        if bool(getattr(candidate, field, False)):
            for dep in deps:
                if not bool(getattr(candidate, dep, False)):
                    return False, f"dependency_violation:{field}_requires_{dep}", None

    return True, "ok", candidate
