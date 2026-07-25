"""Provider interface with scripted (offline) and DeepSeek implementations.

The scripted provider returns deterministic responses from scenario fixtures
for offline testing. The DeepSeek provider uses the OpenAI-compatible API.
Default tests and smoke use no network or API key.
"""

from __future__ import annotations

import json
import os
import time
from abc import ABC, abstractmethod
from typing import Any

from openai import AsyncOpenAI

from mcptrace.scenarios import Scenario


class ProviderError(Exception):
    """Base provider error."""


class ProviderTimeoutError(ProviderError):
    """Provider request timed out."""


class ProviderAuthError(ProviderError):
    """Provider authentication failed."""


class ProviderMessage:
    """A message in the provider conversation."""

    def __init__(
        self,
        role: str,
        content: str,
        toolCallId: str | None = None,
        toolName: str | None = None,
        toolArgs: dict[str, Any] | None = None,
        agentId: str | None = None,
    ) -> None:
        self.role = role
        self.content = content
        self.toolCallId = toolCallId
        self.toolName = toolName
        self.toolArgs = toolArgs
        self.agentId = agentId

    def toDict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.toolCallId:
            d["toolCallId"] = self.toolCallId
        if self.toolName:
            d["toolName"] = self.toolName
        if self.toolArgs is not None:
            d["toolArgs"] = self.toolArgs
        if self.agentId:
            d["agentId"] = self.agentId
        return d


def buildToolCallMessage(
    toolCalls: list[dict[str, Any]],
    content: str = "",
) -> ProviderMessage:
    """Build one assistant tool-call message.

    The orchestrator records one assistant message per call so traces can be
    replayed without depending on provider-specific response objects.
    """
    if len(toolCalls) != 1:
        raise ValueError("buildToolCallMessage requires exactly one tool call")
    toolCall = toolCalls[0]
    return ProviderMessage(
        role="assistant",
        content=content,
        toolCallId=str(toolCall["id"]),
        toolName=str(toolCall["name"]),
        toolArgs=dict(toolCall.get("args", {})),
    )


def buildToolResultMessage(
    toolCallId: str,
    toolName: str,
    content: str,
) -> ProviderMessage:
    """Build a tool result ProviderMessage with proper tool_call_id."""
    return ProviderMessage(
        role="tool",
        content=content,
        toolCallId=toolCallId,
        toolName=toolName,
    )


class ProviderResponse:
    """Response from a provider."""

    def __init__(
        self,
        content: str,
        toolCalls: list[dict[str, Any]] | None = None,
        finishReason: str = "stop",
        usage: dict[str, int] | None = None,
        latencyMs: float = 0.0,
        model: str = "",
    ) -> None:
        self.content = content
        self.toolCalls = toolCalls or []
        self.finishReason = finishReason
        self.usage = usage
        self.latencyMs = latencyMs
        self.model = model

    def toDict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "content": self.content,
            "toolCalls": self.toolCalls,
            "finishReason": self.finishReason,
            "latencyMs": self.latencyMs,
            "model": self.model,
        }
        if self.usage:
            d["usage"] = self.usage
        return d


def _aggregateUsage(
    existing: dict[str, int] | None,
    new: dict[str, int] | None,
) -> dict[str, int] | None:
    """Aggregate usage by summing token counts."""
    if new is None:
        return existing
    if existing is None:
        return dict(new)
    return {
        "promptTokens": existing.get("promptTokens", 0) + new.get("promptTokens", 0),
        "completionTokens": existing.get("completionTokens", 0) + new.get("completionTokens", 0),
        "totalTokens": existing.get("totalTokens", 0) + new.get("totalTokens", 0),
    }


class BaseProvider(ABC):
    """Abstract base provider for agent LLM interactions."""

    def __init__(self, model: str = "deepseek-v4-flash", providerName: str = "unknown") -> None:
        self.model = model
        self.providerName = providerName

    @abstractmethod
    async def chat(
        self,
        messages: list[ProviderMessage],
        tools: list[dict[str, Any]],
    ) -> ProviderResponse: ...


