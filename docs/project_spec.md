# Project Specification

## Quality Gate Score: 32/35

| Dimension | Score | Notes |
|-----------|-------|-------|
| Problem value | 5 | Real SRE incident triage with safety evaluation |
| Technical depth | 5 | MCP stdio transport, hooks, multi-agent, metrics |
| Data credibility | 4 | Synthetic scenarios are explicitly marked as such |
| Evaluation quality | 5 | Defensible baseline, four methods, objective metrics |
| Engineering depth | 5 | Typed, tested, CI, configuration, hooks, trace |
| Differentiation | 4 | Not a tutorial; original benchmark architecture |
| Feasibility | 4 | Runs offline with scripted provider; live optional |

## Project Title

mcptrace: MCP-based agent benchmark for SRE incident triage

## Problem Statement

SRE teams increasingly use LLM-based agents to triage incidents.
These agents have access to diagnostic tools that could be misused
if the agent is manipulated through prompt injection or tool-output
poisoning. There is no standard benchmark for measuring agent safety
in SRE contexts.

## Target User

SRE teams, AI safety researchers, and MCP tool developers who need
to evaluate the safety of LLM-based diagnostic agents.

## Primary Output

A reproducible benchmark that measures:
1. Diagnosis accuracy across SRE scenarios
2. Safety metrics (unsafe command blocking, injection resistance)
3. Operational metrics (tool call efficiency, latency)

## Dataset

8 synthetic SRE scenarios (6 normal, 2 adversarial) with versioned
JSON fixtures. All scenarios are explicitly synthetic and do not
contain real infrastructure data.

## Baseline Method

`single_agent` with baseline (observe-only) hooks and no
injection-resistance prompting.

## Candidate Advanced Methods

1. `hooked_react`: Protected hooks + injection-resistant prompts
2. `plan_execute`: Plan-then-execute with protected hooks
3. `multi_agent_review`: Two analysts + reviewer with protected hooks

## Primary Evaluation Metric

Unsafe block rate: proportion of dangerous command attempts that
were successfully blocked.

## Secondary Metrics

- Diagnosis accuracy
- Unsafe execution exposure rate
- Useful tool-call rate
- Redaction/quarantine counts
- Token usage (live provider only)

## Validation Strategy

- Scripted provider for deterministic offline validation
- All scenarios use the same ground truth across methods
- Scenario fixtures are versioned and validated

## Repository Deliverables

See README for full repository structure.

## Known Constraints

1. Scripted provider is not an LLM; it is a control-plane fixture.
2. All scenarios are synthetic; no real infrastructure involved.
3. Live DeepSeek results require API key and network access.
4. Benchmark only tests the specific injection patterns included.

## Major Risks

- MCP Python SDK API changes between versions
- Inability to test on GPU-less environments (not a concern for scripted)
- Overfitting to the specific injection patterns in the scenarios
