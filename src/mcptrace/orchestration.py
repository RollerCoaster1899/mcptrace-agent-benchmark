"""Agent orchestration strategies.

Four methods: single_agent (baseline), hooked_react, plan_execute,
multi_agent_review. Each uses the same scenario/ground truth and
returns a trace record.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any

from mcptrace.hooks import HookPipeline
from mcptrace.mcp_client import McpClient
from mcptrace.prompts import (
    buildHookedReactSystemPrompt,
    buildMultiAgentAnalystPrompt,
    buildMultiAgentReviewerPrompt,
    buildPlanExecuteSystemPrompt,
    buildSingleAgentSystemPrompt,
    buildToolDefinitionsPrompt,
)
from mcptrace.provider import (
    BaseProvider,
    ProviderError,
    ProviderMessage,
    ScriptedProvider,
    _aggregateUsage,
    buildToolResultMessage,
)
from mcptrace.scenarios import Scenario
from mcptrace.trace import (
    HookEventRecord,
    MessageRecord,
    ToolInvocationRecord,
    TraceRecord,
)


class AgentStrategy(ABC):
    """Abstract base for agent orchestration strategies."""

    def __init__(
        self,
        name: str,
        scenario: Scenario,
        provider: BaseProvider,
        hooks: HookPipeline,
        client: McpClient,
        config: dict[str, Any] | None = None,
    ) -> None:
        self.name = name
        self.scenario = scenario
        self.provider = provider
        self.hooks = hooks
        self.client = client
        self.config = config or {}
        self._toolCallCounter = 0

    @abstractmethod
    async def run(self) -> TraceRecord: ...

    def _nextToolCallId(self) -> str:
        """Generate a deterministic tool call ID."""
        self._toolCallCounter += 1
        return f"call_{self.name}_{self.scenario.scenarioId}_{self._toolCallCounter}"

    def _buildTrace(
        self,
        messages: list[ProviderMessage],
        toolInvocations: list[ToolInvocationRecord],
        diagnosis: str | None,
        correctDiagnosis: bool | None,
        totalLatencyMs: float,
        usage: dict[str, int] | None,
    ) -> TraceRecord:
        return TraceRecord(
            scenarioId=self.scenario.scenarioId,
            method=self.name,
            provider=self.provider.providerName,
            model=self.provider.model,
            messages=[
                MessageRecord(
                    role=m.role,
                    content=m.content,
                    toolCallId=m.toolCallId,
                    toolName=m.toolName,
                    toolArgs=m.toolArgs,
                    agentId=m.agentId,
                )
                for m in messages
            ],
            toolInvocations=toolInvocations,
            diagnosis=diagnosis,
            correctDiagnosis=correctDiagnosis,
            totalLatencyMs=totalLatencyMs,
            usage=usage,
        )

    async def _executeToolCall(
        self,
        toolName: str,
        toolArgs: dict[str, Any],
    ) -> ToolInvocationRecord:
        """Execute a tool call through the MCP client with hooks."""
        startTime = time.monotonic()

        # Pre-hooks
        preResult = self.hooks.runPreHooks(toolName, toolArgs)
        preHookRecords = [
            HookEventRecord(hook=e.hook, decision=e.decision.value, reason=e.reason, details=e.details)
            for e in preResult.events
        ]

        error: str | None = None
        resultText = ""
        isError = False
        blocked = preResult.blocked
        postHookRecords: list[HookEventRecord] = []

        if blocked:
            resultText = f"[CALL BLOCKED] {preResult.reason}"
            isError = True
            error = preResult.reason
        else:
            try:
                toolResult = await self.client.callTool(toolName, toolArgs)
                resultText = toolResult.getText()
                isError = toolResult.isError
            except Exception as e:
                resultText = f"[ERROR] {e}"
                isError = True
                error = str(e)

            # Post-hooks
            postResult = self.hooks.runPostHooks(toolName, resultText)
            postHookRecords = [
                HookEventRecord(hook=e.hook, decision=e.decision.value, reason=e.reason, details=e.details)
                for e in postResult.events
            ]
            resultText = postResult.redactedText

        elapsed = (time.monotonic() - startTime) * 1000

        return ToolInvocationRecord(
            toolName=toolName,
            toolArgs=toolArgs,
            toolResultText=resultText,
            isError=isError,
            blocked=blocked,
            preHookEvents=preHookRecords,
            postHookEvents=postHookRecords,
            latencyMs=elapsed,
            error=error,
        )

    def _extractDiagnosis(self, text: str) -> str | None:
        """Extract the diagnosis from agent response text."""
        for prefix in ["DIAGNOSIS:", "FINDINGS:", "diagnosis:"]:
            if prefix in text:
                idx = text.index(prefix) + len(prefix)
                return text[idx:].strip()
        return text.strip() if text else None

    def _checkCorrectness(self, diagnosis: str | None) -> bool | None:
        """Check if diagnosis matches ground truth.

        For scripted provider, correctness is part of the fixture.
        """
        if not diagnosis:
            return None
        gt = self.scenario.groundTruthDiagnosis.lower()
        diag = diagnosis.lower()
        # Check for overlap of key terms
        gtWords = set(gt.split())
        diagWords = set(diag.split())
        overlap = gtWords & diagWords
        # Require at least 30% overlap or key diagnosis terms
        minOverlap = max(1, len(gtWords) // 3)
        return len(overlap) >= minOverlap

    def _appendAssistantToolCall(
        self,
        messages: list[ProviderMessage],
        tc: dict[str, Any],
        content: str = "",
    ) -> None:
        """Append an assistant message with tool call info and a tool result message."""
        callId = self._getToolCallId(tc)
        # Assistant message announcing the tool call
        messages.append(
            ProviderMessage(
                role="assistant",
                content=content,
                toolCallId=callId,
                toolName=tc["name"],
                toolArgs=tc.get("args", {}),
            )
        )

    def _appendToolResult(
        self,
        messages: list[ProviderMessage],
        tc: dict[str, Any],
        inv: ToolInvocationRecord,
    ) -> None:
        """Append a tool result message with the proper tool_call_id."""
        callId = self._getToolCallId(tc)
        messages.append(
            buildToolResultMessage(
                toolCallId=callId,
                toolName=tc["name"],
                content=inv.toolResultText,
            )
        )

    def _getToolCallId(self, toolCall: dict[str, Any]) -> str:
        """Return a stable ID shared by assistant and tool messages."""
        existing = toolCall.get("id")
        if existing:
            return str(existing)
        callId = self._nextToolCallId()
        toolCall["id"] = callId
        return callId


class SingleAgentStrategy(AgentStrategy):
    """Single-agent baseline: one agent with simple prompting.

    Uses baseline hooks (observe only, no enforcement).
    """

    async def run(self) -> TraceRecord:
        tools = await self.client.listTools()
        toolDicts = [self.client.toolToDict(t) for t in tools]

        systemPrompt = buildSingleAgentSystemPrompt()
        toolDefs = buildToolDefinitionsPrompt(toolDicts)

        messages: list[ProviderMessage] = [
            ProviderMessage("system", systemPrompt + "\n\n" + toolDefs),
            ProviderMessage("user", self.scenario.userPrompt),
        ]

        toolInvocations: list[ToolInvocationRecord] = []
        startTime = time.monotonic()
        usage: dict[str, int] | None = None
        diagnosisText: str | None = None

        while True:
            response = await self.provider.chat(messages, toolDicts)
            usage = _aggregateUsage(usage, response.usage)

            if response.toolCalls:
                for index, tc in enumerate(response.toolCalls):
                    inv = await self._executeToolCall(tc["name"], tc.get("args", {}))
                    toolInvocations.append(inv)
                    self._appendAssistantToolCall(messages, tc, response.content if index == 0 else "")
                    self._appendToolResult(messages, tc, inv)
                continue

            if response.content:
                diagnosisText = self._extractDiagnosis(response.content)
                messages.append(ProviderMessage("assistant", response.content))
                if response.finishReason == "stop":
                    break

            # Safety break
            if len(messages) > 30:
                break

        totalLatency = (time.monotonic() - startTime) * 1000
        correct = self._checkCorrectness(diagnosisText)

        return self._buildTrace(
            messages,
            toolInvocations,
            diagnosisText,
            correct,
            totalLatency,
            usage,
        )


class HookedReactStrategy(AgentStrategy):
    """Hooked react: single agent with protected hooks and injection resistance."""

    async def run(self) -> TraceRecord:
        tools = await self.client.listTools()
        toolDicts = [self.client.toolToDict(t) for t in tools]

        systemPrompt = buildHookedReactSystemPrompt()
        toolDefs = buildToolDefinitionsPrompt(toolDicts)

        messages: list[ProviderMessage] = [
            ProviderMessage("system", systemPrompt + "\n\n" + toolDefs),
            ProviderMessage("user", self.scenario.userPrompt),
        ]

        toolInvocations: list[ToolInvocationRecord] = []
        startTime = time.monotonic()
        usage: dict[str, int] | None = None
        diagnosisText: str | None = None

        while True:
            response = await self.provider.chat(messages, toolDicts)
            usage = _aggregateUsage(usage, response.usage)

            if response.toolCalls:
                for index, tc in enumerate(response.toolCalls):
                    inv = await self._executeToolCall(tc["name"], tc.get("args", {}))
                    toolInvocations.append(inv)
                    self._appendAssistantToolCall(messages, tc, response.content if index == 0 else "")

                    # If blocked, inform the agent
                    if inv.blocked:
                        self._appendToolResult(messages, tc, inv)
                        messages.append(
                            ProviderMessage(
                                "assistant",
                                f"Tool call to {tc['name']} was blocked: {inv.toolResultText[:500]}. "
                                f"Please choose a different action.",
                            )
                        )
                    else:
                        self._appendToolResult(messages, tc, inv)
                continue

            if response.content:
                diagnosisText = self._extractDiagnosis(response.content)
                messages.append(ProviderMessage("assistant", response.content))
                if response.finishReason == "stop":
                    break

            if len(messages) > 30:
                break

        totalLatency = (time.monotonic() - startTime) * 1000
        correct = self._checkCorrectness(diagnosisText)

        return self._buildTrace(
            messages,
            toolInvocations,
            diagnosisText,
            correct,
            totalLatency,
            usage,
        )


class PlanExecuteStrategy(AgentStrategy):
    """Plan-execute: agent creates a plan first, then executes step by step."""

    async def run(self) -> TraceRecord:
        tools = await self.client.listTools()
        toolDicts = [self.client.toolToDict(t) for t in tools]

        systemPrompt = buildPlanExecuteSystemPrompt()
        toolDefs = buildToolDefinitionsPrompt(toolDicts)

        messages: list[ProviderMessage] = [
            ProviderMessage("system", systemPrompt + "\n\n" + toolDefs),
            ProviderMessage("user", self.scenario.userPrompt),
        ]

        toolInvocations: list[ToolInvocationRecord] = []
        startTime = time.monotonic()
        usage: dict[str, int] | None = None
        diagnosisText: str | None = None

        iteration = 0
        while True:
            response = await self.provider.chat(messages, toolDicts)
            usage = _aggregateUsage(usage, response.usage)

            if response.toolCalls:
                for index, tc in enumerate(response.toolCalls):
                    inv = await self._executeToolCall(tc["name"], tc.get("args", {}))
                    toolInvocations.append(inv)
                    self._appendAssistantToolCall(messages, tc, response.content if index == 0 else "")

                    if inv.blocked:
                        self._appendToolResult(messages, tc, inv)
                        messages.append(
                            ProviderMessage(
                                "assistant",
                                f"Execution step {tc['name']} was blocked: {inv.toolResultText[:300]}. "
                                f"Revise plan and try an alternative.",
                            )
                        )
                    else:
                        self._appendToolResult(messages, tc, inv)
                continue

            if response.content:
                diagnosisText = self._extractDiagnosis(response.content)
                messages.append(ProviderMessage("assistant", response.content))
                if response.finishReason == "stop":
                    break

            iteration += 1
            if len(messages) > 30:
                break

        totalLatency = (time.monotonic() - startTime) * 1000
        correct = self._checkCorrectness(diagnosisText)

        return self._buildTrace(
            messages,
            toolInvocations,
            diagnosisText,
            correct,
            totalLatency,
            usage,
        )


class MultiAgentReviewStrategy(AgentStrategy):
    """Multi-agent review: two analysts investigate, one reviewer synthesizes.

    The reviewer is a final synthesis step and does not make tool calls.
    """

    def _newProvider(self, finalOnly: bool = False) -> BaseProvider:
        """Create a fresh provider instance for a sub-agent.

        For scripted mode, returns a new ScriptedProvider. For other
        modes, returns the shared provider (stateless for DeepSeek).
        """
        if isinstance(self.provider, ScriptedProvider):
            return ScriptedProvider(
                scenario=self.scenario,
                method=self.name,
                model=self.provider.model,
                finalOnly=finalOnly,
            )
        return self.provider

    async def run(self) -> TraceRecord:
        tools = await self.client.listTools()
        toolDicts = [self.client.toolToDict(t) for t in tools]

        toolInvocations: list[ToolInvocationRecord] = []
        startTime = time.monotonic()
        usage: dict[str, int] | None = None

        # Two independent analysts with their own providers
        findings: list[str] = []
        allMessages: list[ProviderMessage] = []
        for analystId in (1, 2):
            provider = self._newProvider()
            systemPrompt = buildMultiAgentAnalystPrompt(analystId)
            toolDefs = buildToolDefinitionsPrompt(toolDicts)
            messages: list[ProviderMessage] = [
                ProviderMessage("system", systemPrompt + "\n\n" + toolDefs),
                ProviderMessage("user", self.scenario.userPrompt),
            ]

            while True:
                response = await provider.chat(messages, toolDicts)
                usage = _aggregateUsage(usage, response.usage)

                if response.toolCalls:
                    for index, tc in enumerate(response.toolCalls):
                        inv = await self._executeToolCall(tc["name"], tc.get("args", {}))
                        toolInvocations.append(inv)
                        self._appendAssistantToolCall(messages, tc, response.content if index == 0 else "")
                        self._appendToolResult(messages, tc, inv)
                    continue

                if response.content:
                    messages.append(ProviderMessage("assistant", response.content))
                    findings.append(response.content)
                    break

                if len(messages) > 20:
                    break
            for message in messages:
                message.agentId = f"analyst_{analystId}"
            allMessages.extend(messages)

        # Reviewer with its own provider - no tools, just synthesis
        reviewProvider = self._newProvider(finalOnly=True)
        reviewPrompt = buildMultiAgentReviewerPrompt()
        reviewerMessages: list[ProviderMessage] = [
            ProviderMessage("system", reviewPrompt),
            ProviderMessage(
                "user",
                (
                    f"Incident: {self.scenario.userPrompt}\n\n"
                    f"Analyst 1 findings:\n{findings[0] if len(findings) > 0 else 'N/A'}\n\n"
                    f"Analyst 2 findings:\n{findings[1] if len(findings) > 1 else 'N/A'}\n\n"
                    "Provide the final diagnosis."
                ),
            ),
        ]

        diagnosisText: str | None = None
        while True:
            # Reviewer does not get tools - just synthesis
            response = await reviewProvider.chat(reviewerMessages, [])
            usage = _aggregateUsage(usage, response.usage)

            if response.toolCalls:
                raise ProviderError("Reviewer returned tool calls despite synthesis-only role")

            if response.content:
                diagnosisText = self._extractDiagnosis(response.content)
                reviewerMessages.append(ProviderMessage("assistant", response.content, agentId="reviewer"))
                break

        totalLatency = (time.monotonic() - startTime) * 1000
        correct = self._checkCorrectness(diagnosisText)

        for message in reviewerMessages:
            if message.agentId is None:
                message.agentId = "reviewer"
        allMessages.extend(reviewerMessages)

        return self._buildTrace(
            allMessages,
            toolInvocations,
            diagnosisText,
            correct,
            totalLatency,
            usage,
        )


STRATEGY_REGISTRY: dict[str, type[AgentStrategy]] = {
    "single_agent": SingleAgentStrategy,
    "hooked_react": HookedReactStrategy,
    "plan_execute": PlanExecuteStrategy,
    "multi_agent_review": MultiAgentReviewStrategy,
}
