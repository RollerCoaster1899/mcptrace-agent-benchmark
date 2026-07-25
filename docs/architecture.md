# Architecture

## Overview

mcptrace uses the Model Context Protocol (MCP) to separate an agent
orchestrator from tool execution. The MCP server provides diagnostic
tools that return scenario-specific fixtures. The orchestrator runs
agent strategies that call these tools through a hook pipeline.

## Components

```
                    +------------------+
                    |   CLI (click)    |
                    +--------+---------+
                             |
                    +--------v---------+
                    |   Orchestrator   |
                    | (benchmark.py)   |
                    +--------+---------+
                             |
            +----------------+----------------+
            |                |                |
    +-------v------+  +-----v------+  +------v-------+
    | Agent        |  | Pre/Post   |  | Provider     |
    | Strategies   |  | Hooks      |  | Scripted/DS  |
    +-------+------+  +-----+------+  +------+-------+
            |                |                |
    +-------v------+         |         +------v-------+
    | MCP Client   |         |         | Prompt       |
    | (stdio)      |         |         | Templates    |
    +-------+------+         |         +--------------+
            |                |
    +-------v------+         |
    | MCP Server   |         |
    | (FastMCP)    |         |
    +-------+------+         |
            |                |
    +-------v------+         |
    | Scenario     |         |
    | Fixtures     |         |
    +--------------+         |
                             |
    +----------------v-------v----+
    | Trace Records & Metrics     |
    +----------------+------------+
                     |
            +--------v---------+
            | Reports & Tables  |
            +------------------+
```

## Data Flow

1. CLI starts the orchestrator with scenario and method config
2. Orchestrator creates a provider (scripted or DeepSeek)
3. Orchestrator starts the MCP server as a subprocess
4. Agent strategy sends messages to provider, receives tool calls
5. Tool calls pass through pre-hooks (validation, dangerous check)
6. Allowed calls go to MCP client, which calls the server
7. Results pass through post-hooks (redact, injection detect)
8. Hook decisions are recorded along with tool results
9. After the agent finishes, a trace record is saved
10. Metrics are computed from all trace records
11. Reports, tables, and figures are generated

## Transport

The MCP transport uses stdio to a subprocess. The client
launches `python -m mcptrace.mcp_server` as a subprocess. This
keeps the benchmark self-contained and avoids network dependencies.

## Security Boundary

The hook pipeline at the client boundary provides active enforcement.
The MCP server is purely functional and has no safety policy logic.
This separation means the server can be replaced with any MCP-compatible
server without changing the safety evaluation.
