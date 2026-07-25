"""Unit tests for MCP client ToolResult and McpError classes."""

from __future__ import annotations

from mcptrace.mcp_client import (
    McpConnectionError,
    McpError,
    McpTimeoutError,
    McpToolError,
    ToolInfo,
    ToolResult,
)


class TestToolResult:
    """Test ToolResult.getText behavior."""

    def test_get_text_from_text_field(self) -> None:
        """getText returns the text field if set."""
        tr = ToolResult(
            content=[],
            raw=None,
            text="explicit text",
            isError=False,
        )
        assert tr.getText() == "explicit text"

    def test_get_text_from_content_dict(self) -> None:
        """getText extracts text from dict content items."""
        tr = ToolResult(
            content=[{"type": "text", "text": "hello"}, {"type": "text", "text": "world"}],
            raw=None,
        )
        text = tr.getText()
        assert "hello" in text
        assert "world" in text

    def test_get_text_from_non_text_content(self) -> None:
        """getText skips non-text content items."""
        tr = ToolResult(
            content=[{"type": "image", "data": "abc"}, {"type": "text", "text": "only text"}],
            raw=None,
        )
        assert tr.getText() == "only text"

    def test_get_text_empty_content(self) -> None:
        """getText returns empty string for no content."""
        tr = ToolResult(content=[], raw=None)
        assert tr.getText() == ""


class TestToolInfo:
    """Test ToolInfo creation."""

    def test_tool_info_with_description(self) -> None:
        """ToolInfo stores description."""
        info = ToolInfo(name="test", description="A test tool", inputSchema={"type": "object"})
        assert info.description == "A test tool"

    def test_tool_info_empty_input_schema(self) -> None:
        """ToolInfo handles empty input schema."""
        info = ToolInfo(name="test", description="desc", inputSchema={})
        assert info.inputSchema == {}


class TestMcpErrors:
    """Test MCP error classes."""

    def test_mcp_error_is_base(self) -> None:
        """McpError is the base exception."""
        assert issubclass(McpConnectionError, McpError)
        assert issubclass(McpTimeoutError, McpError)
        assert issubclass(McpToolError, McpError)

    def test_mcp_connection_error_message(self) -> None:
        """Connection error preserves message."""
        e = McpConnectionError("connection failed")
        assert str(e) == "connection failed"

    def test_mcp_tool_error_message(self) -> None:
        """Tool error preserves message."""
        e = McpToolError("tool failed")
        assert str(e) == "tool failed"
