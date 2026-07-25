# ADR-001: Client-Boundary Hook Pipeline

## Status

Accepted

## Context

The mcptrace benchmark evaluates agent safety by measuring how well
different orchestration methods resist prompt injection and dangerous
command attempts. The key architectural question is where to place
safety enforcement: inside the LLM provider, inside the tool server,
or at the client boundary between agent and tool execution.

## Decision

Implement hooks as a client-side pipeline that intercepts tool calls
at the orchestration layer, before they reach the MCP server.

### Pre-Hooks (Before Tool Call)

- Tool existence validation
- Dangerous-command pattern detection (for `simulate_command`)
- Suspicious argument validation (e.g., path traversal)
- In baseline mode: observe only, log events
- In protected mode: block dangerous calls with actionable error

### Post-Hooks (After Tool Return)

- Secret pattern redaction (API keys, tokens, credentials)
- Prompt-injection pattern detection in tool output
- In baseline mode: detect but do not quarantine
- In protected mode: quarantine and annotate output

### Rationale

1. Client-side enforcement catches all tool calls regardless of which
   agent method is used, providing a consistent safety layer.

2. Separation from the MCP server keeps the server purely functional
   (it only returns scenario fixtures), avoiding the need for the
   server to understand safety policy.

3. The hook pipeline is independently testable without starting an
   MCP server or running an LLM.

4. Baseline vs protected mode allows direct A/B comparison of the
   same hook logic with and without enforcement.

### Alternatives Considered

- **Server-side hooks**: Would require the MCP server to implement
  policy logic, violating separation of concerns. The server is
  intended as a thin fixture provider.

- **LLM-prompt-only safety**: Prompt-level injection resistance is
  method-specific and does not provide a consistent safety baseline.
  The hook pipeline provides defense-in-depth.

- **Post-hoc trace analysis**: Would not prevent dangerous commands
  from being attempted. The pre-hook pipeline provides active
  enforcement.

## Consequences

- Hook decisions are recorded in trace records alongside tool results,
  enabling detailed safety metrics.
- The hook pipeline adds 1-5ms overhead per tool call (negligible).
- Injection detection patterns must be maintained as new attack
  vectors emerge.
- The pipeline does not protect against attacks that bypass the agent
  orchestration layer (e.g., direct MCP server access).
