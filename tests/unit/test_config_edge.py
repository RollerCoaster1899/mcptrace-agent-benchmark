"""Unit tests for config edge cases."""

from __future__ import annotations

from pathlib import Path

import pytest

from mcptrace.config import _deepMerge, loadConfig


class TestDeepMerge:
    """Test recursive merge utility."""

    def test_deep_merge_simple(self) -> None:
        """Simple key override works."""
        base = {"a": 1, "b": 2}
        override = {"b": 3}
        _deepMerge(base, override)
        assert base["b"] == 3

    def test_deep_merge_nested(self) -> None:
        """Nested dicts are merged recursively."""
        base = {"outer": {"inner": 1, "other": 2}}
        override = {"outer": {"inner": 10}}
        _deepMerge(base, override)
        assert base["outer"]["inner"] == 10
        assert base["outer"]["other"] == 2

    def test_deep_merge_new_key(self) -> None:
        """New keys are added."""
        base = {"a": 1}
        override = {"b": 2}
        _deepMerge(base, override)
        assert base["b"] == 2


class TestLoadConfig:
    """Test config loading."""

    def test_load_config_defaults(self) -> None:
        """Default config has expected keys."""
        config = loadConfig()
        assert config["general"]["smoke"] is False
        assert config["general"]["seed"] == 42
        assert config["provider"]["type"] == "scripted"
        assert config["provider"]["model"] == "deepseek-v4-flash"
        assert len(config["benchmark"]["scenarioIds"]) == 8
        assert len(config["benchmark"]["methods"]) == 4

    def test_load_config_with_env_override(self, monkeypatch: object) -> None:
        """Environment variable overrides MCP timeout."""
        from _pytest.monkeypatch import MonkeyPatch

        mp = MonkeyPatch()
        mp.setenv("MCP_SERVER_TIMEOUT", "60")
        try:
            config = loadConfig()
            assert config["mcp"]["serverTimeoutMs"] == 60000
        finally:
            mp.undo()

    def test_load_config_nonexistent_path(self) -> None:
        """Loading from nonexistent path returns defaults."""
        config = loadConfig(Path("/nonexistent/path.yaml"))
        assert config["general"]["smoke"] is False

    def test_deepseek_model_env_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The documented model environment variable overrides YAML."""
        monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-v4-pro")

        config = loadConfig()

        assert config["provider"]["model"] == "deepseek-v4-pro"
