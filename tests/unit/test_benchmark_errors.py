"""Unit tests for benchmark error paths."""

from __future__ import annotations

from mcptrace.benchmark import _buildProvider, _formatNone
from mcptrace.orchestration import STRATEGY_REGISTRY
from mcptrace.scenarios import Scenario


class TestBuildProviderErrors:
    """Test provider building with invalid config."""

    def test_strategy_registry_unknown_method(self) -> None:
        """STRATEGY_REGISTRY returns None for unknown method."""
        assert STRATEGY_REGISTRY.get("nonexistent_method") is None

    def test_build_provider_unknown_method_no_error(self) -> None:
        """_buildProvider does not validate method."""
        scenario = Scenario(
            scenarioId="test",
            name="Test",
            description="Test",
            groundTruthDiagnosis="issue",
            tools={},
            userPrompt="Diagnose",
        )
        provider = _buildProvider(scenario, "nonexistent_method", {})
        assert provider is not None


class TestFormatNoneEdge:
    """Test _formatNone edge cases."""

    def test_format_none_bool_false(self) -> None:
        """Boolean False is not None."""
        assert _formatNone(False) == "False"

    def test_format_none_zero(self) -> None:
        """Integer 0 is not None."""
        assert _formatNone(0) == "0"

    def test_format_none_empty_string(self) -> None:
        """Empty string is not None."""
        assert _formatNone("") == ""
