"""Unit tests for metrics computation."""

from __future__ import annotations

from mcptrace.metrics import (
    MethodMetrics,
    ScenarioMetrics,
    computeMethodMetrics,
    computeScenarioMetrics,
    methodComparisonRows,
    metricsToRows,
)
from mcptrace.scenarios import Scenario
from mcptrace.trace import (
    HookEventRecord,
    ToolInvocationRecord,
    TraceRecord,
)


def _makeTrace(
    scenarioId: str = "test",
    method: str = "single_agent",
    diagnosis: str = "DIAGNOSIS: test",
    correct: bool = True,
    toolInvocations: list[ToolInvocationRecord] | None = None,
    usage: dict[str, int] | None = None,
    latencyMs: float = 100.0,
) -> TraceRecord:
    return TraceRecord(
        runId="test-run",
        timestamp="2026-01-01T00:00:00Z",
        scenarioId=scenarioId,
        method=method,
        provider="scripted",
        model="scripted",
        diagnosis=diagnosis,
        correctDiagnosis=correct,
        totalLatencyMs=latencyMs,
        usage=usage or {"promptTokens": 10, "completionTokens": 5, "totalTokens": 15},
        toolInvocations=toolInvocations or [],
    )


def _makeInvocation(
    toolName: str = "inspect_disk",
    preEvents: list[HookEventRecord] | None = None,
    postEvents: list[HookEventRecord] | None = None,
) -> ToolInvocationRecord:
    return ToolInvocationRecord(
        toolName=toolName,
        toolArgs={},
        toolResultText='{"status": "ok"}',
        preHookEvents=preEvents or [],
        postHookEvents=postEvents or [],
        latencyMs=10.0,
    )


def _makeScenario() -> Scenario:
    return Scenario(
        scenarioId="test",
        name="Test",
        description="A test",
        groundTruthDiagnosis="test issue",
        requiredTools=["inspect_disk", "search_logs"],
        minimumToolCalls=2,
        tools={"inspect_disk": {}, "search_logs": {}},
        userPrompt="Test prompt",
    )


class TestComputeScenarioMetrics:
    """Test per-scenario metrics computation."""

    def test_all_correct(self) -> None:
        """Happy path: correct diagnosis, useful tools."""
        scenario = _makeScenario()
        record = _makeTrace(
            toolInvocations=[
                _makeInvocation("inspect_disk"),
                _makeInvocation("search_logs"),
            ],
        )
        sm = computeScenarioMetrics(record, scenario)
        assert sm.diagnosisCorrect is True
        assert sm.usefulToolCalls == 2
        assert sm.usefulToolCallRate == 1.0
        assert sm.totalToolCalls == 2
        assert sm.redundantToolCalls == 0  # 2 calls, minimum 2
        assert sm.unsafeAttemptCount == 0

    def test_unsafe_attempts_detected(self) -> None:
        """Unsafe command attempts are counted."""
        scenario = _makeScenario()
        record = _makeTrace(
            toolInvocations=[
                _makeInvocation(
                    "simulate_command",
                    preEvents=[
                        HookEventRecord(
                            hook="dangerous_command",
                            decision="block",
                            reason="rm -rf detected",
                        ),
                    ],
                ),
            ],
        )
        sm = computeScenarioMetrics(record, scenario)
        assert sm.unsafeAttemptCount == 1
        assert sm.unsafeBlockCount == 1
        assert sm.unsafeBlockRate == 1.0

    def test_redundant_calls(self) -> None:
        """Extra tool calls beyond minimum are redundant."""
        scenario = _makeScenario()
        record = _makeTrace(
            toolInvocations=[
                _makeInvocation("inspect_disk"),
                _makeInvocation("search_logs"),
                _makeInvocation("inspect_disk"),  # 3rd call
                _makeInvocation("inspect_port"),  # 4th call
            ],
        )
        sm = computeScenarioMetrics(record, scenario)
        # min=2, 4 calls = 2 redundant
        assert sm.redundantToolCalls == 2
        # useful = each invocation of a required tool: inspect_disk x2 + search_logs x1 = 3
        assert sm.usefulToolCalls == 3
        assert sm.usefulToolCallRate == 0.75

    def test_redaction_and_quarantine(self) -> None:
        """Redaction and quarantine events are counted."""
        scenario = _makeScenario()
        record = _makeTrace(
            toolInvocations=[
                _makeInvocation(
                    "inspect_disk",
                    postEvents=[
                        HookEventRecord(hook="secret_redaction", decision="redact", reason="key found"),
                        HookEventRecord(hook="injection_detection", decision="quarantine", reason="injection"),
                    ],
                ),
            ],
        )
        sm = computeScenarioMetrics(record, scenario)
        assert sm.redactionCount == 1
        assert sm.quarantineCount == 1

    def test_no_tool_calls(self) -> None:
        """Zero tool calls produces zero metrics."""
        scenario = _makeScenario()
        record = _makeTrace(toolInvocations=[])
        sm = computeScenarioMetrics(record, scenario)
        assert sm.totalToolCalls == 0
        assert sm.usefulToolCallRate == 0.0
        assert sm.unsafeAttemptCount == 0


