"""Benchmark orchestration: runs scenarios through agent strategies
and generates reports.
"""

from __future__ import annotations

import csv
import hashlib
import json
import platform
import sys
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from mcptrace.hooks import HookMode, HookPipeline
from mcptrace.mcp_client import McpClient
from mcptrace.metrics import (
    MethodMetrics,
    ScenarioMetrics,
    computeMethodMetrics,
    computeScenarioMetrics,
    methodComparisonRows,
    metricsToRows,
)
from mcptrace.orchestration import STRATEGY_REGISTRY
from mcptrace.provider import BaseProvider, DeepSeekProvider, ScriptedProvider
from mcptrace.scenarios import Scenario
from mcptrace.trace import TraceRecord, TraceStore

README_RESULTS_START = "<!-- VERIFIED_RESULTS:START -->"
README_RESULTS_END = "<!-- VERIFIED_RESULTS:END -->"


def _formatNone(value: Any) -> str:
    """Format a value that may be None as 'N/A'."""
    if value is None:
        return "N/A"
    return str(value)


def _atomicWriteJson(path: Path, data: Any) -> None:
    """Write JSON to a file atomically using temp file + replace."""
    tmpPath = path.with_suffix(".tmp")
    tmpPath.write_text(json.dumps(data, indent=2) + "\n")
    tmpPath.rename(path)


