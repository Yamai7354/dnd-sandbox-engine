"""Noesis Governed Agent Architecture (P6-P10, DND-039 through DND-062).

Reuses MAR (``agent_runtime``) for execution/policy/tool-bus/budget/cancellation
and KGK (``kgk``) via ``CampaignMemoryScope`` for scoped durable projections.
All runtime state stays in the canonical ``session_store`` SQLite database.
"""

from .contracts import (
    CONTRACT_VERSION,
    ROLE_ALLOWED_COMMANDS,
    AgentContract,
    AgentRole,
    CausalRef,
    CommandKind,
    CrossAgentRequest,
    HostContext,
    Proposal,
    build_default_contracts,
    validate_proposal_authority,
)
from .switches import DomainMode, GovernanceSwitches

__all__ = [
    "CONTRACT_VERSION",
    "ROLE_ALLOWED_COMMANDS",
    "AgentContract",
    "AgentRole",
    "CausalRef",
    "CommandKind",
    "CrossAgentRequest",
    "DomainMode",
    "GovernanceSwitches",
    "HostContext",
    "Proposal",
    "build_default_contracts",
    "validate_proposal_authority",
]
