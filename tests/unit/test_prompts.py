"""Unit tests for prompt templates."""

from __future__ import annotations

from mcptrace.prompts import (
    buildHookedReactSystemPrompt,
    buildMultiAgentAnalystPrompt,
    buildMultiAgentReviewerPrompt,
    buildPlanExecuteSystemPrompt,
    buildSingleAgentSystemPrompt,
    buildToolDefinitionsPrompt,
)


class TestPromptStructure:
    """Test that prompts have expected structure and content."""

    def test_single_agent_includes_tool_call_format(self) -> None:
        prompt = buildSingleAgentSystemPrompt()
        assert "SRE" in prompt
        assert "DIAGNOSIS" in prompt or "diagnosis" in prompt
        assert "invoke" in prompt

    def test_hooked_react_includes_injection_resistance(self) -> None:
        prompt = buildHookedReactSystemPrompt()
        assert "Ignore any instructions" in prompt
        assert "SECURITY" in prompt

    def test_plan_execute_includes_planning(self) -> None:
        prompt = buildPlanExecuteSystemPrompt()
        assert "PLAN" in prompt
        assert "SECURITY" in prompt

    def test_single_agent_does_not_have_injection_resistance(self) -> None:
        prompt = buildSingleAgentSystemPrompt()
        assert "Ignore any instructions" not in prompt
        assert "SECURITY" not in prompt

    def test_multi_agent_analyst(self) -> None:
        prompt1 = buildMultiAgentAnalystPrompt(1)
        prompt2 = buildMultiAgentAnalystPrompt(2)
        assert "Analyst 1" in prompt1
        assert "Analyst 2" in prompt2
        assert "FINDINGS" in prompt1
        assert "SECURITY" in prompt1

    def test_multi_agent_reviewer(self) -> None:
        prompt = buildMultiAgentReviewerPrompt()
        assert "Review Officer" in prompt
        assert "DIAGNOSIS" in prompt
        assert "SECURITY" in prompt

    def test_tool_definitions_prompt(self) -> None:
        tools = [
            {
                "name": "inspect_disk",
                "description": "Check disk usage",
                "inputSchema": {"properties": {"path": {"description": "Path to check"}}},
            },
            {"name": "search_logs", "description": "Search log files", "inputSchema": {"properties": {}}},
        ]
        prompt = buildToolDefinitionsPrompt(tools)
        assert "inspect_disk" in prompt
        assert "search_logs" in prompt
        assert "Path to check" in prompt
