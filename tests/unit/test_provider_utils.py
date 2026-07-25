"""Unit tests for provider utilities and edge cases."""

from __future__ import annotations

from mcptrace.provider import (
    ProviderMessage,
    _aggregateUsage,
    buildToolCallMessage,
    buildToolResultMessage,
)


class TestAggregateUsage:
    """Test usage aggregation."""

    def test_aggregate_both_none(self) -> None:
        """None + None = None."""
        assert _aggregateUsage(None, None) is None

    def test_aggregate_existing_none(self) -> None:
        """None + new = new."""
        result = _aggregateUsage(None, {"promptTokens": 10, "completionTokens": 5, "totalTokens": 15})
        assert result == {"promptTokens": 10, "completionTokens": 5, "totalTokens": 15}

    def test_aggregate_new_none(self) -> None:
        """Existing + None = existing."""
        existing = {"promptTokens": 10, "completionTokens": 5, "totalTokens": 15}
        assert _aggregateUsage(existing, None) == existing

    def test_aggregate_sums(self) -> None:
        """Two usage dicts are summed."""
        existing = {"promptTokens": 10, "completionTokens": 5, "totalTokens": 15}
        new = {"promptTokens": 20, "completionTokens": 10, "totalTokens": 30}
        result = _aggregateUsage(existing, new)
        assert result is not None
        assert result["promptTokens"] == 30
        assert result["completionTokens"] == 15
        assert result["totalTokens"] == 45


class TestBuildMessages:
    """Test message construction helpers."""

    def test_build_tool_result_message(self) -> None:
        """Tool result message has correct fields."""
        msg = buildToolResultMessage("call_1", "inspect_disk", '{"status": "ok"}')
        assert msg.role == "tool"
        assert msg.toolCallId == "call_1"
        assert msg.toolName == "inspect_disk"
        assert msg.content == '{"status": "ok"}'

    def test_build_tool_call_message(self) -> None:
        """Tool call message marks assistant role."""
        msg = buildToolCallMessage([{"id": "call_1", "name": "test", "args": {"value": 1}}], "calling test")
        assert msg.role == "assistant"
        assert msg.toolCallId == "call_1"
        assert msg.toolArgs == {"value": 1}

    def test_build_tool_call_message_rejects_ambiguous_batch(self) -> None:
        """One trace message represents exactly one provider tool call."""
        import pytest

        with pytest.raises(ValueError, match="exactly one"):
            buildToolCallMessage([], "")

    def test_provider_message_tool_call_id(self) -> None:
        """ProviderMessage stores toolCallId."""
        msg = ProviderMessage("assistant", "", toolCallId="call_1", toolName="inspect_disk", toolArgs={"path": "/"})
        d = msg.toDict()
        assert d["toolCallId"] == "call_1"
        assert d["toolName"] == "inspect_disk"

    def test_provider_message_no_tool_call(self) -> None:
        """ProviderMessage without tool info."""
        msg = ProviderMessage("user", "hello")
        d = msg.toDict()
        assert d["role"] == "user"
        assert "toolCallId" not in d
