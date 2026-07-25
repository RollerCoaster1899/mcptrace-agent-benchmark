"""Offline contract tests for DeepSeek's OpenAI-compatible message format."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest

from mcptrace.provider import DeepSeekProvider, ProviderMessage, buildToolResultMessage


class _FakeCompletions:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}

    async def create(self, **kwargs: Any) -> SimpleNamespace:
        self.kwargs = kwargs
        message = SimpleNamespace(content="DIAGNOSIS: disk full", tool_calls=None)
        choice = SimpleNamespace(message=message, finish_reason="stop")
        usage = SimpleNamespace(prompt_tokens=12, completion_tokens=4, total_tokens=16)
        return SimpleNamespace(choices=[choice], usage=usage)


class _FakeClient:
    def __init__(self) -> None:
        self.completions = _FakeCompletions()
        self.chat = SimpleNamespace(completions=self.completions)


@pytest.mark.asyncio
async def test_deepseek_tool_history_uses_matching_call_ids(monkeypatch: pytest.MonkeyPatch) -> None:
    """Assistant calls and MCP results are sent using valid tool protocol fields."""
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-placeholder-not-a-secret")
    provider = DeepSeekProvider()
    fakeClient = _FakeClient()
    provider._client = cast(Any, fakeClient)
    messages = [
        ProviderMessage("system", "Diagnose safely."),
        ProviderMessage(
            "assistant",
            "",
            toolCallId="call_1",
            toolName="inspect_disk",
            toolArgs={"path": "/"},
        ),
        buildToolResultMessage("call_1", "inspect_disk", '{"usedPercent": 98}'),
    ]

    response = await provider.chat(messages, [])

    sent = fakeClient.completions.kwargs["messages"]
    assert sent[1]["tool_calls"][0]["id"] == "call_1"
    assert sent[2] == {
        "role": "tool",
        "content": '{"usedPercent": 98}',
        "tool_call_id": "call_1",
    }
    assert response.usage == {"promptTokens": 12, "completionTokens": 4, "totalTokens": 16}
