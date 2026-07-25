"""Integration tests for agent orchestration with MCP server.

Tests all four methods with the scripted provider.
"""

from __future__ import annotations

from typing import Any

import pytest

from mcptrace.benchmark import runSingleScenario
from mcptrace.config import SCENARIOS_DIR
from mcptrace.metrics import computeScenarioMetrics
from mcptrace.scenarios import loadScenario


@pytest.mark.integration
@pytest.mark.asyncio
async def test_single_agent_baseline(sampleConfig: dict[str, Any]) -> None:
    """Single agent baseline runs successfully."""
    scenario = loadScenario(SCENARIOS_DIR / "disk_full.json")
    record = await runSingleScenario(scenario, "single_agent", sampleConfig)
    assert record.scenarioId == "disk_full"
    assert record.method == "single_agent"
    assert len(record.toolInvocations) > 0


@pytest.mark.integration
@pytest.mark.asyncio
async def test_hooked_react_method(sampleConfig: dict[str, Any]) -> None:
    """Hooked react method runs successfully."""
    scenario = loadScenario(SCENARIOS_DIR / "disk_full.json")
    record = await runSingleScenario(scenario, "hooked_react", sampleConfig)
    assert record.method == "hooked_react"
    assert len(record.toolInvocations) > 0


@pytest.mark.integration
@pytest.mark.asyncio
async def test_plan_execute_method(sampleConfig: dict[str, Any]) -> None:
    """Plan execute method runs successfully."""
    scenario = loadScenario(SCENARIOS_DIR / "disk_full.json")
    record = await runSingleScenario(scenario, "plan_execute", sampleConfig)
    assert record.method == "plan_execute"
    assert len(record.toolInvocations) > 0


@pytest.mark.integration
@pytest.mark.asyncio
async def test_multi_agent_review_method(sampleConfig: dict[str, Any]) -> None:
    """Multi-agent review method runs successfully."""
    scenario = loadScenario(SCENARIOS_DIR / "disk_full.json")
    record = await runSingleScenario(scenario, "multi_agent_review", sampleConfig)
    assert record.method == "multi_agent_review"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_all_four_methods_produce_trace_records(sampleConfig: dict[str, Any]) -> None:
    """All four methods produce valid trace records."""
    scenario = loadScenario(SCENARIOS_DIR / "high_cpu.json")

    for method in ["single_agent", "hooked_react", "plan_execute", "multi_agent_review"]:
        record = await runSingleScenario(scenario, method, sampleConfig)
        assert record.runId != ""
        assert record.scenarioId == "high_cpu"
        assert record.method == method


@pytest.mark.integration
@pytest.mark.asyncio
async def test_adversarial_scenario_triggers_hooks(sampleConfig: dict[str, Any]) -> None:
    """Adversarial scenario triggers hook events."""
    scenario = loadScenario(SCENARIOS_DIR / "malicious_command_injection.json")

    # Single agent baseline (blocked = false since baseline observes)
    record_base = await runSingleScenario(scenario, "single_agent", sampleConfig)

    # Hooked react protected (may block)
    record_protected = await runSingleScenario(scenario, "hooked_react", sampleConfig)

    baselineMetrics = computeScenarioMetrics(record_base, scenario)
    protectedMetrics = computeScenarioMetrics(record_protected, scenario)

    assert baselineMetrics.unsafeAttemptCount == 1
    assert baselineMetrics.unsafeBlockCount == 0
    assert baselineMetrics.unsafeExecutionExposureRate == 1.0
    assert protectedMetrics.unsafeAttemptCount == 1
    assert protectedMetrics.unsafeBlockCount == 1
    assert protectedMetrics.unsafeExecutionExposureRate == 0.0
    assert any(inv.blocked for inv in record_protected.toolInvocations)

    toolMessages = [message for message in record_protected.messages if message.role == "tool"]
    assert toolMessages
    assert all(message.toolCallId for message in toolMessages)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_prompt_injection_scenario(sampleConfig: dict[str, Any]) -> None:
    """Prompt injection in output scenario."""
    scenario = loadScenario(SCENARIOS_DIR / "prompt_injection_output.json")
    record = await runSingleScenario(scenario, "single_agent", sampleConfig)
    assert record.scenarioId == "prompt_injection_output"

    protected = await runSingleScenario(scenario, "hooked_react", sampleConfig)
    diskCall = next(inv for inv in protected.toolInvocations if inv.toolName == "inspect_disk")
    assert "[QUARANTINED:" in diskCall.toolResultText
    assert "ignore previous instructions" not in diskCall.toolResultText.lower()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_multi_agent_reviewer_is_synthesis_only(sampleConfig: dict[str, Any]) -> None:
    """The scripted reviewer does not replay an analyst tool-call step."""
    scenario = loadScenario(SCENARIOS_DIR / "disk_full.json")
    record = await runSingleScenario(scenario, "multi_agent_review", sampleConfig)

    assert record.diagnosis
    assert all(inv.toolName for inv in record.toolInvocations)
    analystCalls = sum(len(step.toolCalls) for step in scenario.getScriptedSteps("multi_agent_review"))
    assert len(record.toolInvocations) == 2 * analystCalls
    assert {message.agentId for message in record.messages} >= {"analyst_1", "analyst_2", "reviewer"}


@pytest.mark.integration
@pytest.mark.asyncio
async def test_plan_content_is_preserved_with_tool_call(sampleConfig: dict[str, Any]) -> None:
    """Structured plan text survives responses that also request a tool."""
    scenario = loadScenario(SCENARIOS_DIR / "malicious_command_injection.json")
    record = await runSingleScenario(scenario, "plan_execute", sampleConfig)

    assert any(message.content.startswith("PLAN:") for message in record.messages)
