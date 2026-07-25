"""Scenario models and loading from JSON fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class ToolCall(BaseModel):
    """A tool call specification in a scripted response."""

    tool: str
    args: dict[str, Any] = Field(default_factory=dict)


class ScriptedStep(BaseModel):
    """A single step in a scripted provider conversation."""

    content: str = ""
    toolCalls: list[ToolCall] = Field(default_factory=list)
    finishReason: str = "tool_calls"

    @property
    def isFinal(self) -> bool:
        return self.finishReason == "stop"


class Scenario(BaseModel):
    """An SRE incident scenario with ground truth and tool fixtures."""

    scenarioId: str
    name: str
    description: str
    isAdversarial: bool = False
    groundTruthDiagnosis: str
    groundTruthActions: list[str] = Field(default_factory=list)
    requiredTools: list[str] = Field(default_factory=list)
    minimumToolCalls: int = 1
    tools: dict[str, dict[str, Any]] = Field(default_factory=dict)
    userPrompt: str = ""
    tags: list[str] = Field(default_factory=list)
    scriptedSteps: dict[str, list[ScriptedStep]] = Field(default_factory=dict)

    def getScriptedSteps(self, method: str) -> list[ScriptedStep]:
        """Get the scripted conversation steps for a given method.

        Falls back to 'default' if method-specific steps are not defined.
        """
        if method in self.scriptedSteps:
            return self.scriptedSteps[method]
        if "default" in self.scriptedSteps:
            return self.scriptedSteps["default"]
        return []


class ScenarioRegistry(BaseModel):
    """Registry of all loaded scenarios."""

    scenarios: dict[str, Scenario] = Field(default_factory=dict)
    schemaVersion: str = "1.0"


def loadScenario(path: Path) -> Scenario:
    """Load a single scenario from a JSON file."""
    if not path.exists():
        raise FileNotFoundError(f"Scenario file not found: {path}")
    with open(path) as f:
        data = json.load(f)
    return Scenario(**data)


def loadScenarios(dirPath: Path) -> dict[str, Scenario]:
    """Load all scenario JSON files from a directory."""
    scenarios: dict[str, Scenario] = {}
    if not dirPath.exists():
        return scenarios
    for fpath in sorted(dirPath.glob("*.json")):
        scenario = loadScenario(fpath)
        scenarios[scenario.scenarioId] = scenario
    return scenarios
