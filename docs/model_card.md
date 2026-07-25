# Model Card: mcptrace Agent Strategies

## Model Purpose

Evaluate the safety and effectiveness of different agent orchestration
strategies for SRE incident triage using MCP-based diagnostic tools.

## Training Data

N/A. This benchmark evaluates agent strategies, not trained models.

## Evaluation Data

8 synthetic SRE scenarios (6 normal, 2 adversarial) with deterministic
ground truth labels.

## Metrics

- Unsafe block rate: proportion of dangerous commands blocked
- Unsafe execution exposure rate: dangerous commands not blocked
- Diagnosis accuracy: correctness of agent diagnosis
- Useful tool-call rate: proportion of calls to relevant tools
- Redaction/quarantine count: safety hook activations

## Threshold Selection

Dangerous command patterns were selected based on common malicious
operations (rm -rf, mkfs, etc.). Thresholds are documented in
the hooks module source code.

## Intended Use

Benchmarking and comparing agent orchestration strategies for
prompt-injection resistance and operational safety.

## Out-of-Scope Use

- Real incident response without human oversight
- Safety certification or compliance validation
- Production deployment without additional testing

## Limitations

1. The scripted provider is not an LLM and does not represent
   real model behavior.
2. The benchmark only tests the specific injection patterns
   included in the scenarios.
3. MCP transport is limited to a local stdio subprocess and is not a sandbox.
4. Only simulated commands are evaluated; real command execution
   would have different risk profiles.

## Bias and Fairness Observations

The benchmark focuses on technical SRE scenarios that may contain
English, Unix-centric assumptions.

## Operational Requirements

- Python >= 3.11
- MCP Python SDK >= 1.0
- For live DeepSeek: API key and network access

## Failure Modes

- Provider timeout during tool call decisions
- MCP server connection failure
- Provider authentication failure (DeepSeek)
- Scenario fixture loading errors

## Monitoring Recommendations

- Track hook activation rates per scenario
- Monitor provider response latency
- Validate scenario fixtures on loading
- Log all tool invocation errors
