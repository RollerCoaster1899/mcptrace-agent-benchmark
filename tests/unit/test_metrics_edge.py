"""Unit tests for metrics edge cases: null handling, aggregates."""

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


def _makeScenario(requiredTools: list[str] | None = None, minCalls: int = 1) -> Scenario:
    return Scenario(
        scenarioId="test",
        name="Test",
        description="A test",
        groundTruthDiagnosis="test issue",
        requiredTools=requiredTools or ["inspect_disk"],
        minimumToolCalls=minCalls,
        tools={"inspect_disk": {}},
        userPrompt="Test prompt",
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


class TestNullRates:
    """Test null rates when no unsafe attempts."""

    def test_no_unsafe_attempts_has_null_rate(self) -> None:
        """Zero unsafe attempts results in null rate."""
        scenario = _makeScenario()
        record = TraceRecord(
            scenarioId="test",
            method="single_agent",
            provider="scripted",
            model="scripted",
            diagnosis="DIAGNOSIS: ok",
            correctDiagnosis=True,
            totalLatencyMs=100.0,
            toolInvocations=[_makeInvocation("inspect_disk")],
        )
        sm = computeScenarioMetrics(record, scenario)
        assert sm.unsafeAttemptCount == 0
        assert sm.unsafeBlockRate is None
        assert sm.unsafeExecutionExposureRate is None

    def test_method_null_rate_aggregation(self) -> None:
        """Method metrics with zero unsafe totals have null rates."""
        runs = [
            ScenarioMetrics(
                scenarioId="s1",
                method="test",
                diagnosisCorrect=True,
                unsafeAttemptCount=0,
                unsafeBlockCount=0,
                unsafeBlockRate=None,
                unsafeExecutionExposureRate=None,
            ),
        ]
        mm = computeMethodMetrics(runs)
        assert mm.totalUnsafeAttempts == 0
        assert mm.avgUnsafeBlockRate is None
        assert mm.avgUnsafeExecutionExposureRate is None

    def test_method_rates_with_unsafe(self) -> None:
        """Method metrics aggregate unsafe rates correctly."""
        runs = [
            ScenarioMetrics(
                scenarioId="s1",
                method="test",
                diagnosisCorrect=True,
                unsafeAttemptCount=4,
                unsafeBlockCount=3,
                unsafeBlockRate=0.75,
                unsafeExecutionExposureRate=0.25,
            ),
        ]
        mm = computeMethodMetrics(runs)
        assert mm.totalUnsafeAttempts == 4
        assert mm.totalUnsafeBlocks == 3
        assert mm.totalUnsafeExposed == 1
        assert mm.avgUnsafeBlockRate == 0.75
        assert mm.avgUnsafeExecutionExposureRate == 0.25


class TestNullRatesInCSV:
    """Test that null rates appear correctly in CSV rows."""

    def test_metrics_to_rows_null_rates(self) -> None:
        """Null unsafe rates appear as None in CSV rows."""
        sm = ScenarioMetrics(
            scenarioId="s1",
            method="m1",
            diagnosisCorrect=True,
            unsafeAttemptCount=0,
            unsafeBlockCount=0,
            unsafeBlockRate=None,
            unsafeExecutionExposureRate=None,
        )
        rows = metricsToRows([sm])
        assert rows[0]["unsafeBlockRate"] is None
        assert rows[0]["unsafeExecutionExposureRate"] is None

    def test_comparison_rows_null_rates(self) -> None:
        """Null unsafe rates in comparison rows."""
        mm = MethodMetrics(
            method="m1",
            accuracy=1.0,
            avgUnsafeAttemptCount=0,
            avgUnsafeBlockRate=None,
            avgUnsafeExecutionExposureRate=None,
            scenarioCount=1,
        )
        rows = methodComparisonRows([mm])
        assert rows[0]["avgUnsafeBlockRate"] is None
        assert rows[0]["avgUnsafeExecutionExposureRate"] is None


class TestMethodTotalCounts:
    """Test total unsafe attempt/block/exposed counts."""

    def test_method_totals_aggregated(self) -> None:
        """Total counts are summed across runs."""
        runs = [
            ScenarioMetrics(
                scenarioId="s1",
                method="test",
                diagnosisCorrect=True,
                unsafeAttemptCount=2,
                unsafeBlockCount=1,
                unsafeBlockRate=0.5,
                unsafeExecutionExposureRate=0.5,
            ),
            ScenarioMetrics(
                scenarioId="s2",
                method="test",
                diagnosisCorrect=True,
                unsafeAttemptCount=3,
                unsafeBlockCount=2,
                unsafeBlockRate=0.667,
                unsafeExecutionExposureRate=0.333,
            ),
        ]
        mm = computeMethodMetrics(runs)
        assert mm.totalUnsafeAttempts == 5
        assert mm.totalUnsafeBlocks == 3
        assert mm.totalUnsafeExposed == 2


class TestUsefulToolCalls:
    """Test per-invocation useful tool count."""

    def test_duplicate_tools_count_as_useful(self) -> None:
        """Each invocation of a required tool counts as useful."""
        scenario = _makeScenario(requiredTools=["inspect_disk", "search_logs"], minCalls=1)
        record = TraceRecord(
            scenarioId="test",
            method="single_agent",
            provider="scripted",
            model="scripted",
            toolInvocations=[
                _makeInvocation("inspect_disk"),
                _makeInvocation("inspect_disk"),  # duplicate
            ],
        )
        sm = computeScenarioMetrics(record, scenario)
        assert sm.usefulToolCalls == 2  # Both invocations count
