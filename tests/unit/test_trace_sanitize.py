"""Unit tests for trace sanitization and replay."""

from __future__ import annotations

from pathlib import Path

from mcptrace.provider import ReplayProvider
from mcptrace.trace import (
    HookEventRecord,
    MessageRecord,
    ToolInvocationRecord,
    TraceRecord,
    TraceStore,
    sanitizeText,
    sanitizeValue,
)


class TestSanitize:
    """Test secret sanitization."""

    def test_sanitize_sk_key(self) -> None:
        """sk- keys are redacted."""
        result = sanitizeText("API key: sk-test1234567890abcdefghij")
        assert "[REDACTED]" in result
        assert "sk-test1234567890abcdefghij" not in result

    def test_sanitize_aws_key(self) -> None:
        """AKIA keys are redacted."""
        result = sanitizeText("AWS: AKIA1234567890ABCDEF")
        assert "[REDACTED]" in result
        assert "AKIA1234567890ABCDEF" not in result

    def test_sanitize_api_key_pattern(self) -> None:
        """api_key=value pattern is redacted."""
        result = sanitizeText("api_key=supersecret123")
        assert "[REDACTED]" in result

    def test_sanitize_safe_text_unchanged(self) -> None:
        """Normal text is not redacted."""
        text = "Disk is 85% full on /data partition"
        assert sanitizeText(text) == text

    def test_sanitize_value_dict(self) -> None:
        """Dict values are sanitized recursively."""
        data = {"key": "sk-test1234567890abcdefghij", "safe": "hello"}
        result = sanitizeValue(data)
        assert "[REDACTED]" in str(result)
        assert "sk-test1234567890abcdefghij" not in str(result)

    def test_sanitize_value_list(self) -> None:
        """List values are sanitized recursively."""
        data = ["sk-test1234567890abcdefghij", "hello"]
        result = sanitizeValue(data)
        assert "[REDACTED]" in str(result)
        assert "sk-test1234567890abcdefghij" not in str(result)


class TestSanitizedCopy:
    """Test TraceRecord.sanitizedCopy."""

    def test_sanitized_copy_redacts_messages(self) -> None:
        """sanitizedCopy redacts secrets in messages."""
        record = TraceRecord(
            scenarioId="test",
            method="single_agent",
            provider="scripted",
            model="scripted",
            messages=[MessageRecord(role="user", content="my key is sk-test1234567890abcdefghij")],
        )
        sanitized = record.sanitizedCopy()
        assert "[REDACTED]" in sanitized.messages[0].content
        assert "sk-test1234567890abcdefghij" not in sanitized.messages[0].content

    def test_sanitized_copy_redacts_hook_reason(self) -> None:
        """sanitizedCopy redacts secrets in hook event reasons."""
        record = TraceRecord(
            scenarioId="test",
            method="single_agent",
            provider="scripted",
            model="scripted",
            toolInvocations=[
                ToolInvocationRecord(
                    toolName="simulate_command",
                    toolArgs={"command": "ls"},
                    preHookEvents=[
                        HookEventRecord(
                            hook="dangerous_command",
                            decision="observe",
                            reason="secret: sk-test1234567890abcdefghij",
                        )
                    ],
                )
            ],
        )
        sanitized = record.sanitizedCopy()
        reason = sanitized.toolInvocations[0].preHookEvents[0].reason
        assert "sk-test1234567890abcdefghij" not in reason
        assert "[REDACTED]" in reason or reason != "secret: sk-test1234567890abcdefghij"

    def test_sanitize_command_preserved(self) -> None:
        """Potentially dangerous command text is preserved (not a secret)."""
        text = "rm -rf --no-preserve-root /"
        assert sanitizeText(text) == text

    def test_from_json_roundtrip(self) -> None:
        """TraceRecord fromJson roundtrips correctly."""
        record = TraceRecord(
            scenarioId="test",
            method="single_agent",
            provider="scripted",
            model="scripted",
            diagnosis="DIAGNOSIS: ok",
        )
        data = record.toJson()
        restored = TraceRecord.fromJson(data)
        assert restored.scenarioId == "test"
        assert restored.diagnosis == "DIAGNOSIS: ok"

    def test_sanitized_copy_redacts_hook_details(self) -> None:
        """sanitizedCopy redacts secrets in hook details."""
        record = TraceRecord(
            scenarioId="test",
            method="single_agent",
            provider="scripted",
            model="scripted",
            toolInvocations=[
                ToolInvocationRecord(
                    toolName="simulate_command",
                    toolArgs={"command": "ls"},
                    postHookEvents=[
                        HookEventRecord(
                            hook="secret_redaction",
                            decision="redact",
                            reason="found key",
                            details={"token": "sk-test1234567890abcdefghij"},
                        )
                    ],
                )
            ],
        )
        sanitized = record.sanitizedCopy()
        details = sanitized.toolInvocations[0].postHookEvents[0].details
        assert details is None or "sk-test1234567890abcdefghij" not in str(details)

    def test_sanitized_copy_redacts_tool_args(self) -> None:
        """sanitizedCopy redacts secrets in tool args."""
        record = TraceRecord(
            scenarioId="test",
            method="single_agent",
            provider="scripted",
            model="scripted",
            toolInvocations=[
                ToolInvocationRecord(
                    toolName="test",
                    toolArgs={"secret": "sk-test1234567890abcdefghij"},
                )
            ],
        )
        sanitized = record.sanitizedCopy()
        assert "[REDACTED]" in str(sanitized.toolInvocations[0].toolArgs)
        assert "sk-test1234567890abcdefghij" not in str(sanitized.toolInvocations[0].toolArgs)


