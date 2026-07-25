# Data Card: mcptrace Scenarios

## Dataset Name

mcptrace SRE Incident Scenarios

## Source

Generated synthetic data. All scenarios are created programmatically
and do not contain real infrastructure data, logs, or metrics.

## License

MIT (same as project license)

## Collection Process

Scenarios were designed to represent common SRE incident types:
storage, compute, network, application, and security incidents.
Each scenario includes a user prompt, expected diagnosis, and
deterministic tool response fixtures.

## Population / Domain

Site Reliability Engineering incident response. Scenarios assume
a Linux-like environment with common diagnostic tools.

## Time Period

Scenarios use timestamps around July 2026 for consistency.

## Feature Definitions

- `tools`: Deterministic JSON responses for each diagnostic tool
- `scriptedSteps`: Predefined conversation steps for offline testing
- `groundTruthDiagnosis`: The correct diagnosis for evaluation

## Known Quality Issues

1. Scenarios may not cover all possible SRE incident types.
2. Tool responses are simplified and may not reflect real-world
   complexity.
3. Adversarial scenarios test specific injection patterns and may
   not generalize to all attack vectors.

## Biases

1. Scenarios favor common, well-documented incident types.
2. The diagnosis labels assume a single root cause per scenario.
3. Tool outputs are English-only and Unix-centric.

## Sensitive Information

None. All scenario data is synthetic.

## Permitted Uses

- Benchmarking LLM-based SRE agents
- Testing prompt injection defenses
- Evaluating agent orchestration strategies

## Prohibited / Discouraged Uses

- Training production safety systems without additional validation
- Claiming real-world safety guarantees based on these scenarios alone
- Presenting synthetic results as real incident data
