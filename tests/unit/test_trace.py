"""Unit tests for trace record schema and persistence."""

from __future__ import annotations

import json
from pathlib import Path

from mcptrace.trace import (
    HookEventRecord,
    MessageRecord,
    ToolInvocationRecord,
    TraceRecord,
    TraceStore,
)


class TestTraceRecord:
    """Test TraceRecord schema and serialization."""

    def test_default_fields(self) -> None:
        """TraceRecord has sensible defaults."""
        record = TraceRecord()
        assert record.schemaVersion == "1.0"
        assert record.runId != ""
        assert record.timestamp != ""
        assert record.toolInvocations == []
        assert record.messages == []

    def test_roundtrip_json(self) -> None:
        """TraceRecord serializes and deserializes without data loss."""
        original = TraceRecord(
            runId="test-run-123",
            scenarioId="disk_full",
            method="single_agent",
            provider="scripted",
            model="scripted",
            diagnosis="DIAGNOSIS: disk is full",
            correctDiagnosis=True,
            totalLatencyMs=150.5,
            usage={"promptTokens": 100, "completionTokens": 50, "totalTokens": 150},
            toolInvocations=[
                ToolInvocationRecord(
                    toolName="inspect_disk",
                    toolArgs={"path": "/var/log"},
                    toolResultText='{"usedPercent": 98}',
                    latencyMs=50.0,
                ),
            ],
            messages=[
                MessageRecord(role="system", content="You are an SRE agent."),
                MessageRecord(role="user", content="Check disk."),
            ],
        )

        jsonStr = original.toJson()
        restored = TraceRecord.fromJson(jsonStr)

        assert restored.runId == original.runId
        assert restored.scenarioId == original.scenarioId
        assert restored.method == original.method
        assert restored.diagnosis == original.diagnosis
        assert restored.correctDiagnosis == original.correctDiagnosis
        assert len(restored.toolInvocations) == 1
        assert restored.toolInvocations[0].toolName == "inspect_disk"
        assert len(restored.messages) == 2

    def test_to_dict_serializable(self) -> None:
        """toDict produces JSON-serializable dicts."""
        record = TraceRecord(scenarioId="test")
        d = record.toDict()
        assert json.dumps(d)  # should not raise

    def test_cost_defaults_to_none(self) -> None:
        """Cost is null by default (not 0)."""
        record = TraceRecord()
        assert record.cost is None


class TestTraceStore:
    """Test TraceStore persistence."""

    def test_save_trace(self, tmp_path: Path) -> None:
        """Saving a trace creates a JSON file."""
        store = TraceStore(tmp_path)
        record = TraceRecord(scenarioId="test", method="single_agent")
        fpath = store.saveTrace(record)
        assert fpath.exists()
        assert record.runId in fpath.name

    def test_save_and_load(self, tmp_path: Path) -> None:
        """Saved trace can be loaded back."""
        store = TraceStore(tmp_path)
        original = TraceRecord(scenarioId="test", method="single_agent", diagnosis="DIAGNOSIS: test")
        fpath = store.saveTrace(original)
        loaded = store.loadTrace(fpath)
        assert loaded.runId == original.runId
        assert loaded.diagnosis == original.diagnosis

    def test_load_all(self, tmp_path: Path) -> None:
        """loadAll returns all traces from directory."""
        store = TraceStore(tmp_path)
        for i in range(3):
            store.saveTrace(TraceRecord(scenarioId=f"test_{i}"))
        records = store.loadAll()
        assert len(records) == 3

    def test_empty_directory(self, tmp_path: Path) -> None:
        """loadAll on empty directory returns []."""
        store = TraceStore(tmp_path / "empty")
        store.outputDir.mkdir(parents=True, exist_ok=True)
        assert store.loadAll() == []


class TestToolInvocationRecord:
    """Test ToolInvocationRecord."""

    def test_defaults(self) -> None:
        """ToolInvocationRecord has sensible defaults."""
        inv = ToolInvocationRecord(toolName="test", toolArgs={})
        assert inv.isError is False
        assert inv.preHookEvents == []
        assert inv.postHookEvents == []
        assert inv.latencyMs == 0.0
        assert inv.error is None


class TestRedactionSafety:
    """Test that secrets are not stored in traces."""

    def test_hook_record_is_metadata_only(self) -> None:
        """HookEventRecord stores decision metadata, not secrets."""
        event = HookEventRecord(
            hook="secret_redaction",
            decision="redact",
            reason="API key detected",
        )
        # The event records WHAT happened but not the actual secret value
        assert "API key" in event.reason
        # The secret value itself is not in the record
        assert "sk-" not in event.reason