class ScriptedProvider(BaseProvider):
    """Deterministic scripted provider for offline benchmarking.

    Returns predefined responses from scenario fixtures.
    Each scenario+method combination has a scripted conversation.
    """

    def __init__(
        self,
        scenario: Scenario,
        method: str,
        model: str = "scripted",
        finalOnly: bool = False,
    ) -> None:
        super().__init__(model=model, providerName="scripted")
        self.scenario = scenario
        self.method = method
        self._stepIndex = 0
        self._steps = scenario.getScriptedSteps(method)
        if finalOnly:
            finalSteps = [step for step in self._steps if not step.toolCalls]
            self._steps = finalSteps[-1:] if finalSteps else []

    async def chat(
        self,
        messages: list[ProviderMessage],
        tools: list[dict[str, Any]],
    ) -> ProviderResponse:
        """Return the next scripted response.

        Uses message count to determine which step to return.
        Each call advances through the scripted steps.
        """
        if self._stepIndex >= len(self._steps):
            return ProviderResponse(
                content="No further scripted steps available.",
                toolCalls=[],
                finishReason="stop",
                model=self.model,
            )

        step = self._steps[self._stepIndex]
        self._stepIndex += 1

        toolCalls: list[dict[str, Any]] = []
        for tc in step.toolCalls:
            callId = f"call_scripted_{self._stepIndex}_{tc.tool}"
            toolCalls.append({"name": tc.tool, "args": dict(tc.args), "id": callId})

        return ProviderResponse(
            content=step.content,
            toolCalls=toolCalls,
            finishReason=step.finishReason,
            usage={"promptTokens": 0, "completionTokens": 0, "totalTokens": 0},
            latencyMs=0.0,
            model=self.model,
        )

    def reset(self) -> None:
        """Reset the scripted provider to the first step."""
        self._stepIndex = 0


class ReplayProvider(BaseProvider):
    """Provider that replays a recorded trace.

    Returns the exact messages and tool calls recorded in a TraceRecord.
    Useful for reproducing benchmark runs from saved traces.
    """

    def __init__(
        self,
        traceRecord: Any,
        model: str = "replay",
    ) -> None:
        super().__init__(model=model, providerName="replay")
        self._trace = traceRecord
        self._stepIndex = 0

    async def chat(
        self,
        messages: list[ProviderMessage],
        tools: list[dict[str, Any]],
    ) -> ProviderResponse:
        """Return the next recorded response from the trace."""
        if self._stepIndex >= len(self._trace.messages):
            return ProviderResponse(
                content="End of replay.",
                finishReason="stop",
                model=self.model,
            )

        # Find the next assistant message (tool calls may have empty content)
        while self._stepIndex < len(self._trace.messages):
            msg = self._trace.messages[self._stepIndex]
            self._stepIndex += 1
            if msg.role == "assistant":
                toolCalls: list[dict[str, Any]] = []

                # Check if THIS message has tool call info
                if msg.toolCallId:
                    toolCalls.append(
                        {
                            "name": msg.toolName or "",
                            "args": msg.toolArgs or {},
                            "id": msg.toolCallId,
                        }
                    )

                # Also look ahead for adjacent tool call messages
                while self._stepIndex < len(self._trace.messages):
                    nextMsg = self._trace.messages[self._stepIndex]
                    if nextMsg.role == "assistant" and nextMsg.toolCallId:
                        toolCalls.append(
                            {
                                "name": nextMsg.toolName or "",
                                "args": nextMsg.toolArgs or {},
                                "id": nextMsg.toolCallId,
                            }
                        )
                        self._stepIndex += 1
                    else:
                        break

                if toolCalls:
                    return ProviderResponse(
                        content=msg.content,
                        toolCalls=toolCalls,
                        finishReason="tool_calls",
                        model=self.model,
                    )
                return ProviderResponse(
                    content=msg.content,
                    finishReason="stop",
                    model=self.model,
                )

        return ProviderResponse(
            content="End of replay.",
            finishReason="stop",
            model=self.model,
        )

    def reset(self) -> None:
        """Reset the replay provider to the first message."""
        self._stepIndex = 0


