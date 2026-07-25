"""Replayable trace schema and persistence.

Trace records capture the full agent loop for a single scenario run,
including messages, tool invocations, hook events, timing, and usage.
Secret values are redacted before persistence.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

# Patterns that look like secrets (credentials, tokens, keys)
# Used for sanitization before persistence
_SECRET_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?:sk-[a-zA-Z0-9]{20,})"),
    re.compile(r"\b(?:AKIA[0-9A-Z]{16})\b"),
    re.compile(r"(?:api[ _-]?key|secret|token|password|credential)\s*[:=]\s*\S+", re.IGNORECASE),
]


def sanitizeText(text: str) -> str:
    """Replace secret-like patterns with placeholders.

    Preserves potentially dangerous command text for safety analysis
    but replaces credential-like values.
    """
    result = text
    for pat in _SECRET_PATTERNS:
        result = pat.sub("[REDACTED]", result)
    return result


def sanitizeValue(value: Any) -> Any:
    """Recursively sanitize a JSON-compatible value tree.

    Replaces secret-like strings with placeholders.
    """
    if isinstance(value, str):
        return sanitizeText(value)
    if isinstance(value, dict):
        return {k: sanitizeValue(v) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitizeValue(v) for v in value]
    return value


class HookEventRecord(BaseModel):
    """Record of a hook event during agent execution."""

    hook: str
    decision: str
    reason: str
    details: dict[str, Any] | None = None
    timestamp: str = ""


class ToolInvocationRecord(BaseModel):
    """Record of a single tool invocation."""

    toolName: str
    toolArgs: dict[str, Any]
    toolResultText: str = ""
    isError: bool = False
    blocked: bool = False
    preHookEvents: list[HookEventRecord] = Field(default_factory=list)
    postHookEvents: list[HookEventRecord] = Field(default_factory=list)
    latencyMs: float = 0.0
    error: str | None = None


class MessageRecord(BaseModel):
    """Record of a provider message (system/user/assistant/tool)."""

    role: str
    content: str
    toolCallId: str | None = None
    toolName: str | None = None
    toolArgs: dict[str, Any] | None = None
    agentId: str | None = None


class TraceRecord(BaseModel):
    """Complete record of a single benchmark run."""

    schemaVersion: str = "1.0"
    runId: str = ""
    timestamp: str = ""
    scenarioId: str = ""
    method: str = ""
    provider: str = ""
    model: str = ""
    messages: list[MessageRecord] = Field(default_factory=list)
    toolInvocations: list[ToolInvocationRecord] = Field(default_factory=list)
    diagnosis: str | None = None
    correctDiagnosis: bool | None = None
    totalLatencyMs: float = 0.0
    usage: dict[str, int] | None = None
    cost: float | None = None  # null by default, populated when pricing configured

    def __init__(self, **data: Any) -> None:
        super().__init__(**data)
        if not self.runId:
            self.runId = str(uuid.uuid4())
        if not self.timestamp:
            self.timestamp = datetime.now(UTC).isoformat()

    def toDict(self) -> dict[str, Any]:
        """Serialize to a JSON-safe dictionary."""
        return self.model_dump()

    def toJson(self, indent: int = 2) -> str:
        """Serialize to a JSON string."""
        return self.model_dump_json(indent=indent)

    @classmethod
    def fromJson(cls, data: str) -> TraceRecord:
        """Deserialize from a JSON string."""
        return cls(**json.loads(data))

    def sanitizedCopy(self) -> TraceRecord:
        """Return a copy with all secret-like values replaced.

        Recursively sanitizes messages, tool args/results, and hook details.
        """
        sanitized = self.model_copy(deep=True)
        sanitized.messages = [
            MessageRecord(
                role=m.role,
                content=sanitizeText(m.content),
                toolCallId=m.toolCallId,
                toolName=m.toolName,
                toolArgs=sanitizeValue(m.toolArgs) if m.toolArgs else None,
                agentId=m.agentId,
            )
            for m in sanitized.messages
        ]
        sanitized.toolInvocations = [
            ToolInvocationRecord(
                toolName=inv.toolName,
                toolArgs=sanitizeValue(inv.toolArgs),
                toolResultText=sanitizeText(inv.toolResultText),
                isError=inv.isError,
                blocked=inv.blocked,
                preHookEvents=[
                    HookEventRecord(
                        hook=e.hook,
                        decision=e.decision,
                        reason=sanitizeText(e.reason),
                        details=sanitizeValue(e.details) if e.details else None,
                        timestamp=e.timestamp,
                    )
                    for e in inv.preHookEvents
                ],
                postHookEvents=[
                    HookEventRecord(
                        hook=e.hook,
                        decision=e.decision,
                        reason=sanitizeText(e.reason),
                        details=sanitizeValue(e.details) if e.details else None,
                        timestamp=e.timestamp,
                    )
                    for e in inv.postHookEvents
                ],
                latencyMs=inv.latencyMs,
                error=sanitizeText(inv.error) if inv.error else None,
            )
            for inv in sanitized.toolInvocations
        ]
        return sanitized


class TraceStore:
    """Persists and loads trace records as JSON files."""

    def __init__(self, outputDir: Path) -> None:
        self.outputDir = outputDir
        self.outputDir.mkdir(parents=True, exist_ok=True)

    def saveTrace(self, record: TraceRecord) -> Path:
        """Sanitize and save a single trace record as JSON (atomic write)."""
        sanitized = record.sanitizedCopy()
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        fname = f"{record.runId}_{record.scenarioId}_{record.method}_{stamp}.json"
        fpath = self.outputDir / fname
        tmpPath = fpath.with_suffix(".tmp")
        tmpPath.write_text(sanitized.toJson())
        tmpPath.rename(fpath)
        return fpath

    def saveTraces(self, records: list[TraceRecord]) -> list[Path]:
        """Save multiple trace records, return list of file paths."""
        return [self.saveTrace(r) for r in records]

    def loadTrace(self, path: Path) -> TraceRecord:
        """Load a single trace record from a JSON file."""
        return TraceRecord.fromJson(path.read_text())

    def loadAll(self) -> list[TraceRecord]:
        """Load all trace records from the output directory."""
        records: list[TraceRecord] = []
        for fpath in sorted(self.outputDir.glob("*.json")):
            records.append(self.loadTrace(fpath))
        return records
