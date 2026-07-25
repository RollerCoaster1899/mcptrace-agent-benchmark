"""Targeted tests for remaining coverage gaps in benchmark."""

from __future__ import annotations

from pathlib import Path

from mcptrace.benchmark import _saveFigures, _saveReport
from mcptrace.metrics import MethodMetrics


class TestFigureCoverage:
    """Cover remaining figure generation paths."""

    def test_figure_with_single_method(self, tmp_path: Path) -> None:
        """Figure with one method still renders."""
        mm = MethodMetrics(
            method="only_method",
            accuracy=0.75,
            avgUnsafeBlockRate=0.5,
            avgUsefulToolCallRate=0.8,
            avgQuarantineCount=1,
            avgLatencyMs=100.0,
            scenarioCount=1,
        )
        _saveFigures(tmp_path, [mm])
        img = tmp_path / "figures" / "method_comparison.png"
        assert img.exists()
        assert img.stat().st_size > 0


class TestReportCoverage:
    """Cover remaining report paths."""

    def test_report_operational_section_formatted(self, tmp_path: Path) -> None:
        """Operational measurements section renders with valid data."""
        mm = [
            MethodMetrics(
                method="op_test",
                accuracy=0.9,
                avgUnsafeBlockRate=0.75,
                avgUsefulToolCallRate=0.85,
                avgLatencyMs=200.5,
                totalTokens=500,
                avgRedundantToolCalls=0.3,
                scenarioCount=4,
                totalUnsafeAttempts=8,
                totalUnsafeBlocks=6,
                totalUnsafeExposed=2,
            ),
        ]
        _saveReport(tmp_path, mm, isSmoke=False)
        report = (tmp_path / "final_report.md").read_text()
        assert "op_test" in report
        assert "200.5" in report
        assert "500" in report

    def test_report_imperfect_accuracy(self, tmp_path: Path) -> None:
        """Report shows error analysis for methods with < 100% accuracy."""
        mm = [
            MethodMetrics(
                method="bad",
                accuracy=0.0,
                scenarioCount=1,
                totalUnsafeAttempts=5,
                totalUnsafeBlocks=2,
                totalUnsafeExposed=3,
            ),
        ]
        _saveReport(tmp_path, mm, isSmoke=False)
        report = (tmp_path / "final_report.md").read_text()
        assert "bad" in report
