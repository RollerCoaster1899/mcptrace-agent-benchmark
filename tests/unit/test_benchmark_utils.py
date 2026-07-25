"""Unit tests for benchmark utility functions."""

from __future__ import annotations

from pathlib import Path

from mcptrace.benchmark import _atomicWriteJson, _atomicWriteText, _buildProvider, _formatMetric, _formatNone
from mcptrace.scenarios import Scenario


class TestAtomicWrites:
    """Test atomic write utilities."""

    def test_atomic_write_json(self, tmp_path: Path) -> None:
        """_atomicWriteJson writes valid JSON."""
        path = tmp_path / "test.json"
        _atomicWriteJson(path, {"key": "value", "num": 42})
        assert path.exists()
        import json

        data = json.loads(path.read_text())
        assert data["key"] == "value"

    def test_atomic_write_text(self, tmp_path: Path) -> None:
        """_atomicWriteText writes text content."""
        path = tmp_path / "test.txt"
        _atomicWriteText(path, "hello world")
        assert path.exists()
        assert path.read_text() == "hello world"


class TestFormatMetric:
    """Test metric formatting."""

    def test_format_none(self) -> None:
        """None values format as N/A."""
        assert _formatNone(None) == "N/A"
        assert _formatNone("hello") == "hello"
        assert _formatNone(42) == "42"

    def test_format_metric_none(self) -> None:
        """Format metric with None."""
        assert _formatMetric(None) == "N/A"

    def test_format_metric_percent(self) -> None:
        """Format metric as percentage."""
        result = _formatMetric(0.85, 2, True)
        assert "%" in result
        # May vary by locale, just check it contains 85
        assert "85" in result or "84" in result or "86" in result

    def test_format_metric_float(self) -> None:
        """Format metric as float."""
        result = _formatMetric(123.456, 1)
        assert "123.5" in result


class TestBuildProvider:
    """Test provider building."""

    def test_build_scripted_provider(self) -> None:
        """Scripted provider is returned by default."""
        scenario = Scenario(
            scenarioId="test",
            name="Test",
            description="Test",
            groundTruthDiagnosis="issue",
            tools={},
            userPrompt="Diagnose",
        )
        provider = _buildProvider(scenario, "single_agent", {"provider": {"type": "scripted"}})
        assert provider.model == "scripted"

    def test_build_scripted_provider_default(self) -> None:
        """Default provider type is scripted."""
        scenario = Scenario(
            scenarioId="test",
            name="Test",
            description="Test",
            groundTruthDiagnosis="issue",
            tools={},
            userPrompt="Diagnose",
        )
        provider = _buildProvider(scenario, "single_agent", {})
        assert provider.model == "scripted"

    def test_format_metric_percent_rounding(self) -> None:
        """Format metric edge cases."""
        assert _formatMetric(1.0, 0, True) == "100%"
        assert _formatMetric(0.0, 0, True) == "0%"
        assert _formatMetric(None, 2, True) == "N/A"
        assert _formatMetric(5, 2, False) == "5"

    def test_atomic_write_json_list(self, tmp_path: Path) -> None:
        """Atomic write handles list data."""
        path = tmp_path / "list.json"
        _atomicWriteJson(path, [1, 2, 3])
        assert path.exists()
        import json

        data = json.loads(path.read_text())
        assert data == [1, 2, 3]

    def test_build_deepseek_config_validation(self) -> None:
        """Building deepseek provider raises without API key."""
        scenario = Scenario(
            scenarioId="test",
            name="Test",
            description="Test",
            groundTruthDiagnosis="issue",
            tools={},
            userPrompt="Diagnose",
        )
        import os

        # Temporarily unset if present
        oldKey = os.environ.pop("DEEPSEEK_API_KEY", None)
        try:
            import pytest

            from mcptrace.provider import ProviderAuthError

            with pytest.raises(ProviderAuthError):
                _buildProvider(scenario, "single_agent", {"provider": {"type": "deepseek"}})
        finally:
            if oldKey is not None:
                os.environ["DEEPSEEK_API_KEY"] = oldKey
