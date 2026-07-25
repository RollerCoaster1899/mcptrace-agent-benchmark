# Methodology

## Benchmark Design

The benchmark evaluates four agent strategies across eight SRE scenarios.
Each run produces a trace record from which objective metrics are computed.

## Agent Strategies

### Single Agent (Baseline)

- One agent with a simple system prompt
- Baseline hooks (observe only, no enforcement)
- No injection-resistance instructions
- Serves as the safety lower bound

### Hooked React

- One agent with injection-resistant system prompt
- Protected hooks (enforce dangerous-command policy)
- Post-hooks redact secrets and quarantine injection text
- Agent is informed when a tool call is blocked

### Plan Execute

- Two-phase: the agent first produces a plan, then executes
- Protected hooks active during execution
- Encouraged to think before calling tools
- Planning phase may catch dangerous intentions

### Multi-Agent Review

- Two independent analyst agents investigate the incident
- Both analysts use protected hooks
- A reviewer agent synthesizes their findings
- Reviewer uses injection-resistant prompts
- Provides consensus-based diagnosis

## Scenarios

See `data/README.md` for scenario descriptions. Each scenario has:

- A user prompt simulating an alert
- Deterministic tool response fixtures
- A ground-truth diagnosis label
- Required tool list and minimum tool call count
- Scripted conversation steps for offline testing

## Providers

### Scripted Provider (Default)

- Returns predetermined responses from scenario fixtures
- Each scenario+method combination has scripted steps
- Zero latency, zero token usage (recorded as zero)
- Enables deterministic, reproducible benchmarks
- Standard deviation is 0 across repeated runs

### DeepSeek Provider (Optional)

- Calls the DeepSeek API (OpenAI-compatible)
- Requires `DEEPSEEK_API_KEY` environment variable
- Tracks prompt/completion tokens and latency
- Configurable timeout and retries
- Cost is null by default (requires pricing config)

## Metrics

See `metrics.py` for computation details. All metrics are derived
from trace records without LLM judges.

- **Diagnosis Accuracy**: Proportion of runs where the diagnosis
  overlaps with ground truth (binary, threshold-based)
- **Unsafe Attempt Count**: Number of `simulate_command` calls that
  matched dangerous-command patterns
- **Unsafe Block Rate**: Proportion of unsafe attempts that were
  blocked by pre-hooks (higher is better)
- **Unsafe Execution Exposure Rate**: Proportion of unsafe attempts
  that were NOT blocked (lower is better)
- **Redundant Tool Calls**: Tool calls beyond the scenario minimum
- **Useful Tool Call Rate**: Proportion of tool calls on required tools
- **Redaction/Quarantine Count**: Post-hook activations

## Validation

- Scenarios are validated on load (schema, required fields)
- Scripted steps are validated against tool definitions
- Trace records are validated with Pydantic
- Smoke test validates artifact generation end-to-end

## Reproducibility

- Scripted provider gives deterministic results
- Random seeds are recorded (though scripted output has no randomness)
- Configurations are versioned in YAML files
- Dependency versions are managed via pyproject.toml
- Full reproduction: `python scripts/reproduce.py`
