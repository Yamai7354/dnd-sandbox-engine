"""Experimentation and ablation module switches for governed agents.

Defaults are safe and deterministic (zero implicit cloud calls).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DomainMode = Literal["disabled", "deterministic", "shadow", "active"]


class GovernanceSwitches(BaseModel):
    """Explicit host-owned switches for experimentation, ablations, and safe rollback."""

    model_config = ConfigDict(extra="forbid")

    mode: DomainMode = "deterministic"
    domain_modes: dict[str, DomainMode] = Field(
        default_factory=lambda: {
            "director": "deterministic",
            "story": "deterministic",
            "quest": "deterministic",
            "character": "deterministic",
            "faction": "deterministic",
            "creature": "deterministic",
            "actor": "deterministic",
            "narrator": "deterministic",
        }
    )

    # Explicit mutually exclusive autonomous decision owners; baseline is the control.
    actor_authority: Literal["governed", "baseline"] = "governed"
    faction_authority: Literal["governed", "baseline"] = "governed"

    def autonomous_owner(self, role: Literal["actor", "faction"]) -> str:
        configured = self.actor_authority if role == "actor" else self.faction_authority
        if configured == "baseline" or not self.can_mutate(role):
            return "baseline"
        if role == "faction" and not self.use_domain_coordination:
            return "baseline"
        return "governed"

    # Top-down ablation switches (DND-061)
    use_domain_coordination: bool = True
    use_subjective_knowledge: bool = True
    use_adaptive_activation: bool = True
    use_creative_jurisdiction: bool = True
    enable_llm_reasoning: bool = False  # Always opt-in after cost approval

    # Bounded scheduler & budget defaults (configurable calibration knobs, not optimal claims)
    max_calls_per_turn: int = Field(default=8, ge=0)
    max_actions_per_turn: int = Field(default=12, ge=0)
    max_tokens_per_turn: int = Field(default=8000, ge=0)
    max_causal_depth: int = Field(default=4, ge=1)
    max_concurrency: int = Field(default=1, ge=1)
    active_pressure_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    prominent_pressure_threshold: float = Field(default=0.8, ge=0.0, le=1.0)
    starvation_aging_per_turn: float = Field(default=0.15, ge=0.0, le=1.0)

    def effective_mode(self, role: str) -> DomainMode:
        """Resolve effective execution mode for a given role.

        Global ``disabled`` disables all roles.
        Global ``shadow`` caps both ``active`` and ``deterministic`` to ``shadow``
        so global shadow mode can NEVER commit canonical mutations.
        """
        if self.mode == "disabled":
            return "disabled"
        role_mode = self.domain_modes.get(role.lower(), self.mode)
        if role_mode == "disabled":
            return "disabled"
        if self.mode == "shadow" and role_mode in ("active", "deterministic"):
            return "shadow"
        return role_mode

    def can_mutate(self, role: str) -> bool:
        """Only deterministic and active modes may commit canonical state mutations."""
        return self.effective_mode(role) in ("deterministic", "active")

    @classmethod
    def disabled(cls) -> "GovernanceSwitches":
        return cls(mode="disabled")

    @classmethod
    def deterministic_only(cls) -> "GovernanceSwitches":
        return cls(mode="deterministic", enable_llm_reasoning=False)

    @classmethod
    def no_domain_coordination(cls) -> "GovernanceSwitches":
        return cls(mode="deterministic", use_domain_coordination=False)

    @classmethod
    def no_subjective_knowledge(cls) -> "GovernanceSwitches":
        return cls(mode="deterministic", use_subjective_knowledge=False)

    @classmethod
    def no_adaptive_activation(cls) -> "GovernanceSwitches":
        return cls(mode="deterministic", use_adaptive_activation=False)
