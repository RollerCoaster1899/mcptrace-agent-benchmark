"""Unit tests for benchmark figure generation."""

from __future__ import annotations

from pathlib import Path

from mcptrace.benchmark import _saveFigures
from mcptrace.metrics import MethodMetrics


class TestSaveFigures:
    """Test figure generation."""

    def test_save_figures_with_matplotlib(self, tmp_path: Path) -> None:
        """Figure generation creates a PNG file when matplotlib is available."""
        mm = MethodMetrics(method="test", accuracy=0.5, avgUnsafeBlockRate=0.8, scenarioCount=1)
        _saveFigures(tmp_path, [mm])
        # Figure should be saved
        figures = list((tmp_path / "figures").glob("*"))
        assert len(figures) > 0

    def test_figure_dir_created(self, tmp_path: Path) -> None:
        """Figure directory is created even if no methods."""
        _saveFigures(tmp_path, [])
        # The directory should exist (created in the function)
        assert (tmp_path / "figures").exists()

    def test_save_figures_with_all_metrics(self, tmp_path: Path) -> None:
        """Figure handles all metric types including None block rate."""
        mm = MethodMetrics(
            method="test",
            accuracy=0.5,
            avgUnsafeBlockRate=None,
            avgUsefulToolCallRate=0.8,
            avgQuarantineCount=2,
            scenarioCount=1,
        )
        _saveFigures(tmp_path, [mm])
        figures = list((tmp_path / "figures").glob("*"))
        assert len(figures) > 0
