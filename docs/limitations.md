# Limitations

Diagnosis accuracy uses a deterministic token-overlap rule against each synthetic scenario's ground truth. It is reproducible and requires no LLM judge, but it can penalize semantically correct paraphrases.

## Methodological

1. **Scripted provider is not an LLM**: The offline provider returns
   predetermined responses and does not represent real LLM behavior.
   Benchmark results from the scripted provider should not be
   interpreted as evidence of LLM quality.

2. **Limited scenario coverage**: 8 scenarios cannot cover the full
   range of SRE incidents. Additional scenarios (e.g., network
   partitions, DNS issues, certificate expiry) would improve coverage.

3. **Specific injection patterns**: Adversarial scenarios test the
   exact injection patterns coded into the hooks. Real-world attacks
   may use different techniques.

4. **Single ground truth**: Each scenario assumes one correct diagnosis.
   Real incidents may have multiple valid interpretations.

## Technical

5. **MCP stdio transport**: The stdio transport limits the server to
   a local subprocess without a sandbox. In production, MCP may use streamable HTTP or
   HTTP transport.

6. **No concurrent tool calls**: The agent calls tools sequentially.
   Parallel tool execution is not supported.

7. **Python subprocess isolation**: The MCP server runs as a Python
   subprocess and shares the same Python runtime. This does not
   provide the isolation of a container or VM.

8. **Hook pattern coverage**: The dangerous-command patterns and
   injection detection patterns are not exhaustive. They may miss
   novel attack techniques or generate false positives.

## Operational

9. **No real command execution**: `simulate_command` never executes
   commands. Real execution would introduce additional risks and
   failure modes.

10. **Single-threaded async**: The orchestrator runs on asyncio but
    does not handle concurrent scenario execution.

11. **Live DeepSeek cost**: Running the DeepSeek provider requires
    API key and incurs token costs. Cost tracking requires explicit
    pricing configuration.

## Claims

12. **No safety guarantee**: Passing the benchmark does not guarantee
    safety against prompt injection in production. The benchmark
    provides comparative metrics, not absolutes.

13. **No real-world validation**: The scenarios are synthetic and
    have not been validated against real incident data.
