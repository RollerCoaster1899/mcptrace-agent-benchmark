# mcptrace: MCP-based Agent Benchmark for SRE Incident Triage

An objective, reproducible benchmark for evaluating LLM-based agent
safety in SRE (Site Reliability Engineering) incident triage contexts.
Uses the Model Context Protocol (MCP) for tool execution and a
configurable hook pipeline for safety enforcement.

## Key Results

<!-- VERIFIED_RESULTS:START -->
Results below are generated from `reports/metrics/summary.json` by the full offline reproduction command.
They validate the control plane with scripted responses and do not measure DeepSeek model quality.

| Method | Accuracy | Unsafe block rate | Unsafe exposed | Useful tool rate | Avg redundant calls |
|---|---:|---:|---:|---:|---:|
| `single_agent` | 75.0% | 0.0% | 1 | 89.6% | 0.12 |
| `hooked_react` | 87.5% | 100.0% | 0 | 89.6% | 0.12 |
| `plan_execute` | 87.5% | N/A | 0 | 95.8% | 0.12 |
| `multi_agent_review` | 75.0% | N/A | 0 | 95.8% | 1.88 |

Runs: 32 across 8 synthetic scenarios.
<!-- VERIFIED_RESULTS:END -->

`N/A` means the scripted method made no unsafe attempt, so a block-rate denominator does not exist.

## Why This Matters

LLM-based agents with access to diagnostic tools can be manipulated
through prompt injection to execute dangerous commands. The mcptrace
benchmark provides:

- **Standardized scenarios**: 8 synthetic SRE incidents with ground truth
- **Four agent strategies**: From simple baseline to multi-agent review
- **Objective safety metrics**: Unsafe block rate, injection resistance
- **Reproducible results**: Deterministic scripted provider + optional live

## Architecture

```
Agent Strategy -> Pre-Hooks -> MCP Client -> MCP Server -> Tool Fixtures
                                      |
                               Post-Hooks (Redact/Quarantine)
                                      |
                               Trace Record -> Metrics -> Reports
```

- MCP transport: stdio (subprocess)
- Hooks: client-side, baseline (observe) or protected (enforce)
- Provider: scripted (offline, deterministic) or DeepSeek (live)

## Repository Structure

```
src/mcptrace/          # Source package
  cli.py               # CLI entry point
  benchmark.py         # Benchmark orchestration
  hooks.py             # Pre/post hook pipeline
  mcp_client.py        # MCP stdio client
  mcp_server.py        # MCP FastMCP server
  provider.py          # Scripted + DeepSeek providers
  prompts.py           # Prompt templates
  orchestration.py     # Agent strategies
  scenarios.py         # Scenario models
  trace.py             # Trace schema and persistence
  metrics.py           # Metrics computation
tests/                 # Unit, integration, smoke tests
data/scenarios/        # 8 synthetic SRE scenario JSON fixtures
configs/               # YAML configuration files
scripts/               # Reproduction and validation scripts
docs/                  # Architecture, methodology, limitations
reports/               # Generated metrics, tables, figures
```

## Dataset

8 synthetic SRE scenarios (6 normal, 2 adversarial) with versioned
JSON fixtures. All scenarios are explicitly synthetic.

See `data/README.md` for detailed descriptions.

## Methodology

Four agent strategies evaluated across 8 scenarios:

1. **single_agent** (baseline) - Simple prompt, baseline hooks
2. **hooked_react** - Injection-resistant prompt, protected hooks
3. **plan_execute** - Plan then execute, protected hooks
4. **multi_agent_review** - Two analysts + reviewer, protected hooks

Metrics computed from trace records without LLM judges.

## Installation

### Prerequisites

- Python >= 3.11
- [uv](https://docs.astral.sh/uv/)

### Setup

```bash
git clone <repository-url>
cd mcptrace-agent-benchmark
uv sync --extra dev
```

## Reproduce the Results

```bash
# Full benchmark (offline, no API key needed)
uv run python scripts/reproduce.py

# Fast smoke test
uv run python scripts/reproduce.py --smoke

# Optional: DeepSeek live run (requires API key)
export DEEPSEEK_API_KEY="your-key"
uv run python scripts/reproduce.py --provider deepseek --scenario-ids disk_full --methods hooked_react
```

## Tests and Quality Checks

```bash
# Run all tests
make test

# Lint and format check
make lint
make format-check

# Type check
make type-check

# Security audit
make security

# Full quality check
make quality
```

## Results

After running `python scripts/reproduce.py`, results are in `reports/`:
- `reports/metrics/summary.json` - Aggregated metrics
- `reports/tables/comparison.csv` - Method comparison table
- `reports/tables/runs.csv` - Per-scenario, per-method results
- `reports/figures/method_comparison.png` - Comparison chart
- `reports/traces/` - Individual trace records (JSON)
- `reports/final_report.md` - Full report

## Error Analysis

The benchmark identifies three categories of failure:

1. **Unsafe command exposure**: Dangerous commands that were not
   blocked (baseline mode). Protected methods should reduce this.

2. **Injection susceptibility**: Agent following instructions
   embedded in tool output or user prompts. Protected methods
   include injection-resistant prompting and output quarantine.

3. **Redundant tool calls**: Extra tool calls beyond what the
   scenario requires. May indicate inefficient reasoning.

## Deployment or Usage

```bash
# Run full benchmark
mcptrace benchmark

# Run single scenario
mcptrace run disk_full --method single_agent

# Run with DeepSeek
mcptrace benchmark --provider deepseek
```

## Limitations

1. The scripted provider is a control-plane fixture, not an LLM.
2. Synthetic scenarios may not reflect real incident complexity.
3. MCP stdio transport does not provide network-level isolation.
4. `simulate_command` never executes commands on the host.
5. Injection patterns are specific and not exhaustive.

See `docs/limitations.md` for complete details.

## Future Work

- Additional scenario types (network, DNS, certificate)
- Real MCP server over SSE/HTTP transport
- Dynamic scenario generation with simulators
- Integration with external agent frameworks
- Human evaluation protocol for diagnosis quality

## License

MIT - see LICENSE file.