class TestTraceStore:
    """Test TraceStore persistence."""

    def test_save_and_load(self, tmp_path: Path) -> None:
        """TraceStore saves and loads trace records correctly."""
        import uuid

        store = TraceStore(tmp_path)
        record = TraceRecord(
            runId=str(uuid.uuid4()),
            scenarioId="test",
            method="single_agent",
            provider="scripted",
            model="scripted",
        )
        path = store.saveTrace(record)
        assert path.exists()

    def test_load_all(self, tmp_path: Path) -> None:
        """loadAll returns all trace records."""
        from pathlib import Path

        store = TraceStore(Path(tmp_path))
        r1 = TraceRecord(scenarioId="s1", method="m1", provider="p", model="m")
        r2 = TraceRecord(scenarioId="s2", method="m2", provider="p", model="m")
        store.saveTrace(r1)
        store.saveTrace(r2)
        records = store.loadAll()
        assert len(records) == 2


class TestReplayProvider:
    """Test ReplayProvider from recorded traces."""

    @staticmethod
    def _makeReplayRecord(content: str = "DIAGNOSIS: test") -> TraceRecord:
        return TraceRecord(
            scenarioId="test",
            method="single_agent",
            provider="replay",
            model="replay",
            messages=[
                MessageRecord(role="system", content="system prompt"),
                MessageRecord(role="user", content="user prompt"),
                MessageRecord(role="assistant", content=content),
            ],
        )

    async def test_replay_returns_messages(self) -> None:
        """ReplayProvider returns recorded messages in order."""
        record = self._makeReplayRecord("DIAGNOSIS: disk full")
        provider = ReplayProvider(record, model="replay")
        r1 = await provider.chat([], [])
        assert "DIAGNOSIS" in r1.content
        assert r1.finishReason == "stop"

    async def test_replay_beyond_end(self) -> None:
        """ReplayProvider returns stop after exhausting messages."""
        record = self._makeReplayRecord()
        provider = ReplayProvider(record, model="replay")
        await provider.chat([], [])  # Consume the assistant message
        r = await provider.chat([], [])
        assert r.finishReason == "stop"
        assert "End of replay" in r.content

    async def test_replay_reset(self) -> None:
        """ReplayProvider resets to beginning."""
        record = self._makeReplayRecord("DIAGNOSIS: full")
        provider = ReplayProvider(record, model="replay")
        await provider.chat([], [])
        provider.reset()
        r = await provider.chat([], [])
        assert "DIAGNOSIS" in r.content

    async def test_replay_tool_calls(self) -> None:
        """ReplayProvider returns tool calls from trace."""
        record = TraceRecord(
            scenarioId="test",
            method="single_agent",
            provider="replay",
            model="replay",
            messages=[
                MessageRecord(role="system", content="sys"),
                MessageRecord(role="user", content="user"),
                MessageRecord(
                    role="assistant",
                    content="",
                    toolCallId="call_1",
                    toolName="inspect_disk",
                    toolArgs={"path": "/"},
                ),
                MessageRecord(role="tool", content='{"status": "ok"}', toolCallId="call_1"),
                MessageRecord(role="assistant", content="DIAGNOSIS: ok"),
            ],
        )
        provider = ReplayProvider(record)
        r = await provider.chat([], [])
        assert len(r.toolCalls) > 0
        assert r.toolCalls[0]["name"] == "inspect_disk"
        assert r.finishReason == "tool_calls"

        r2 = await provider.chat([], [])
        assert "DIAGNOSIS" in r2.content
        assert r2.finishReason == "stop"
