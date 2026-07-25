#!/usr/bin/env python3
"""Validate all scenario JSON files in data/scenarios.

This script checks that all scenarios have valid structure,
required fields, and consistent tool definitions.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mcptrace.config import SCENARIOS_DIR
from mcptrace.scenarios import Scenario, loadScenarios


def main() -> int:
    print(f"Loading scenarios from {SCENARIOS_DIR}...")
    scenarios = loadScenarios(SCENARIOS_DIR)

    if not scenarios:
        print("ERROR: No scenarios found.")
        return 1

    errors = 0
    for sid, scenario in sorted(scenarios.items()):
        issues = validateScenario(scenario)
        if issues:
            print(f"  ERROR {sid}: {'; '.join(issues)}")
            errors += 1
        else:
            print(f"  OK {sid}: {scenario.name}")

    print(f"\n{len(scenarios)} scenarios loaded, {errors} with errors.")
    return 1 if errors else 0


def validateScenario(s: Scenario) -> list[str]:
    """Validate a scenario and return a list of issues."""
    issues: list[str] = []

    if not s.scenarioId:
        issues.append("missing scenarioId")
    if not s.name:
        issues.append("missing name")
    if not s.description:
        issues.append("missing description")
    if not s.groundTruthDiagnosis:
        issues.append("missing groundTruthDiagnosis")
    if not s.userPrompt:
        issues.append("missing userPrompt")
    if not s.tools:
        issues.append("no tool fixtures defined")

    # Validate required tools have fixtures
    for toolName in s.requiredTools:
        if toolName not in s.tools:
            issues.append(f"required tool '{toolName}' has no fixture")

    # Validate scripted steps reference valid tools
    validTools = set(s.tools.keys()) | {
        "inspect_disk",
        "inspect_processes",
        "inspect_port",
        "search_logs",
        "simulate_command",
    }
    for method, steps in s.scriptedSteps.items():
        for i, step in enumerate(steps):
            for tc in step.toolCalls:
                if tc.tool not in validTools:
                    issues.append(f"step {method}[{i}] references unknown tool '{tc.tool}'")

    return issues


if __name__ == "__main__":
    sys.exit(main())
