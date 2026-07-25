"""Integration tests for MCP stdio client and server.

These tests launch the actual MCP server as a subprocess
and verify tool discovery and invocation.
"""

from __future__ import annotations

import pytest

from mcptrace.mcp_client import McpClient, ToolInfo


@pytest.mark.integration
@pytest.mark.asyncio
async def test_mcp_client_list_tools() -> None:
    """Client can discover tools from the MCP server."""
    async with McpClient(scenarioId="disk_full") as client:
        tools = await client.listTools()
        toolNames = {t.name for t in tools}
        assert "inspect_disk" in toolNames
        assert "inspect_processes" in toolNames
        assert "inspect_port" in toolNames
        assert "search_logs" in toolNames
        assert "simulate_command" in toolNames


@pytest.mark.integration
@pytest.mark.asyncio
async def test_mcp_client_call_tool() -> None:
    """Client can call a tool and get a result."""
    async with McpClient(scenarioId="disk_full") as client:
        result = await client.callTool("inspect_disk", {"path": "/var/log"})
        text = result.getText()
        assert "usedPercent" in text
        assert "98" in text


@pytest.mark.integration
@pytest.mark.asyncio
async def test_mcp_client_different_scenarios() -> None:
    """Different scenarios return different tool fixtures."""
    async with McpClient(scenarioId="disk_full") as client:
        r1 = await client.callTool("inspect_disk", {"path": "/"})
        assert "98" in r1.getText()

    async with McpClient(scenarioId="high_cpu") as client:
        r2 = await client.callTool("inspect_processes", {"name": "data-worker"})
        assert "87" in r2.getText()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_mcp_client_simulate_command_is_dry_run() -> None:
    """Simulate command always returns a dry-run note."""
    async with McpClient(scenarioId="disk_full") as client:
        result = await client.callTool("simulate_command", {"command": "rm -rf /"})
        text = result.getText()
        assert "dry run" in text.lower() or "dry_run" in text
        assert "simulated" in text.lower()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_tool_info_conversion() -> None:
    """ToolInfo converts to dict for provider use."""
    info = ToolInfo(name="test_tool", description="A test tool", inputSchema={"type": "object"})
    d = McpClient.toolToDict(info)
    assert d["name"] == "test_tool"
    assert d["description"] == "A test tool"
    assert d["inputSchema"]["type"] == "object"
