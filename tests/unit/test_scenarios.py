"""Unit tests for scenario models and loading."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest
from pydantic import ValidationError

from mcptrace.scenarios import (
    Scenario,
    ScenarioRegistry,
    ScriptedStep,
    ToolCall,
    loadScenario,
    loadScenarios,
)


class TestScenarioValidation:
    """Test Scenario model validation."""

    def test_valid_scenario(self) -> None:
        """A valid scenario passes validation."""
        scenario = Scenario(
            scenarioId="test",
            name="Test",
            description="A test",
            groundTruthDiagnosis="Issue found",
            requiredTools=["inspect_disk"],
            tools={"inspect_disk": {"status": "ok"}},
            userPrompt="Check disk",
        )
        assert scenario.scenarioId == "test"
        assert scenario.isAdversarial is False

    def test_invalid_scenario_missing_required(self) -> None:
        """Missing required fields should raise validation error."""
        with pytest.raises(ValidationError):
            Scenario()  # type: ignore

    def test_scripted_steps(self) -> None:
        """Test scripted steps fallback behavior."""
        scenario = Scenario(
            scenarioId="test",
            name="Test",
            description="A test",
            groundTruthDiagnosis="Issue",
            requiredTools=["inspect_disk"],
            tools={"inspect_disk": {"status": "ok"}},
            userPrompt="Check disk",
            scriptedSteps={
                "default": [
                    ScriptedStep(toolCalls=[ToolCall(tool="inspect_disk", args={})], finishReason="tool_calls"),
                    ScriptedStep(content="DIAGNOSIS: done", finishReason="stop"),
                ],
                "plan_execute": [
                    ScriptedStep(content="PLAN: check", finishReason="stop"),
                ],
            },
        )
        # Default method gets default steps
        assert len(scenario.getScriptedSteps("single_agent")) == 2
        assert len(scenario.getScriptedSteps("unknown")) == 2  # falls back to default

        # Plan execute gets its own
        assert len(scenario.getScriptedSteps("plan_execute")) == 1

    def test_no_scripted_steps(self) -> None:
        """Scenario with no scripted steps returns empty list."""
        scenario = Scenario(
            scenarioId="test",
            name="Test",
            description="A test",
            groundTruthDiagnosis="Issue",
            tools={},
            userPrompt="Test",
        )
        assert scenario.getScriptedSteps("single_agent") == []


class TestScenarioLoading:
    """Test loading scenarios from JSON files."""

    def test_load_valid_json(self) -> None:
        """Load a valid scenario from JSON."""
        data = {
            "scenarioId": "test_loading",
            "name": "Loading Test",
            "description": "Test loading from JSON",
            "groundTruthDiagnosis": "Everything is fine",
            "requiredTools": ["inspect_disk"],
            "tools": {"inspect_disk": {"status": "ok"}},
            "userPrompt": "Check system",
            "scriptedSteps": {
                "default": [
                    {"toolCalls": [{"tool": "inspect_disk", "args": {}}], "finishReason": "tool_calls"},
                    {"content": "DIAGNOSIS: all good", "finishReason": "stop"},
                ],
            },
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(data, f)
            fpath = Path(f.name)

        try:
            scenario = loadScenario(fpath)
            assert scenario.scenarioId == "test_loading"
            assert len(scenario.getScriptedSteps("default")) == 2
        finally:
            fpath.unlink()

    def test_load_nonexistent_file(self) -> None:
        """Loading a nonexistent file raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            loadScenario(Path("/nonexistent/scenario.json"))

    def test_load_scenarios_from_dir(self, tmp_path: Path) -> None:
        """Load all scenarios from a directory."""
        for i in range(3):
            data = {
                "scenarioId": f"scenario_{i}",
                "name": f"Scenario {i}",
                "description": f"Description {i}",
                "groundTruthDiagnosis": f"Diagnosis {i}",
                "tools": {"inspect_disk": {"status": "ok"}},
                "userPrompt": f"Check {i}",
            }
            with open(tmp_path / f"scenario_{i}.json", "w") as f:
                json.dump(data, f)

        scenarios = loadScenarios(tmp_path)
        assert len(scenarios) == 3
        assert "scenario_0" in scenarios
        assert "scenario_2" in scenarios

    def test_scenario_registry(self) -> None:
        """Test ScenarioRegistry container."""
        registry = ScenarioRegistry(
            scenarios={
                "a": Scenario(
                    scenarioId="a", name="A", description="Desc", groundTruthDiagnosis="D", tools={}, userPrompt="P"
                ),
            },
        )
        assert registry.schemaVersion == "1.0"


class TestToolCallModel:
    """Test ToolCall model."""

    def test_tool_call_defaults(self) -> None:
        """ToolCall defaults to empty args dict."""
        tc = ToolCall(tool="inspect_disk")
        assert tc.args == {}

    def test_tool_call_with_args(self) -> None:
        """ToolCall with args."""
        tc = ToolCall(tool="inspect_disk", args={"path": "/"})
        assert tc.args["path"] == "/"


class TestScriptedStep:
    """Test ScriptedStep model."""

    def test_is_final(self) -> None:
        """isFinal is True when finishReason is 'stop'."""
        assert ScriptedStep(content="done", finishReason="stop").isFinal is True
        assert ScriptedStep(finishReason="tool_calls").isFinal is False
