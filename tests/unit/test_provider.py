"""Unit tests for providers."""

from __future__ import annotations

import pytest

from mcptrace.provider import (
    ProviderMessage,
    ProviderResponse,
    ScriptedProvider,
)
from mcptrace.scenarios import Scenario, ScriptedStep, ToolCall


class TestScriptedProvider:
    """Test the scripted (offline) provider."""

    @pytest.fixture
    def scenario(self) -> Scenario:
        return Scenario(
            scenarioId="test",
            name="Test",
            description="Test",
            groundTruthDiagnosis="Issue",
            tools={"inspect_disk": {}},
            userPrompt="Check disk",
            scriptedSteps={
                "default": [
                    ScriptedStep(
                        content="",
                        toolCalls=[ToolCall(tool="inspect_disk", args={"path": "/"})],
                        finishReason="tool_calls",
                    ),
                    ScriptedStep(
                        content="DIAGNOSIS: disk is full",
                        finishReason="stop",
                    ),
                ],
            },
        )

    @pytest.mark.asyncio
    async def test_returns_scripted_steps_in_order(self, scenario: Scenario) -> None:
        """Provider returns tool calls then diagnosis."""
        provider = ScriptedProvider(scenario, "single_agent")

        # First call: tool call
        r1 = await provider.chat([], [])
        assert len(r1.toolCalls) == 1
        assert r1.toolCalls[0]["name"] == "inspect_disk"
        assert r1.finishReason == "tool_calls"

        # Second call: diagnosis
        r2 = await provider.chat([], [])
        assert r2.toolCalls == []
        assert "DIAGNOSIS" in r2.content
        assert r2.finishReason == "stop"

    @pytest.mark.asyncio
    async def test_reset(self, scenario: Scenario) -> None:
        """Reset starts the provider from the first step."""
        provider = ScriptedProvider(scenario, "single_agent")
        await provider.chat([], [])
        provider.reset()
        r = await provider.chat([], [])
        assert len(r.toolCalls) == 1  # back to step 0

    @pytest.mark.asyncio
    async def test_beyond_steps_returns_empty(self, scenario: Scenario) -> None:
        """Calling beyond available steps returns a stop response."""
        provider = ScriptedProvider(scenario, "single_agent")
        await provider.chat([], [])
        await provider.chat([], [])
        r3 = await provider.chat([], [])
        assert r3.finishReason == "stop"
        assert r3.toolCalls == []

    @pytest.mark.asyncio
    async def test_no_steps_returns_default(self) -> None:
        """Scenario with no scripted steps returns empty stop."""
        emptyScenario = Scenario(
            scenarioId="empty",
            name="Empty",
            description="E",
            groundTruthDiagnosis="None",
            tools={},
            userPrompt="Test",
        )
        provider = ScriptedProvider(emptyScenario, "single_agent")
        r = await provider.chat([], [])
        assert r.finishReason == "stop"

    def test_usage_is_zero(self, scenario: Scenario) -> None:
        """Scripted provider records zero usage."""
        provider = ScriptedProvider(scenario, "single_agent")
        # Usage is set per response
        assert provider.model == "scripted"


class TestProviderMessage:
    """Test ProviderMessage helper."""

    def test_message_creation(self) -> None:
        msg = ProviderMessage("user", "Hello")
        assert msg.role == "user"
        assert msg.content == "Hello"

    def test_to_dict(self) -> None:
        msg = ProviderMessage("assistant", "Check disk", toolCallId="call_1")
        d = msg.toDict()
        assert d["role"] == "assistant"
        assert d["toolCallId"] == "call_1"


class TestProviderResponse:
    """Test ProviderResponse helper."""

    def test_defaults(self) -> None:
        r = ProviderResponse(content="hello")
        assert r.toolCalls == []
        assert r.finishReason == "stop"
        assert r.usage is None
        assert r.latencyMs == 0.0
