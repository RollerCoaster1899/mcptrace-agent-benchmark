"""Command-line interface for the mcptrace benchmark.

Supports running the full benchmark or a single scenario.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import click

from mcptrace import __version__


@click.group()
@click.version_option(version=__version__)
def main() -> None:
    """mcptrace: MCP-based agent benchmark for SRE incident triage."""


@main.command()
@click.option(
    "--scenario-ids",
    default=None,
    help="Comma-separated list of scenario IDs (default: all)",
)
@click.option(
    "--methods",
    default=None,
    help="Comma-separated list of methods (default: all four)",
)
@click.option("--smoke", is_flag=True, help="Run fast smoke test (reduced scenarios)")
@click.option(
    "--provider",
    default="scripted",
    type=click.Choice(["scripted", "deepseek"]),
    help="Provider type (default: scripted, no API key needed)",
)
@click.option("--output", default=None, help="Output directory for reports")
def benchmark(
    scenario_ids: str | None = None,
    methods: str | None = None,
    smoke: bool = False,
    provider: str = "scripted",
    output: str | None = None,
) -> None:
    """Run the full benchmark across scenarios and methods."""
    from mcptrace.benchmark import runBenchmark
    from mcptrace.config import SCENARIOS_DIR, loadConfig
    from mcptrace.scenarios import loadScenarios

    config = loadConfig()
    if smoke:
        config["general"]["smoke"] = True
    if scenario_ids:
        config["benchmark"]["scenarioIds"] = [s.strip() for s in scenario_ids.split(",")]
    if methods:
        config["benchmark"]["methods"] = [m.strip() for m in methods.split(",")]
    if provider:
        config["provider"]["type"] = provider
    if output:
        config["reports"]["dir"] = output

    resultsDir = Path(config["reports"]["dir"])
    if smoke:
        resultsDir = resultsDir / "smoke"
    elif provider == "deepseek" and output is None:
        resultsDir = resultsDir / "live"
    resultsDir.mkdir(parents=True, exist_ok=True)

    scenarios = loadScenarios(SCENARIOS_DIR)
    scenarioIds = config["benchmark"]["scenarioIds"]
    scenarioList = [scenarios[sid] for sid in scenarioIds if sid in scenarios]

    if not scenarioList:
        click.echo("Error: No scenarios found to run.", err=True)
        sys.exit(1)

    asyncio.run(runBenchmark(scenarioList, config, resultsDir))


@main.command()
@click.argument("scenario_id")
@click.option(
    "--method",
    default="single_agent",
    type=click.Choice(["single_agent", "hooked_react", "plan_execute", "multi_agent_review"]),
    help="Agent method to use",
)
@click.option(
    "--provider",
    default="scripted",
    type=click.Choice(["scripted", "deepseek"]),
    help="Provider type",
)
def run(scenario_id: str, method: str, provider: str) -> None:
    """Run a single scenario with a specific method."""
    from mcptrace.benchmark import runSingleScenario
    from mcptrace.config import SCENARIOS_DIR, loadConfig
    from mcptrace.scenarios import loadScenario

    config = loadConfig()
    config["provider"]["type"] = provider
    config["benchmark"]["methods"] = [method]
    config["benchmark"]["scenarioIds"] = [scenario_id]

    scenarioPath = SCENARIOS_DIR / f"{scenario_id}.json"
    if not scenarioPath.exists():
        click.echo(f"Error: Scenario not found: {scenarioPath}", err=True)
        sys.exit(1)

    scenario = loadScenario(scenarioPath)
    result = asyncio.run(runSingleScenario(scenario, method, config))

    click.echo(json.dumps(result.toDict(), indent=2))


if __name__ == "__main__":
    main()
