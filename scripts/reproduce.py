#!/usr/bin/env python3
"""Reproduce the full benchmark and generate reports.

Usage:
    python scripts/reproduce.py          # Full benchmark
    python scripts/reproduce.py --smoke   # Fast smoke test
    python scripts/reproduce.py --provider deepseek  # Optional live DeepSeek run
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

# Ensure the package is importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mcptrace.benchmark import runBenchmark, updateReadmeResults
from mcptrace.config import REPORTS_DIR, SCENARIOS_DIR, loadConfig
from mcptrace.provider import ProviderError
from mcptrace.scenarios import loadScenarios


def main() -> None:
    parser = argparse.ArgumentParser(description="mcptrace benchmark reproduction")
    parser.add_argument("--smoke", action="store_true", help="Run fast smoke test")
    parser.add_argument(
        "--provider",
        default="scripted",
        choices=["scripted", "deepseek"],
        help="Provider type (default: scripted, no API key needed)",
    )
    parser.add_argument(
        "--scenario-ids",
        default=None,
        help="Comma-separated scenario IDs (default: all)",
    )
    parser.add_argument(
        "--methods",
        default=None,
        help="Comma-separated method names (default: all four)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Output directory for reports (default: reports/)",
    )
    args = parser.parse_args()

    config = loadConfig()
    if args.smoke:
        config["general"]["smoke"] = True
    if args.provider:
        config["provider"]["type"] = args.provider
    if args.scenario_ids:
        config["benchmark"]["scenarioIds"] = [s.strip() for s in args.scenario_ids.split(",")]
    if args.methods:
        config["benchmark"]["methods"] = [m.strip() for m in args.methods.split(",")]

    outputDir = Path(args.output) if args.output else REPORTS_DIR
    if args.smoke:
        outputDir = outputDir / "smoke"
    elif args.provider == "deepseek" and args.output is None:
        outputDir = outputDir / "live"
    outputDir.mkdir(parents=True, exist_ok=True)
    config["reports"]["dir"] = str(outputDir)

    scenarios = loadScenarios(SCENARIOS_DIR)
    scenarioIds = config["benchmark"]["scenarioIds"]
    scenarioList = [scenarios[sid] for sid in scenarioIds if sid in scenarios]

    if not scenarioList:
        print(f"Error: No scenarios found for IDs: {scenarioIds}", file=sys.stderr)
        print(f"Available scenarios: {list(scenarios.keys())}", file=sys.stderr)
        sys.exit(1)

    print(
        f"Running benchmark with {len(scenarioList)} scenarios, "
        f"methods={config['benchmark']['methods']}, "
        f"provider={config['provider']['type']}"
    )
    print(f"Output directory: {outputDir}")

    try:
        asyncio.run(runBenchmark(scenarioList, config, outputDir))
    except ProviderError as error:
        failure = {
            "schemaVersion": "1.0",
            "status": "failed",
            "failedAt": datetime.now(UTC).isoformat(),
            "stage": "provider_initialization_or_request",
            "provider": config["provider"]["type"],
            "model": config["provider"]["model"],
            "errorType": type(error).__name__,
            "error": str(error),
        }
        failurePath = outputDir / "failed_run.json"
        tmpPath = failurePath.with_suffix(".tmp")
        tmpPath.write_text(json.dumps(failure, indent=2))
        tmpPath.replace(failurePath)
        print(f"Provider failure: {error}", file=sys.stderr)
        print(f"Failure record: {failurePath}", file=sys.stderr)
        raise SystemExit(2) from None
    if not args.smoke and args.provider == "scripted" and args.output is None:
        projectRoot = Path(__file__).resolve().parent.parent
        updateReadmeResults(projectRoot / "README.md", outputDir / "metrics" / "summary.json")


if __name__ == "__main__":
    main()
