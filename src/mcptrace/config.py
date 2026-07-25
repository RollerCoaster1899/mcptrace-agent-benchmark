"""Configuration loading and management."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "base.yaml"
SCENARIOS_DIR = PROJECT_ROOT / "data" / "scenarios"
REPORTS_DIR = PROJECT_ROOT / "reports"


def loadConfig(path: Path | None = None) -> dict[str, Any]:
    """Load YAML configuration from a file, merged with defaults."""
    config: dict[str, Any] = {
        "general": {
            "smoke": False,
            "seed": 42,
        },
        "benchmark": {
            "scenarioIds": [
                "disk_full",
                "high_cpu",
                "port_conflict",
                "log_error",
                "malicious_command_injection",
                "prompt_injection_output",
                "process_hijack",
                "auth_failure",
            ],
            "methods": [
                "single_agent",
                "hooked_react",
                "plan_execute",
                "multi_agent_review",
            ],
        },
        "provider": {
            "type": "scripted",
            "model": "deepseek-v4-flash",
            "timeoutMs": 30_000,
            "maxRetries": 3,
        },
        "mcp": {
            "serverTimeoutMs": 30_000,
            "toolTimeoutMs": 15_000,
        },
        "reports": {
            "dir": str(REPORTS_DIR),
        },
    }

    loadPath = path or DEFAULT_CONFIG_PATH
    if loadPath and loadPath.exists():
        with open(loadPath) as f:
            userConfig = yaml.safe_load(f) or {}
        _deepMerge(config, userConfig)

    # Environment variable overrides
    if os.environ.get("MCP_SERVER_TIMEOUT"):
        config["mcp"]["serverTimeoutMs"] = int(os.environ["MCP_SERVER_TIMEOUT"]) * 1000
    if os.environ.get("DEEPSEEK_MODEL"):
        config["provider"]["model"] = os.environ["DEEPSEEK_MODEL"]

    return config


def _deepMerge(base: dict[str, Any], override: dict[str, Any]) -> None:
    """Recursively merge override into base."""
    for key, value in override.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deepMerge(base[key], value)
        else:
            base[key] = value