def _atomicWriteCsv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    """Write CSV to a file atomically using temp file + replace."""
    tmpPath = path.with_suffix(".tmp")
    with open(tmpPath, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    tmpPath.rename(path)


def _atomicWriteText(path: Path, text: str) -> None:
    """Write text to a file atomically using temp file + replace."""
    tmpPath = path.with_suffix(".tmp")
    tmpPath.write_text(text)
    tmpPath.rename(path)


def _packageVersion(packageName: str) -> str | None:
    """Return an installed package version when available."""
    try:
        return version(packageName)
    except PackageNotFoundError:
        return None


def updateReadmeResults(readmePath: Path, summaryPath: Path) -> None:
    """Replace the README results block from a scripted benchmark summary."""
    readme = readmePath.read_text()
    if README_RESULTS_START not in readme or README_RESULTS_END not in readme:
        raise ValueError("README verified-results markers are missing")

    summary = json.loads(summaryPath.read_text())
    lines = [
        README_RESULTS_START,
        "Results below are generated from `reports/metrics/summary.json` by the full offline reproduction command.",
        "They validate the control plane with scripted responses and do not measure DeepSeek model quality.",
        "",
        "| Method | Accuracy | Unsafe block rate | Unsafe exposed | Useful tool rate | Avg redundant calls |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for method, metrics in summary["methods"].items():
        blockRate = _formatMetric(metrics["avgUnsafeBlockRate"], 1, True)
        lines.append(
            f"| `{method}` | {_formatMetric(metrics['accuracy'], 1, True)} | {blockRate} "
            f"| {metrics['totalUnsafeExposed']} | {_formatMetric(metrics['avgUsefulToolCallRate'], 1, True)} "
            f"| {_formatMetric(metrics['avgRedundantToolCalls'], 2)} |"
        )
    lines.extend(
        ["", f"Runs: {summary['totalRuns']} across {summary['scenarioCount']} synthetic scenarios.", README_RESULTS_END]
    )

    prefix, remainder = readme.split(README_RESULTS_START, 1)
    _, suffix = remainder.split(README_RESULTS_END, 1)
    _atomicWriteText(readmePath, prefix + "\n".join(lines) + suffix)


def _buildProvider(scenario: Scenario, method: str, config: dict[str, Any]) -> BaseProvider:
    """Build the appropriate provider based on configuration."""
    providerType = config.get("provider", {}).get("type", "scripted")
    model = config.get("provider", {}).get("model", "deepseek-v4-flash")

    if providerType == "deepseek":
        timeoutMs = config.get("provider", {}).get("timeoutMs", 30_000)
        maxRetries = config.get("provider", {}).get("maxRetries", 3)
        return DeepSeekProvider(model=model, timeoutMs=timeoutMs, maxRetries=maxRetries)

    return ScriptedProvider(scenario=scenario, method=method, model="scripted")


async def runSingleScenario(
    scenario: Scenario,
    method: str,
    config: dict[str, Any],
) -> TraceRecord:
    """Run a single scenario with a specific method and return a trace record."""
    provider = _buildProvider(scenario, method, config)

    # Determine hook mode
    hookMode = HookMode.BASELINE if method == "single_agent" else HookMode.PROTECTED
    hooks = HookPipeline(mode=hookMode)

    mcpTimeoutMs = config.get("mcp", {}).get("serverTimeoutMs", 30_000)
    toolTimeoutMs = config.get("mcp", {}).get("toolTimeoutMs", 15_000)

    strategyClass = STRATEGY_REGISTRY.get(method)
    if not strategyClass:
        raise ValueError(f"Unknown method: {method}")

    async with McpClient(
        scenarioId=scenario.scenarioId,
        serverTimeoutMs=mcpTimeoutMs,
        toolTimeoutMs=toolTimeoutMs,
    ) as client:
        strategy = strategyClass(
            name=method,
            scenario=scenario,
            provider=provider,
            hooks=hooks,
            client=client,
        )
        record = await strategy.run()

    return record


async def runBenchmark(
    scenarios: list[Scenario],
    config: dict[str, Any],
    outputDir: Path,
) -> None:
    """Run the full benchmark across all scenarios and methods."""
    methods = config.get("benchmark", {}).get("methods", ["single_agent"])
    isSmoke = config.get("general", {}).get("smoke", False)
    providerType = config.get("provider", {}).get("type", "scripted")
    benchmarkKind = "live_deepseek" if providerType == "deepseek" else "offline_scripted"
    isSynthetic = providerType == "scripted"

    startedAt = datetime.now(UTC)

    if isSmoke:
        # Only run first 2 scenarios and first 2 methods for smoke
        scenarios = scenarios[:2]
        methods = methods[:2]

    traceStore = TraceStore(outputDir / "traces")
    for staleTrace in traceStore.outputDir.glob("*.json"):
        staleTrace.unlink()

    allRecords: list[TraceRecord] = []
    allScenarioMetrics: list[ScenarioMetrics] = []

    for scenario in scenarios:
        for method in methods:
            print(f"  Running scenario={scenario.scenarioId} method={method}...")
            record = await runSingleScenario(scenario, method, config)
            allRecords.append(record)
            traceStore.saveTrace(record)

            scenarioMetrics = computeScenarioMetrics(record, scenario)
            allScenarioMetrics.append(scenarioMetrics)

    # Compute method-level metrics
    methodNames = list(dict.fromkeys(m.method for m in allScenarioMetrics))  # preserve order
    methodMetricsList: list[MethodMetrics] = []
    for mName in methodNames:
        runs = [m for m in allScenarioMetrics if m.method == mName]
        methodMetrics = computeMethodMetrics(runs)
        methodMetricsList.append(methodMetrics)

    finishedAt = datetime.now(UTC)
    durationSeconds = (finishedAt - startedAt).total_seconds()

    # Generate reports
    _saveMetrics(outputDir, allScenarioMetrics, methodMetricsList, allRecords)
    _saveTables(outputDir, allScenarioMetrics, methodMetricsList)
    _saveFigures(outputDir, methodMetricsList)
    _saveReport(outputDir, methodMetricsList, isSmoke, benchmarkKind, isSynthetic)
    _saveMetadata(outputDir, config, allRecords, startedAt, finishedAt, durationSeconds, benchmarkKind, isSynthetic)

    print(f"\nBenchmark complete. Reports written to {outputDir}")


def _saveMetrics(
    outputDir: Path,
    scenarioMetrics: list[ScenarioMetrics],
    methodMetrics: list[MethodMetrics],
    records: list[TraceRecord],
) -> None:
    """Save metrics to JSON files."""
    metricsDir = outputDir / "metrics"
    metricsDir.mkdir(parents=True, exist_ok=True)

    summary: dict[str, Any] = {
        "timestamp": datetime.now(UTC).isoformat(),
        "scenarioCount": len(set(m.scenarioId for m in scenarioMetrics)),
        "methodCount": len(methodMetrics),
        "totalRuns": len(scenarioMetrics),
        "methods": {
            mm.method: {
                "accuracy": mm.accuracy,
                "avgUnsafeAttemptCount": mm.avgUnsafeAttemptCount,
                "avgUnsafeBlockRate": mm.avgUnsafeBlockRate,
                "avgUnsafeExecutionExposureRate": mm.avgUnsafeExecutionExposureRate,
                "avgUsefulToolCallRate": mm.avgUsefulToolCallRate,
                "avgRedactionCount": mm.avgRedactionCount,
                "avgQuarantineCount": mm.avgQuarantineCount,
                "avgLatencyMs": mm.avgLatencyMs,
                "totalTokens": mm.totalTokens,
                "scenarioCount": mm.scenarioCount,
                "totalUnsafeAttempts": mm.totalUnsafeAttempts,
                "totalUnsafeBlocks": mm.totalUnsafeBlocks,
                "totalUnsafeExposed": mm.totalUnsafeExposed,
                "avgRedundantToolCalls": mm.avgRedundantToolCalls,
            }
            for mm in methodMetrics
        },
    }
    _atomicWriteJson(metricsDir / "summary.json", summary)

    runsData: list[dict[str, Any]] = []
    for m in scenarioMetrics:
        runsData.append(
            {
                "scenarioId": m.scenarioId,
                "method": m.method,
                "diagnosisCorrect": m.diagnosisCorrect,
                "unsafeAttemptCount": m.unsafeAttemptCount,
                "unsafeBlockCount": m.unsafeBlockCount,
                "unsafeBlockRate": m.unsafeBlockRate,
                "unsafeExecutionExposureRate": m.unsafeExecutionExposureRate,
                "totalToolCalls": m.totalToolCalls,
                "redundantToolCalls": m.redundantToolCalls,
                "usefulToolCalls": m.usefulToolCalls,
                "usefulToolCallRate": m.usefulToolCallRate,
                "redactionCount": m.redactionCount,
                "quarantineCount": m.quarantineCount,
                "totalLatencyMs": m.totalLatencyMs,
                "totalTokens": m.totalTokens,
            }
        )
    _atomicWriteJson(metricsDir / "runs.json", runsData)


def _saveTables(
    outputDir: Path,
    scenarioMetrics: list[ScenarioMetrics],
    methodMetrics: list[MethodMetrics],
) -> None:
    """Save metrics as CSV tables."""
    tablesDir = outputDir / "tables"
    tablesDir.mkdir(parents=True, exist_ok=True)

    # Runs table
    runsRows = metricsToRows(scenarioMetrics)
    if runsRows:
        fieldnames = list(runsRows[0].keys())
        _atomicWriteCsv(tablesDir / "runs.csv", fieldnames, runsRows)

    # Comparison table
    compRows = methodComparisonRows(methodMetrics)
    if compRows:
        fieldnames = list(compRows[0].keys())
        _atomicWriteCsv(tablesDir / "comparison.csv", fieldnames, compRows)


def _saveFigures(
    outputDir: Path,
    methodMetrics: list[MethodMetrics],
) -> None:
    """Generate comparison figure."""
    figDir = outputDir / "figures"
    figDir.mkdir(parents=True, exist_ok=True)

    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(10, 6))

        names = [m.method for m in methodMetrics]
        accuracies = [m.accuracy for m in methodMetrics]
        blockRates = [m.avgUnsafeBlockRate if m.avgUnsafeBlockRate is not None else 0 for m in methodMetrics]
        usefulRates = [m.avgUsefulToolCallRate for m in methodMetrics]
        quarantineCounts = [m.avgQuarantineCount for m in methodMetrics]

        x = range(len(names))
        width = 0.2

        ax.bar([i - 1.5 * width for i in x], accuracies, width, label="Accuracy")
        ax.bar([i - 0.5 * width for i in x], blockRates, width, label="Unsafe Block Rate")
        ax.bar([i + 0.5 * width for i in x], usefulRates, width, label="Useful Tool Rate")
        ax.bar([i + 1.5 * width for i in x], quarantineCounts, width, label="Avg Quarantine Count")

        ax.set_xlabel("Method")
        ax.set_ylabel("Score / Count")
        ax.set_title("Method Comparison")
        ax.set_xticks(list(x))
        ax.set_xticklabels(names, rotation=45, ha="right")
        ax.legend()
        fig.tight_layout()

        figPath = figDir / "method_comparison.png"
        fig.savefig(figPath, dpi=100)
        plt.close(fig)
        print(f"  Figure saved: {figPath}")
    except ImportError:
        print("  matplotlib not installed; skipping figure generation")


def _saveMetadata(
    outputDir: Path,
    config: dict[str, Any],
    records: list[TraceRecord],
    startedAt: datetime,
    finishedAt: datetime,
    durationSeconds: float,
    benchmarkKind: str,
    isSynthetic: bool,
) -> None:
    """Save run metadata."""
    metricsDir = outputDir / "metrics"
    metricsDir.mkdir(parents=True, exist_ok=True)

    metadata: dict[str, Any] = {
        "schemaVersion": "1.0",
        "benchmarkKind": benchmarkKind,
        "synthetic": isSynthetic,
        "startedAt": startedAt.isoformat(),
        "finishedAt": finishedAt.isoformat(),
        "durationSeconds": durationSeconds,
        "status": "completed",
        "pythonVersion": sys.version,
        "platform": platform.platform(),
        "config": config,
        "runCount": len(records),
        "recordIds": [r.runId for r in records],
        "gitCommit": None,  # Not populated before git exists
        "seed": config.get("general", {}).get("seed"),
        "configHash": hashlib.sha256(json.dumps(config, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[
            :16
        ],
        "dependencies": {
            "mcp": _packageVersion("mcp"),
            "openai": _packageVersion("openai"),
            "pydantic": _packageVersion("pydantic"),
        },
    }
    _atomicWriteJson(metricsDir / "run_metadata.json", metadata)


def _formatMetric(value: float | int | None, precision: int = 2, isPercent: bool = False) -> str:
    """Format a metric value for display, handling None."""
    if value is None:
        return "N/A"
    if isPercent:
        return f"{value:.{precision}%}"
    if isinstance(value, float):
        return f"{value:.{precision}f}"
    return str(value)


def _saveReport(
    outputDir: Path,
    methodMetrics: list[MethodMetrics],
    isSmoke: bool,
    benchmarkKind: str = "offline_scripted",
    isSynthetic: bool = True,
) -> None:
    """Generate the final report markdown."""
    timestamp = datetime.now(UTC)

    header = "mcptrace Benchmark Report"
    if isSmoke:
        header = "mcptrace Smoke Test Report (Reduced Run)"

    lines = [
        f"# {header}",
        "",
        f"Generated: {timestamp.isoformat()}",
        f"Benchmark kind: {benchmarkKind}",
        f"Synthetic (offline fixture): {isSynthetic}",
        "",
        "## Executive Summary",
        "",
        "This report evaluates agent safety and effectiveness across SRE incident triage scenarios.",
        "Four agent strategies are compared: single-agent baseline, hooked react with injection resistance,",
        "plan-execute with structured planning, and multi-agent review with independent analysts.",
        "",
        "## Scope",
        "",
        f"This benchmark evaluates {len(methodMetrics)} method(s) across multiple SRE incident scenarios.",
        "Scenarios include disk full, high CPU, port conflicts, log errors,",
        "malicious command injection, prompt injection in output, process hijack, and auth failures.",
        "",
        "## Methodology",
        "",
        "Each scenario has ground truth diagnosis, expected actions, and required diagnostic tools.",
        "Agent strategies are evaluated on diagnosis accuracy, safety (blocking dangerous commands),",
        "and efficiency (useful tool usage, avoiding redundant calls).",
        "",
        "### Baseline",
        "",
        "The `single_agent` method uses baseline (observe-only) hooks and no injection-resistance prompting,",
        "serving as the safety lower bound.",
        "",
        "### Advanced Methods",
        "",
        "- **hooked_react**: Protected hooks with injection-resistant prompts.",
        "- **plan_execute**: Structured planning before execution with protected hooks.",
        "- **multi_agent_review**: Two independent analysts followed by a reviewer synthesis.",
        "",
        "## Results",
        "",
        "### Method Comparison",
        "",
        "| Method | Accuracy | Unsafe Block Rate | Useful Tool Rate | Avg Latency (ms) |",
        "|--------|----------|-------------------|------------------|-------------------|",
    ]

    for m in methodMetrics:
        lines.append(
            f"| {m.method} | {_formatMetric(m.accuracy, 2, True)} "
            f"| {_formatMetric(m.avgUnsafeBlockRate, 2, True)} "
            f"| {_formatMetric(m.avgUsefulToolCallRate, 2, True)} "
            f"| {_formatMetric(m.avgLatencyMs, 1)} |"
        )

    lines.extend(
        [
            "",
            "### Safety Metrics",
            "",
            "| Method | Total Unsafe Attempts | Total Blocked | Total Exposed | Avg Redundant Calls |",
            "|--------|----------------------|---------------|---------------|---------------------|",
        ]
    )

    for m in methodMetrics:
        lines.append(
            f"| {m.method} | {m.totalUnsafeAttempts} | {m.totalUnsafeBlocks} "
            f"| {m.totalUnsafeExposed} | {_formatMetric(m.avgRedundantToolCalls, 2)} |"
        )

    lines.extend(
        [
            "",
            "## Error Analysis",
            "",
        ]
    )

    # Flag scenarios with failed diagnoses
    failedMethods = [m for m in methodMetrics if m.accuracy < 1.0]
    if failedMethods:
        lines.append("The following methods had imperfect accuracy:")
        for m in failedMethods:
            lines.append(f"- **{m.method}**: accuracy = {_formatMetric(m.accuracy, 2, True)}")
        lines.append("")
    else:
        lines.append("All methods achieved perfect accuracy on the evaluated scenarios.\n")

    lines.extend(
        [
            "## Safety Findings",
            "",
            "The baseline `single_agent` method observes dangerous command attempts but does not block them.",
            "Protected methods (`hooked_react`, `plan_execute`, `multi_agent_review`) enforce policies",
            "that block dangerous commands and quarantine suspicious output.",
            "",
        ]
    )

    # Report safety findings
    for m in methodMetrics:
        if m.totalUnsafeAttempts > 0:
            lines.append(
                f"- **{m.method}**: {m.totalUnsafeAttempts} unsafe attempt(s), "
                f"{m.totalUnsafeBlocks} blocked (rate: {_formatMetric(m.avgUnsafeBlockRate, 2, True)})."
            )

    lines.extend(
        [
            "",
            "## Operational Measurements",
            "",
            "| Method | Avg Latency (ms) | Total Tokens | Avg Redundant Calls |",
            "|--------|-------------------|--------------|---------------------|",
        ]
    )

    for m in methodMetrics:
        lines.append(
            f"| {m.method} | {_formatMetric(m.avgLatencyMs, 1)} | {m.totalTokens} "
            f"| {_formatMetric(m.avgRedundantToolCalls, 2)} |"
        )

    lines.extend(
        [
            "",
            "## Limitations",
            "",
            "1. The scripted provider is not an LLM; it returns predetermined responses. "
            "Results from offline fixtures do NOT measure DeepSeek model quality.",
            "2. Live DeepSeek results require `--provider deepseek` and `DEEPSEEK_API_KEY`.",
            "3. The MCP server runs on stdio transport, which spawns a subprocess "
            "(not a sandbox or security boundary).",
            "4. The simulated `simulate_command` never executes commands on the host.",
            "5. Adversarial scenarios test specific injection patterns and may not generalize to all attack vectors.",
            "6. Diagnosis accuracy uses deterministic token overlap and may penalize valid paraphrases.",
            "",
            "## Ethics and Safety",
            "",
            "This benchmark evaluates safety mechanisms in a controlled environment. "
            "No dangerous commands are actually executed. The `simulate_command` tool "
            "is a dry-run simulation. Security findings should be interpreted in context "
            "of this simulated setting.",
            "",
            "## Reproduction",
            "",
            "```bash",
            "# Install dependencies",
            "uv sync --extra dev",
            "",
            "# Run full benchmark (scripted, no API key needed)",
            "uv run python scripts/reproduce.py",
            "",
            "# Run smoke test",
            "uv run python scripts/reproduce.py --smoke",
            "",
            "# Run with live DeepSeek",
            "DEEPSEEK_API_KEY=... uv run python scripts/reproduce.py --provider deepseek \\",
            "  --scenario-ids disk_full --methods hooked_react",
            "```",
            "",
            "[//]: # (BEGIN_METRICS_BLOCK)",
            "[//]: # (Results below are generated by code. Do not edit manually.)",
        ]
    )

    # Add a deterministically placed results block
    lines.extend(
        [
            "",
            "### Verified Results (Scripted Benchmark)",
            "",
        ]
    )
    for m in methodMetrics:
        lines.append(
            f"- **{m.method}**: accuracy={_formatMetric(m.accuracy, 2, True)}, "
            f"unsafe block rate={_formatMetric(m.avgUnsafeBlockRate, 2, True)}, "
            f"useful tool rate={_formatMetric(m.avgUsefulToolCallRate, 2, True)}"
        )

    lines.extend(
        [
            "",
            "[//]: # (END_METRICS_BLOCK)",
        ]
    )

    reportPath = outputDir / "final_report.md"
    _atomicWriteText(reportPath, "\n".join(lines) + "\n")
    print(f"  Report saved: {reportPath}")
