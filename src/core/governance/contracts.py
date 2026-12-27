"""Host-owned immutable versioned agent contracts and typed domain proposals (DND-040).

Rules enforced at schema & gateway boundaries:
- Strict Pydantic validation (``extra="forbid"``) rejects unknown operations, unknown
  fields, malformed IDs, missing causal references, and unsupported contract versions.
- No arbitrary JSON patch, raw SQL, or raw KG write commands exist.
- Model output can NEVER select its own role, permissions, scope, campaign, world,
  branch generation, or budget; the host binds ``HostContext`` separately.
- Narrator is strictly read-only.
- Actor knowledge and authoring/director context are distinct.
"""

from __future__ import annotations

import hashlib
import json
import re
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CONTRACT_VERSION = "1.0"
SUPPORTED_CONTRACT_VERSIONS: frozenset[str] = frozenset({CONTRACT_VERSION})

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,95}$")
_FORBIDDEN_PAYLOAD_KEYS: frozenset[str] = frozenset(
    {
        "role",
        "agent_id",
        "permissions",
        "granted_capabilities",
        "budget",
        "campaign_id",
        "world_id",
        "branch_generation",
        "sql",
        "query",
        "json_patch",
        "patch",
        "raw_kg",
        "cypher",
    }
)


def _validate_id(value: str, *, field_name: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned or not _SAFE_ID_RE.match(cleaned):
        raise ValueError(
            f"Malformed {field_name} '{value}': must match {_SAFE_ID_RE.pattern}."
        )
    return cleaned


class AgentRole(StrEnum):
    DIRECTOR = "director"
    STORY = "story"
    QUEST = "quest"
    CHARACTER = "character"
    FACTION = "faction"
    CREATURE = "creature"
    ACTOR = "actor"
    NARRATOR = "narrator"


class CommandKind(StrEnum):
    # Director (coordination only; never forces actor/story outcomes or overrides rules)
    SCHEDULE_ACTIVATION = "schedule_activation"
    ROUTE_REQUEST = "route_request"

    # Story (causal threads & pacing; never rewrites canon or forces outcomes)
    CREATE_STORY_THREAD = "create_story_thread"
    UPDATE_STORY_THREAD = "update_story_thread"

    # Quest (opportunities, lifecycle predicates, legitimate rewards)
    PROPOSE_QUEST = "propose_quest"
    TRANSITION_QUEST = "transition_quest"
    REWARD_QUEST = "reward_quest"

    # Faction (collective strategy & resource-constrained operations)
    PROPOSE_OPERATION = "propose_operation"
    ADVANCE_OPERATION = "advance_operation"
    UPDATE_OPERATION_STATUS = "update_operation_status"
    ADJUST_FACTION_RELATION = "adjust_faction_relation"

    # Character (bootstrap & development opportunities; never forces existing actor beliefs/choices)
    BOOTSTRAP_CHARACTER = "bootstrap_character"
    PROPOSE_CHARACTER_DEVELOPMENT = "propose_character_development"

    # Creature (ecology-constrained populations & creature bootstrap)
    BOOTSTRAP_CREATURE = "bootstrap_creature"
    UPDATE_POPULATION = "update_population"

    # Individual actor (own beliefs, intentions, activities, and action proposals only)
    RECORD_PERCEPTION = "record_perception"
    UPDATE_INTENTION = "update_intention"
    PROPOSE_ACTOR_ACTION = "propose_actor_action"
    ADAPT_DISPOSITION = "adapt_disposition"

    # Creative jurisdiction / materialization (through validated gateway only)
    MATERIALIZE_DETAIL = "materialize_detail"
    SUPERSEDE_ASSERTION = "supersede_assertion"

    # Cross-domain typed request (never grants authority)
    SEND_REQUEST = "send_request"


# Strict authority matrix: role -> allowed mutation commands.
# Narrator intentionally has EMPTY set (strictly read-only).
ROLE_ALLOWED_COMMANDS: dict[AgentRole, frozenset[CommandKind]] = {
    AgentRole.DIRECTOR: frozenset({CommandKind.SCHEDULE_ACTIVATION, CommandKind.ROUTE_REQUEST, CommandKind.SEND_REQUEST}),
    AgentRole.STORY: frozenset(
        {
            CommandKind.CREATE_STORY_THREAD,
            CommandKind.UPDATE_STORY_THREAD,
            CommandKind.SEND_REQUEST,
        }
    ),
    AgentRole.QUEST: frozenset(
        {
            CommandKind.PROPOSE_QUEST,
            CommandKind.TRANSITION_QUEST,
            CommandKind.REWARD_QUEST,
            CommandKind.SEND_REQUEST,
        }
    ),
    AgentRole.FACTION: frozenset(
        {
            CommandKind.PROPOSE_OPERATION,
            CommandKind.ADVANCE_OPERATION,
            CommandKind.UPDATE_OPERATION_STATUS,
            CommandKind.ADJUST_FACTION_RELATION,
            CommandKind.SEND_REQUEST,
        }
    ),
    AgentRole.CHARACTER: frozenset(
        {
            CommandKind.BOOTSTRAP_CHARACTER,
            CommandKind.PROPOSE_CHARACTER_DEVELOPMENT,
            CommandKind.MATERIALIZE_DETAIL,
            CommandKind.SUPERSEDE_ASSERTION,
            CommandKind.SEND_REQUEST,
        }
    ),
    AgentRole.CREATURE: frozenset(
        {
            CommandKind.BOOTSTRAP_CREATURE,
            CommandKind.UPDATE_POPULATION,
            CommandKind.MATERIALIZE_DETAIL,
            CommandKind.SEND_REQUEST,
        }
    ),
    AgentRole.ACTOR: frozenset(
        {
            CommandKind.RECORD_PERCEPTION,
            CommandKind.UPDATE_INTENTION,
            CommandKind.PROPOSE_ACTOR_ACTION,
            CommandKind.ADAPT_DISPOSITION,
            CommandKind.SEND_REQUEST,
        }
    ),
    AgentRole.NARRATOR: frozenset(),
}


class CausalRef(BaseModel):
    """Reference to an existing committed event, request, or prior record."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ref_kind: Literal["event", "request", "turn", "blueprint", "claim", "quest", "operation", "seed"]
    ref_id: str

    @field_validator("ref_id")
    @classmethod
    def _check_ref_id(cls, v: str) -> str:
        return _validate_id(v, field_name="causal ref_id")


class AgentContract(BaseModel):
    """Host-owned immutable contract defining an agent's jurisdiction and limits."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = CONTRACT_VERSION
    role: AgentRole
    read_scopes: tuple[str, ...]
    allowed_commands: frozenset[CommandKind]
    obligations: tuple[str, ...] = ()
    activation_triggers: tuple[str, ...] = ()
    max_calls_per_run: int = Field(default=2, ge=0)
    max_actions_per_run: int = Field(default=4, ge=0)
    max_tokens_per_run: int = Field(default=2000, ge=0)
    max_delegation_depth: int = Field(default=3, ge=0)
    disabled_modes: tuple[str, ...] = ("disabled",)
    authoring_context_allowed: bool = False
    is_read_only: bool = False

    @field_validator("contract_version")
    @classmethod
    def _check_version(cls, v: str) -> str:
        if v not in SUPPORTED_CONTRACT_VERSIONS:
            raise ValueError(f"Unsupported contract_version '{v}'. Supported: {sorted(SUPPORTED_CONTRACT_VERSIONS)}")
        return v

    def capability_set(self) -> frozenset[str]:
        """MAR CapabilitySet-compatible string identifiers for this contract."""
        return frozenset(f"cmd:{cmd.value}" for cmd in self.allowed_commands)


class HostContext(BaseModel):
    """Host-bound identity and scope — NEVER accepted from model output."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = CONTRACT_VERSION
    agent_id: str
    role: AgentRole
    campaign_id: str
    world_id: str
    branch_generation: int = Field(ge=0)
    assigned_entity_ids: frozenset[str] = Field(default_factory=frozenset)
    read_scopes: frozenset[str] = Field(default_factory=frozenset)
    allowed_commands: frozenset[CommandKind] = Field(default_factory=frozenset)
    max_calls: int = Field(default=2, ge=0)
    max_tokens: int = Field(default=2000, ge=0)
    mode: Literal["disabled", "deterministic", "shadow", "active"] = "deterministic"

    @field_validator("agent_id", "campaign_id", "world_id")
    @classmethod
    def _check_ids(cls, v: str, info) -> str:
        return _validate_id(v, field_name=info.field_name)


class Proposal(BaseModel):
    """Typed, strictly validated mutation proposal submitted to the host gateway."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    proposal_id: str
    schema_version: str = CONTRACT_VERSION
    command: CommandKind
    target_id: str
    expected_revision: int = Field(ge=0)
    causal_refs: tuple[CausalRef, ...] = Field(min_length=1)
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("proposal_id", "target_id")
    @classmethod
    def _check_ids(cls, v: str, info) -> str:
        return _validate_id(v, field_name=info.field_name)

    @field_validator("schema_version")
    @classmethod
    def _check_schema_version(cls, v: str) -> str:
        if v not in SUPPORTED_CONTRACT_VERSIONS:
            raise ValueError(
                f"Unsupported proposal schema_version '{v}'. Supported: {sorted(SUPPORTED_CONTRACT_VERSIONS)}"
            )
        return v

    @model_validator(mode="after")
    def _reject_forged_fields(self) -> "Proposal":
        bad = set(self.payload.keys()) & _FORBIDDEN_PAYLOAD_KEYS
        if bad:
            raise ValueError(
                f"Proposal payload cannot supply host-owned or unrestricted keys: {sorted(bad)}"
            )
        return self

    def payload_hash(self) -> str:
        canonical = json.dumps(
            {
                "proposal_id": self.proposal_id,
                "schema_version": self.schema_version,
                "command": self.command.value,
                "target_id": self.target_id,
                "expected_revision": self.expected_revision,
                "causal_refs": [r.model_dump() for r in self.causal_refs],
                "payload": self.payload,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class CrossAgentRequest(BaseModel):
    """Typed cross-domain request; creating a request NEVER grants authority."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    request_id: str
    schema_version: str = CONTRACT_VERSION
    source_agent_id: str
    source_role: AgentRole
    target_role: AgentRole
    target_entity_id: str
    requested_command: CommandKind
    causal_refs: tuple[CausalRef, ...] = Field(min_length=1)
    expected_revision: int = Field(ge=0)
    expires_at_time: int = Field(ge=0)
    lineage: tuple[str, ...] = ()
    depth: int = Field(default=0, ge=0)
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("request_id", "source_agent_id", "target_entity_id")
    @classmethod
    def _check_ids(cls, v: str, info) -> str:
        return _validate_id(v, field_name=info.field_name)

    @field_validator("schema_version")
    @classmethod
    def _check_ver(cls, v: str) -> str:
        if v not in SUPPORTED_CONTRACT_VERSIONS:
            raise ValueError(f"Unsupported request schema_version '{v}'.")
        return v

    @model_validator(mode="after")
    def _reject_forged_payload(self) -> "CrossAgentRequest":
        bad = set(self.payload.keys()) & _FORBIDDEN_PAYLOAD_KEYS
        if bad:
            raise ValueError(f"Request payload cannot include forbidden keys: {sorted(bad)}")
        return self


def build_default_contracts() -> dict[AgentRole, AgentContract]:
    """Build the canonical host-owned immutable contract registry."""
    return {
        AgentRole.DIRECTOR: AgentContract(
            role=AgentRole.DIRECTOR,
            read_scopes=("world:summary", "events:committed", "budgets"),
            allowed_commands=ROLE_ALLOWED_COMMANDS[AgentRole.DIRECTOR],
            obligations=("coordinate_activation", "enforce_pacing_budget"),
            activation_triggers=("world_tick", "player_action"),
            max_calls_per_run=1,
            max_actions_per_run=8,
            authoring_context_allowed=True,
        ),
        AgentRole.STORY: AgentContract(
            role=AgentRole.STORY,
            read_scopes=("world:summary", "events:committed", "story:threads"),
            allowed_commands=ROLE_ALLOWED_COMMANDS[AgentRole.STORY],
            obligations=("maintain_causal_threads", "propose_pacing"),
            activation_triggers=("quest_transition", "faction_action", "player_action"),
            authoring_context_allowed=True,
        ),
        AgentRole.QUEST: AgentContract(
            role=AgentRole.QUEST,
            read_scopes=("world:summary", "events:committed", "quests:all"),
            allowed_commands=ROLE_ALLOWED_COMMANDS[AgentRole.QUEST],
            obligations=("maintain_opportunities", "validate_predicates"),
            activation_triggers=("faction_action", "clock_consequence", "player_action", "entity_retired"),
            authoring_context_allowed=True,
        ),
        AgentRole.FACTION: AgentContract(
            role=AgentRole.FACTION,
            read_scopes=("world:summary", "events:committed", "faction:self"),
            allowed_commands=ROLE_ALLOWED_COMMANDS[AgentRole.FACTION],
            obligations=("plan_collective_strategy", "respect_resources"),
            activation_triggers=("world_tick", "player_action", "clock_consequence"),
            authoring_context_allowed=False,
        ),
        AgentRole.CHARACTER: AgentContract(
            role=AgentRole.CHARACTER,
            read_scopes=("world:summary", "catalog:characters", "entities:lifecycle"),
            allowed_commands=ROLE_ALLOWED_COMMANDS[AgentRole.CHARACTER],
            obligations=("bootstrap_identity", "preserve_history"),
            activation_triggers=("materialize_detail", "send_request"),
            authoring_context_allowed=True,
        ),
        AgentRole.CREATURE: AgentContract(
            role=AgentRole.CREATURE,
            read_scopes=("world:summary", "catalog:monsters", "ecology:capacity"),
            allowed_commands=ROLE_ALLOWED_COMMANDS[AgentRole.CREATURE],
            obligations=("respect_habitat_capacity", "preserve_template_provenance"),
            activation_triggers=("world_tick", "materialize_detail", "send_request"),
            authoring_context_allowed=True,
        ),
        AgentRole.ACTOR: AgentContract(
            role=AgentRole.ACTOR,
            read_scopes=("actor:self", "events:local_perceived"),
            allowed_commands=ROLE_ALLOWED_COMMANDS[AgentRole.ACTOR],
            obligations=("observe_situated_evidence", "act_within_capabilities"),
            activation_triggers=("events:local_perceived", "world_tick"),
            authoring_context_allowed=False,
        ),
        AgentRole.NARRATOR: AgentContract(
            role=AgentRole.NARRATOR,
            read_scopes=("player:visible", "actor:dialogue_authorized"),
            allowed_commands=frozenset(),
            obligations=("present_observable_facts_only",),
            activation_triggers=("player_turn_render",),
            max_actions_per_run=0,
            max_delegation_depth=0,
            authoring_context_allowed=False,
            is_read_only=True,
        ),
    }


def validate_proposal_authority(
    host_ctx: HostContext,
    proposal: Proposal,
    contracts: dict[AgentRole, AgentContract] | None = None,
) -> tuple[bool, str]:
    """Validate that ``host_ctx`` authorizes ``proposal`` (command + target ownership + mode)."""
    if host_ctx.mode in ("disabled", "shadow"):
        return False, f"mode_read_only:{host_ctx.mode}"

    contract_map = contracts or build_default_contracts()
    contract = contract_map.get(host_ctx.role)
    if contract is None:
        return False, f"unknown_role:{host_ctx.role}"
    if contract.is_read_only:
        return False, f"role_read_only:{host_ctx.role.value}"
    if proposal.command not in contract.allowed_commands:
        return False, f"command_not_allowed:{host_ctx.role.value}:{proposal.command.value}"
    if host_ctx.allowed_commands and proposal.command not in host_ctx.allowed_commands:
        return False, f"command_not_granted:{proposal.command.value}"
    if (
        host_ctx.role in (AgentRole.ACTOR, AgentRole.FACTION)
        and host_ctx.assigned_entity_ids
        and proposal.target_id not in host_ctx.assigned_entity_ids
    ):
        return False, f"target_not_owned:{host_ctx.agent_id}:{proposal.target_id}"
    return True, "ok"
