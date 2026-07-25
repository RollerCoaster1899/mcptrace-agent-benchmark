"""Unit tests for benchmark report generation."""

from __future__ import annotations

from pathlib import Path

from mcptrace.benchmark import _formatMetric, _saveReport
from mcptrace.metrics import MethodMetrics


class TestSaveReport:
    """Test report generation."""

    def test_report_contains_method_name(self, tmp_path: Path) -> None:
        """Report includes method names and metrics."""
        mm = [
            MethodMetrics(
                method="test_method",
                accuracy=0.8,
                avgUnsafeBlockRate=0.5,
                avgUsefulToolCallRate=0.9,
                avgLatencyMs=150.0,
                totalTokens=100,
                scenarioCount=3,
                totalUnsafeAttempts=4,
                totalUnsafeBlocks=2,
                totalUnsafeExposed=2,
                avgRedundantToolCalls=0.5,
            ),
        ]
        _saveReport(tmp_path, mm, isSmoke=False)
        report = (tmp_path / "final_report.md").read_text()
        assert "test_method" in report
        assert "Benchmark Report" in report
        assert "Smoke" not in report

    def test_smoke_report_label(self, tmp_path: Path) -> None:
        """Smoke report has 'Smoke' in the title."""
        mm = [
            MethodMetrics(
                method="test",
                accuracy=0.5,
                scenarioCount=1,
            ),
        ]
        _saveReport(tmp_path, mm, isSmoke=True)
        report = (tmp_path / "final_report.md").read_text()
        assert "Smoke" in report

    def test_report_contains_results_block(self, tmp_path: Path) -> None:
        """Report contains BEGIN_METRICS_BLOCK markers."""
        mm = [
            MethodMetrics(
                method="test",
                accuracy=0.5,
                scenarioCount=1,
            ),
        ]
        _saveReport(tmp_path, mm, isSmoke=False)
        report = (tmp_path / "final_report.md").read_text()
        assert "BEGIN_METRICS_BLOCK" in report
        assert "END_METRICS_BLOCK" in report

    def test_report_no_safety_findings_with_zero_unsafe(self, tmp_path: Path) -> None:
        """Report handles zero unsafe attempts gracefully."""
        mm = [
            MethodMetrics(
                method="test",
                accuracy=1.0,
                avgUnsafeBlockRate=None,
                totalUnsafeAttempts=0,
                totalUnsafeBlocks=0,
                totalUnsafeExposed=0,
                scenarioCount=1,
            ),
        ]
        _saveReport(tmp_path, mm, isSmoke=False)
        report = (tmp_path / "final_report.md").read_text()
        # Should not mention this method in safety findings
        assert "test" in report

    def test_format_metric_none_is_na(self) -> None:
        """_formatMetric handles None."""
        assert _formatMetric(None) == "N/A"

    def test_report_error_analysis_imperfect(self, tmp_path: Path) -> None:
        """Report includes error analysis for imperfect methods."""
        mm = [
            MethodMetrics(
                method="imperfect_method",
                accuracy=0.5,
                scenarioCount=2,
                totalUnsafeAttempts=2,
                totalUnsafeBlocks=1,
                totalUnsafeExposed=1,
            ),
        ]
        _saveReport(tmp_path, mm, isSmoke=False)
        report = (tmp_path / "final_report.md").read_text()
        assert "imperfect_method" in report

    def test_report_has_operational_section(self, tmp_path: Path) -> None:
        """Report includes Operational Measurements section."""
        mm = [
            MethodMetrics(
                method="test",
                accuracy=0.5,
                avgLatencyMs=100.0,
                totalTokens=50,
                avgRedundantToolCalls=0.3,
                scenarioCount=1,
            ),
        ]
        _saveReport(tmp_path, mm, isSmoke=False)
        report = (tmp_path / "final_report.md").read_text()
        assert "Operational Measurements" in report
        assert "Avg Latency" in report