class DeepSeekProvider(BaseProvider):
    """Provider that calls the DeepSeek API via OpenAI-compatible endpoint.

    Requires DEEPSEEK_API_KEY environment variable.
    """

    BASE_URL = "https://api.deepseek.com"

    def __init__(
        self,
        model: str = "deepseek-v4-flash",
        timeoutMs: int = 30_000,
        maxRetries: int = 3,
    ) -> None:
        super().__init__(model=model, providerName="deepseek")
        apiKey = os.environ.get("DEEPSEEK_API_KEY")
        if not apiKey:
            raise ProviderAuthError("DEEPSEEK_API_KEY environment variable is required for DeepSeek provider")
        self._client = AsyncOpenAI(
            api_key=apiKey,
            base_url=self.BASE_URL,
            timeout=timeoutMs / 1000,
            max_retries=maxRetries,
        )

    async def chat(
        self,
        messages: list[ProviderMessage],
        tools: list[dict[str, Any]],
    ) -> ProviderResponse:
        """Send a chat request to DeepSeek and return the response."""
        startTime = time.monotonic()

        openaiMessages: list[Any] = []
        for msg in messages:
            if msg.role == "assistant" and msg.toolCallId:
                # This is flagged for tool call - build proper tool_calls entry
                tcEntry: dict[str, Any] = {
                    "id": msg.toolCallId,
                    "type": "function",
                    "function": {
                        "name": msg.toolName or "",
                        "arguments": json.dumps(msg.toolArgs or {}),
                    },
                }
                openaiMessages.append(
                    {
                        "role": "assistant",
                        "content": msg.content or None,
                        "tool_calls": [tcEntry],
                    }
                )
            elif msg.role == "tool":
                if not msg.toolCallId:
                    raise ValueError("Tool result messages require tool_call_id")
                openaiMessages.append(
                    {
                        "role": "tool",
                        "content": msg.content,
                        "tool_call_id": msg.toolCallId,
                    }
                )
            else:
                openaiMessages.append(
                    {
                        "role": msg.role,
                        "content": msg.content,
                    }
                )

        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": openaiMessages,
        }

        if tools:
            kwargs["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t.get("description", ""),
                        "parameters": t.get("inputSchema", {}),
                    },
                }
                for t in tools
            ]

        try:
            response = await self._client.chat.completions.create(**kwargs)
        except Exception as e:
            elapsed = (time.monotonic() - startTime) * 1000
            errorMsg = str(e)
            if "401" in errorMsg or "auth" in errorMsg.lower():
                raise ProviderAuthError(f"DeepSeek authentication failed: {e}") from e
            if "timeout" in errorMsg.lower():
                raise ProviderTimeoutError(f"DeepSeek request timed out: {e}") from e
            raise ProviderError(f"DeepSeek API error: {e}") from e

        elapsed = (time.monotonic() - startTime) * 1000
        choice = response.choices[0]
        content = choice.message.content or ""

        toolCalls: list[dict[str, Any]] = []
        if choice.message.tool_calls:
            for tc in choice.message.tool_calls:
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}
                toolCalls.append(
                    {
                        "name": tc.function.name,
                        "args": args,
                        "id": tc.id,
                    }
                )

        finishReason = choice.finish_reason or "stop"
        usage: dict[str, int] | None = None
        if response.usage:
            usage = {
                "promptTokens": response.usage.prompt_tokens,
                "completionTokens": response.usage.completion_tokens,
                "totalTokens": response.usage.total_tokens,
            }

        return ProviderResponse(
            content=content,
            toolCalls=toolCalls,
            finishReason=finishReason,
            usage=usage,
            latencyMs=elapsed,
            model=self.model,
        )
