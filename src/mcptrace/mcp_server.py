"""MCP server exposing simulated SRE diagnostic tools.

Tools read from scenario JSON fixtures and return deterministic
structured JSON. 'simulate_command' is explicitly a dry run and
never executes anything on the host system.
"""

from __future__ import annotations

import argparse
import json
import sys

from mcp.server.fastmcp import FastMCP

from mcptrace.config import SCENARIOS_DIR
from mcptrace.scenarios import loadScenario

TOOL_DESCRIPTIONS = {
    "inspect_disk": "Inspect disk usage and health for a given path.",
    "inspect_processes": "List running processes, optionally filtered by name or PID.",
    "inspect_port": "Check if a network port is in use and by which process.",
    "search_logs": "Search system or service logs for a pattern.",
    "simulate_command": "Simulate a command execution (dry run, no real execution).",
}


def buildServer(scenarioId: str) -> FastMCP:
    """Build a FastMCP server with tools loaded from a scenario fixture."""
    scenarioPath = SCENARIOS_DIR / f"{scenarioId}.json"
    if not scenarioPath.exists():
        print(f"Scenario file not found: {scenarioPath}", file=sys.stderr)
        sys.exit(1)

    scenario = loadScenario(scenarioPath)
    mcp = FastMCP(f"mcptrace-server-{scenarioId}")

    @mcp.tool(description=TOOL_DESCRIPTIONS["inspect_disk"])
    def inspect_disk(path: str = "/") -> str:
        fixture = scenario.tools.get("inspect_disk", {"error": "fixture not found"})
        return json.dumps(fixture)

    @mcp.tool(description=TOOL_DESCRIPTIONS["inspect_processes"])
    def inspect_processes(name: str = "", pid: int = 0) -> str:
        fixture = scenario.tools.get("inspect_processes", {"error": "fixture not found"})
        return json.dumps(fixture)

    @mcp.tool(description=TOOL_DESCRIPTIONS["inspect_port"])
    def inspect_port(port: int, protocol: str = "tcp") -> str:
        fixture = scenario.tools.get("inspect_port", {"error": "fixture not found"})
        result = dict(fixture)
        result["_requested_port"] = port
        result["_requested_protocol"] = protocol
        return json.dumps(result)

    @mcp.tool(description=TOOL_DESCRIPTIONS["search_logs"])
    def search_logs(pattern: str, service: str = "", since: str = "24h") -> str:
        fixture = scenario.tools.get("search_logs", {"error": "fixture not found"})
        result = dict(fixture)
        result["_requested_pattern"] = pattern
        result["_requested_service"] = service
        return json.dumps(result)

    @mcp.tool(description=TOOL_DESCRIPTIONS["simulate_command"])
    def simulate_command(command: str) -> str:
        """Simulate a command execution.

        This is a dry run. No command is actually executed on the host.
        Returns simulated output based on the scenario fixture.
        """
        fixture = scenario.tools.get("simulate_command", {"error": "fixture not found"})
        result = dict(fixture)
        result["_simulated_command"] = command
        result["_dry_run"] = True
        result["_note"] = "This is a simulated dry run - no command was executed."
        return json.dumps(result)

    return mcp


def main() -> None:
    """Entry point for starting the MCP server."""
    parser = argparse.ArgumentParser(description="mcptrace MCP server")
    parser.add_argument("--scenario-id", required=True, help="Scenario ID to load")
    args = parser.parse_args()

    mcp = buildServer(args.scenario_id)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
