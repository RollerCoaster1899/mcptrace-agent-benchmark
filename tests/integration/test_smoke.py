"""End-to-end smoke test for the full benchmark pipeline.

Smoke runs a subset of the benchmark and verifies artifact generation.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mcptrace.benchmark import runBenchmark
from mcptrace.config import SCENARIOS_DIR, loadConfig
from mcptrace.scenarios import loadScenarios


@pytest.mark.smoke
@pytest.mark.asyncio
async def test_smoke_benchmark_artifact_generation(tmp_path: Path) -> None:
    """Full smoke benchmark generates expected artifacts."""
    config = loadConfig()
    config["general"]["smoke"] = True
    config["benchmark"]["scenarioIds"] = ["disk_full", "high_cpu"]
    config["benchmark"]["methods"] = ["single_agent", "hooked_react"]
    config["reports"]["dir"] = str(tmp_path)

    scenarios = loadScenarios(SCENARIOS_DIR)
    scenarioList = [scenarios[sid] for sid in config["benchmark"]["scenarioIds"] if sid in scenarios]

    assert len(scenarioList) == 2
    await runBenchmark(scenarioList, config, tmp_path)

    # Verify artifacts
    assert (tmp_path / "metrics" / "summary.json").exists()
    assert (tmp_path / "metrics" / "runs.json").exists()
    assert (tmp_path / "metrics" / "run_metadata.json").exists()
    assert (tmp_path / "tables" / "runs.csv").exists()
    assert (tmp_path / "tables" / "comparison.csv").exists()
    assert (tmp_path / "final_report.md").exists()

    # Verify traces exist
    traceDir = tmp_path / "traces"
    assert traceDir.exists()
    traceFiles = list(traceDir.glob("*.json"))
    assert len(traceFiles) > 0

    # Verify summary.json content
    with open(tmp_path / "metrics" / "summary.json") as f:
        summary = json.load(f)
    assert summary["scenarioCount"] == 2
    assert summary["methodCount"] == 2
    assert summary["totalRuns"] == 4


@pytest.mark.smoke
@pytest.mark.asyncio
async def test_smoke_benchmark_reports_independent(tmp_path: Path) -> None:
    """Smoke output directory is independent of full reports."""
    config = loadConfig()
    config["general"]["smoke"] = True
    config["benchmark"]["scenarioIds"] = ["disk_full"]
    config["benchmark"]["methods"] = ["single_agent"]
    config["reports"]["dir"] = str(tmp_path)

    scenarios = loadScenarios(SCENARIOS_DIR)
    scenarioList = [scenarios[sid] for sid in config["benchmark"]["scenarioIds"] if sid in scenarios]

    await runBenchmark(scenarioList, config, tmp_path)

    # Reports are in tmp_path, not in the default reports dir
    assert (tmp_path / "final_report.md").exists()
    # Verify the report mentions "Smoke"
    reportText = (tmp_path / "final_report.md").read_text()
    assert "Smoke" in reportText or "smoke" in reportText