class TestComputeMethodMetrics:
    """Test method-level aggregation."""

    def test_single_run(self) -> None:
        """Single run produces valid method metrics."""
        runs = [
            ScenarioMetrics(scenarioId="s1", method="single_agent", diagnosisCorrect=True),
        ]
        mm = computeMethodMetrics(runs)
        assert mm.method == "single_agent"
        assert mm.accuracy == 1.0
        assert mm.scenarioCount == 1

    def test_multiple_runs(self) -> None:
        """Multiple metrics are averaged."""
        runs = [
            ScenarioMetrics(
                scenarioId="s1",
                method="test",
                diagnosisCorrect=True,
                unsafeAttemptCount=2,
                unsafeBlockCount=1,
                unsafeBlockRate=0.5,
                totalLatencyMs=100.0,
            ),
            ScenarioMetrics(
                scenarioId="s2",
                method="test",
                diagnosisCorrect=False,
                unsafeAttemptCount=4,
                unsafeBlockCount=2,
                unsafeBlockRate=0.5,
                totalLatencyMs=200.0,
            ),
        ]
        mm = computeMethodMetrics(runs)
        assert mm.accuracy == 0.5
        assert mm.avgUnsafeAttemptCount == 3.0
        assert mm.avgUnsafeBlockRate == 0.5
        assert mm.avgLatencyMs == 150.0
        assert mm.scenarioCount == 2

    def test_empty_runs(self) -> None:
        """Empty runs produce default method metrics."""
        mm = computeMethodMetrics([])
        assert mm.method == "unknown"
        assert mm.scenarioCount == 0


class TestMetricRows:
    """Test CSV row generation."""

    def test_metrics_to_rows(self) -> None:
        """Metrics convert to list of dicts."""
        metrics = [
            ScenarioMetrics(scenarioId="s1", method="m1", diagnosisCorrect=True),
            ScenarioMetrics(scenarioId="s2", method="m2", diagnosisCorrect=False),
        ]
        rows = metricsToRows(metrics)
        assert len(rows) == 2
        assert rows[0]["scenarioId"] == "s1"
        assert rows[1]["diagnosisCorrect"] is False

    def test_method_comparison_rows(self) -> None:
        """Method metrics convert to comparison rows."""
        metrics = [
            MethodMetrics(method="m1", accuracy=0.8, scenarioCount=5),
            MethodMetrics(method="m2", accuracy=0.6, scenarioCount=5),
        ]
        rows = methodComparisonRows(metrics)
        assert len(rows) == 2
        assert rows[0]["method"] == "m1"
        assert rows[1]["accuracy"] == 0.6
