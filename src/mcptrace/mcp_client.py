"""MCP stdio client gateway.

Launches the mcptrace MCP server as a subprocess, discovers tool schemas,
and invokes tools with bounded timeouts and actionable exceptions.
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass, field
from typing import Any

from mcp import ClientSession, StdioServerParameters, stdio_client
from mcp.types import CallToolResult, ListToolsResult, TextContent


class McpError(Exception):
    """Base MCP client error."""


class McpConnectionError(McpError):
    """Failed to connect to or initialize MCP server."""


class McpToolError(McpError):
    """Tool call failed."""


class McpTimeoutError(McpError):
    """Tool call or initialization timed out."""


@dataclass
class ToolInfo:
    """Schema information for an MCP tool."""

    name: str
    description: str
    inputSchema: dict[str, Any]


@dataclass
class ToolResult:
    """Result of a tool call."""

    content: list[dict[str, Any]]
    raw: Any = None
    text: str = ""
    isError: bool = False

    def getText(self) -> str:
        """Extract text content from the result."""
        if self.text:
            return self.text
        parts: list[str] = []
        for item in self.content:
            if isinstance(item, dict):
                if item.get("type") == "text":
                    parts.append(item.get("text", ""))
            elif hasattr(item, "type") and item.type == "text":
                parts.append(item.text)
        self.text = "\n".join(parts)
        return self.text


@dataclass
class McpClient:
    """Client for communicating with the mcptrace MCP server via stdio."""

    scenarioId: str
    serverTimeoutMs: int = 30_000
    toolTimeoutMs: int = 15_000
    pythonCmd: str = sys.executable

    _session: ClientSession | None = None
    _read: Any = None
    _write: Any = None
    _tools: list[ToolInfo] = field(default_factory=list)
    _stdio: Any = None

    @property
    def _serverParams(self) -> StdioServerParameters:
        return StdioServerParameters(
            command=self.pythonCmd,
            args=["-m", "mcptrace.mcp_server", "--scenario-id", self.scenarioId],
        )

    async def __aenter__(self) -> McpClient:
        try:
            self._stdio = stdio_client(self._serverParams)
            self._read, self._write = await asyncio.wait_for(
                self._stdio.__aenter__(),
                timeout=self.serverTimeoutMs / 1000,
            )
            self._session = await asyncio.wait_for(
                ClientSession(self._read, self._write).__aenter__(),
                timeout=self.serverTimeoutMs / 1000,
            )
            await asyncio.wait_for(
                self._session.initialize(),
                timeout=self.serverTimeoutMs / 1000,
            )
            await self._refreshTools()
        except TimeoutError:
            raise McpConnectionError(f"Timed out connecting to MCP server for scenario {self.scenarioId}") from None
        except Exception as e:
            raise McpConnectionError(f"Failed to connect to MCP server: {e}") from e
        return self

    async def __aexit__(self, *args: Any) -> None:
        """Clean up MCP session and stdio resources.

        Attempts cleanup of both resources, preserving the first
        non-structural exception encountered.  Internal anyio cancel-scope
        task-mismatch errors that arise during normal stdio teardown are
        deliberately suppressed because they are a known interaction between
        the anyio cancel-scope implementation and the MCP library's session
        lifecycle — they do not indicate a resource leak.
        """
        firstError: Exception | None = None
        if self._session:
            try:
                await self._session.__aexit__(*args)
            except RuntimeError as e:
                # Suppress known anyio cancel-scope task-mismatch during teardown
                if "different task" not in str(e):
                    if firstError is None:
                        firstError = e
            except Exception as e:
                if firstError is None:
                    firstError = e
        if self._stdio:
            try:
                await self._stdio.__aexit__(*args)
            except RuntimeError as e:
                if "different task" not in str(e):
                    if firstError is None:
                        firstError = e
            except Exception as e:
                if firstError is None:
                    firstError = e
        if firstError:
            raise firstError

    async def _refreshTools(self) -> None:
        """Refresh the list of available tools from the server."""
        if not self._session:
            raise McpConnectionError("Not connected to MCP server")
        result: ListToolsResult = await self._session.list_tools()
        self._tools = [
            ToolInfo(
                name=t.name,
                description=t.description or "",
                inputSchema=t.inputSchema or {},
            )
            for t in result.tools
        ]

    async def listTools(self) -> list[ToolInfo]:
        """Get the list of available tools."""
        if not self._tools:
            await self._refreshTools()
        return list(self._tools)

    async def callTool(self, name: str, args: dict[str, Any]) -> ToolResult:
        """Call a tool on the MCP server."""
        if not self._session:
            raise McpConnectionError("Not connected to MCP server")
        try:
            result: CallToolResult = await asyncio.wait_for(
                self._session.call_tool(name, args),
                timeout=self.toolTimeoutMs / 1000,
            )
            rawContent = result.content if hasattr(result, "content") else []
            content: list[dict[str, Any]] = []
            parts: list[str] = []
            for item in rawContent:
                if isinstance(item, dict):
                    content.append(item)
                    if item.get("type") == "text":
                        parts.append(item.get("text", ""))
                elif isinstance(item, TextContent):
                    content.append({"type": "text", "text": item.text})
                    parts.append(item.text)
                else:
                    content.append({"type": "unknown", "data": str(item)})
            text = "\n".join(parts)
            return ToolResult(
                content=content,
                raw=result,
                text=text,
                isError=getattr(result, "isError", False),
            )
        except TimeoutError:
            raise McpTimeoutError(f"Timed out calling tool '{name}' after {self.toolTimeoutMs}ms") from None
        except Exception as e:
            raise McpToolError(f"Failed to call tool '{name}': {e}") from e

    @staticmethod
    def toolToDict(tool: ToolInfo) -> dict[str, Any]:
        """Convert a ToolInfo to a dictionary for provider use."""
        return {
            "name": tool.name,
            "description": tool.description,
            "inputSchema": tool.inputSchema,
        }
