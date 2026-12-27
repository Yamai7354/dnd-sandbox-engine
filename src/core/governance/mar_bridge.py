"""MAR integration adapter (DND-041).

Reuses MAR's real ``AgentRuntime``, ``ToolBus``, ``ToolRegistry``, ``PolicyEngine``,
``PolicyRegistry``, ``CapabilitySet``, ``RunBudget``, and ``CancellationController``.
Adds:
- ``DeterministicModelSubstitute`` for reproducible zero-cost testing/offline runs.
- ``UsageLedger`` separating actual call counts, token availability (``None`` when
  unknown — never silently coerced to zero), and estimated cost (``None`` when unknown).
- Commit-aware cancellation semantics and receipt reconciliation helper.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from agent_runtime.budget import CancellationController, RunBudget, with_run_budget
from agent_runtime.contracts import RunContext, RunRequest, UsageRecord
from agent_runtime.kernel import PolicyDecision
from agent_runtime.policy import Capability, CapabilitySet, PolicyEngine, PolicyRegistry
from agent_runtime.tools import Tool, ToolBus, ToolCall, ToolRegistry, ToolResult, ToolResultStatus

from .contracts import AgentContract, AgentRole, CommandKind, HostContext, Proposal, build_default_contracts


class UsageEntry(dict):
    """Lightweight structured usage record."""


@dataclass
class UsageLedger:
    """Tracks actual model/tool calls, token availability, and estimated cost.

    Invariant: unknown tokens or unknown cost remain ``None`` — never coerced to ``0``.
    """

    model_calls: int = 0
    tool_calls: int = 0
    known_input_tokens: int | None = 0
    known_output_tokens: int | None = 0
    estimated_cost_usd: float | None = 0.0
    has_unknown_usage: bool = False
    entries: list[dict[str, Any]] = field(default_factory=list)

    def record_model_call(
        self,
        *,
        provider: str,
        model: str,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        estimated_cost_usd: float | None = None,
        is_substitute: bool = False,
    ) -> None:
        self.model_calls += 1
        if input_tokens is None or output_tokens is None:
            self.has_unknown_usage = True
            self.known_input_tokens = None if input_tokens is None else self.known_input_tokens
            self.known_output_tokens = None if output_tokens is None else self.known_output_tokens
        elif self.known_input_tokens is not None and self.known_output_tokens is not None:
            self.known_input_tokens += input_tokens
            self.known_output_tokens += output_tokens

        if estimated_cost_usd is None:
            self.has_unknown_usage = True
            self.estimated_cost_usd = None
        elif self.estimated_cost_usd is not None:
            self.estimated_cost_usd += estimated_cost_usd

        self.entries.append(
            {
                "provider": provider,
                "model": model,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "estimated_cost_usd": estimated_cost_usd,
                "is_substitute": is_substitute,
            }
        )

    def record_tool_call(self, tool_name: str, status: str) -> None:
        self.tool_calls += 1
        self.entries.append({"tool_name": tool_name, "status": status})

    def summary(self) -> dict[str, Any]:
        return {
            "model_calls": self.model_calls,
            "tool_calls": self.tool_calls,
            "input_tokens": self.known_input_tokens,
            "output_tokens": self.known_output_tokens,
            "estimated_cost_usd": self.estimated_cost_usd,
            "has_unknown_usage": self.has_unknown_usage,
        }


class DeterministicModelSubstitute:
    """Seedable offline model substitute (zero live inference calls)."""

    def __init__(
        self,
        *,
        responses: dict[str, Any] | None = None,
        handler: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
        model_name: str = "deterministic-substitute-v1",
    ) -> None:
        self._responses = dict(responses or {})
        self._handler = handler
        self.model_name = model_name
        self.call_count = 0

    def invoke(self, key: str, context: dict[str, Any], ledger: UsageLedger | None = None) -> dict[str, Any]:
        self.call_count += 1
        if ledger is not None:
            ledger.record_model_call(
                provider="local_substitute",
                model=self.model_name,
                input_tokens=0,
                output_tokens=0,
                estimated_cost_usd=0.0,
                is_substitute=True,
            )
        if self._handler is not None:
            return self._handler(key, context)
        return dict(self._responses.get(key, {}))


class _HostContractPolicy:
    """MAR Policy enforcing Noesis HostContext authority before any tool handler runs."""

    def __init__(self, contracts: dict[AgentRole, AgentContract]) -> None:
        self._contracts = contracts

    async def evaluate(
        self,
        *,
        action: str,
        context: RunContext,
        capabilities: CapabilitySet,
        metadata: dict[str, Any] | None = None,
    ) -> PolicyDecision:
        host_ctx: HostContext | None = getattr(context, "host_context", None)
        if not isinstance(host_ctx, HostContext):
            return PolicyDecision.deny(
                action=action,
                policy_id="noesis-host-contract",
                reason="missing host_context",
            )
        if host_ctx.mode in ("disabled", "shadow"):
            return PolicyDecision.deny(
                action=action,
                policy_id="noesis-host-contract",
                reason=f"agent mode '{host_ctx.mode}' cannot mutate world state",
            )
        contract = self._contracts.get(host_ctx.role)
        if contract is None or contract.is_read_only:
            return PolicyDecision.deny(
                action=action,
                policy_id="noesis-host-contract",
                reason=f"role '{host_ctx.role.value}' is read-only or unknown",
            )
        cap_needed = f"cmd:{action.removeprefix('tool:')}"
        if not capabilities.has(cap_needed):
            return PolicyDecision.deny(
                action=action,
                policy_id="noesis-host-contract",
                reason=f"role '{host_ctx.role.value}' lacks capability '{cap_needed}'",
            )
        return PolicyDecision.allow(action=action, policy_id="noesis-host-contract")


class GovernedMARBridge:
    """Single mutation route through MAR ``ToolBus`` + ``PolicyEngine``.

    No agent calls mutation handlers directly; every mutation is registered as a
    typed tool requiring ``cmd:<command>`` capability and host policy approval.
    """

    def __init__(
        self,
        *,
        contracts: dict[AgentRole, AgentContract] | None = None,
        mutation_executor: Callable[[HostContext, Proposal], dict[str, Any]] | None = None,
        usage_ledger: UsageLedger | None = None,
    ) -> None:
        self.contracts = contracts or build_default_contracts()
        self.mutation_executor = mutation_executor
        self.usage_ledger = usage_ledger or UsageLedger()
        self.registry = ToolRegistry()
        self.policy_registry = PolicyRegistry()
        self.policy_registry.register("noesis_host_contract", _HostContractPolicy(self.contracts))
        self.policy_engine = PolicyEngine(registry=self.policy_registry)
        self._register_command_tools()

    def _register_command_tools(self) -> None:
        for cmd in CommandKind:
            async def _handler(args: dict[str, Any], ctx: RunContext, _cmd: CommandKind = cmd) -> dict[str, Any]:
                host_ctx: HostContext = getattr(ctx, "host_context")
                proposal = Proposal.model_validate(args["proposal"])
                if proposal.command != _cmd:
                    raise ValueError(f"Tool '{_cmd.value}' cannot execute command '{proposal.command.value}'.")
                if self.mutation_executor is None:
                    raise RuntimeError("No mutation_executor bound to GovernedMARBridge.")
                return self.mutation_executor(host_ctx, proposal)

            self.registry.register(
                Tool(
                    name=cmd.value,
                    handler=_handler,
                    description=f"Host-governed mutation tool for {cmd.value}",
                    parameters_schema={
                        "type": "object",
                        "properties": {"proposal": {"type": "object"}},
                        "required": ["proposal"],
                    },
                    required_capability=f"cmd:{cmd.value}",
                )
            )

    def _build_run_context(
        self,
        host_ctx: HostContext,
        *,
        cancellation: CancellationController | None = None,
    ) -> tuple[RunContext, frozenset[str], CancellationController]:
        contract = self.contracts[host_ctx.role]
        caps = contract.capability_set()
        if host_ctx.allowed_commands:
            caps = caps & frozenset(f"cmd:{c.value}" for c in host_ctx.allowed_commands)
        cap_set = CapabilitySet(granted=caps)
        cancel = cancellation or CancellationController()
        budget = RunBudget(
            max_model_calls=host_ctx.max_calls,
            max_tool_calls=contract.max_actions_per_run,
            max_tokens=host_ctx.max_tokens,
        )
        req = RunRequest(
            agent_id=host_ctx.agent_id,
            session_id=f"{host_ctx.campaign_id}:{host_ctx.world_id}",
            input=f"governed:{host_ctx.role.value}",
        )
        ctx = RunContext(
            run_id=req.run_id,
            agent_id=req.agent_id,
            request=req,
            granted_capabilities=cap_set,
            host_context=host_ctx,
            cancellation_token=cancel.token,
        )
        ctx = with_run_budget(ctx, budget)
        return ctx, caps, cancel

    async def execute_proposal_async(
        self,
        host_ctx: HostContext,
        proposal: Proposal,
        *,
        cancellation: CancellationController | None = None,
        receipt_lookup: Callable[[str], dict[str, Any] | None] | None = None,
    ) -> dict[str, Any]:
        """Run a typed ``Proposal`` through MAR ``ToolBus`` with commit-aware cancellation."""
        ctx, caps, cancel = self._build_run_context(host_ctx, cancellation=cancellation)
        bus = ToolBus(
            registry=self.registry,
            policy_gate=self.policy_engine,
            max_calls=self.contracts[host_ctx.role].max_actions_per_run,
        )
        call = ToolCall(
            tool_name=proposal.command.value,
            arguments={"proposal": proposal.model_dump(mode="json")},
        )
        result: ToolResult = await bus.invoke(call, context=ctx, granted_capabilities=caps)
        self.usage_ledger.record_tool_call(call.tool_name, result.status.value)

        if result.status == ToolResultStatus.SUCCEEDED:
            out = dict(result.output or {})
            if cancel.is_cancelled:
                out["post_commit_cancel_warning"] = True
            return out

        # Reconcile ambiguous outcome from durable receipt if available
        if receipt_lookup is not None and result.status in (ToolResultStatus.FAILED, ToolResultStatus.CANCELLED):
            existing = receipt_lookup(proposal.proposal_id)
            if existing is not None:
                return {
                    "accepted": existing.get("status") == "committed",
                    "reconciled_from_receipt": True,
                    "receipt": existing,
                    "reason": f"reconciled_after_{result.status.value}",
                }

        return {
            "accepted": False,
            "status": result.status.value,
            "reason": result.error.message if result.error else result.status.value,
            "category": result.error.category if result.error else "rejected",
        }

    def execute_proposal(
        self,
        host_ctx: HostContext,
        proposal: Proposal,
        *,
        cancellation: CancellationController | None = None,
        receipt_lookup: Callable[[str], dict[str, Any] | None] | None = None,
    ) -> dict[str, Any]:
        """Synchronous convenience wrapper for ``execute_proposal_async``."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop and loop.is_running():
            raise RuntimeError("Use await execute_proposal_async() inside an active event loop.")
        return asyncio.run(
            self.execute_proposal_async(
                host_ctx,
                proposal,
                cancellation=cancellation,
                receipt_lookup=receipt_lookup,
            )
        )
