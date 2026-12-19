"""Regression coverage for publishing summary output."""

from io import StringIO

from rich.console import Console

from src.utils.progress_tracker import OperationResult, ProgressTracker


def test_summary_handles_numeric_article_ids_with_partial_failures():
    output = StringIO()
    tracker = ProgressTracker(console=Console(file=output, width=160))
    tracker.add_result(OperationResult(
        title="Kiro Crew", platform="devto", action="updated",
        success=True, article_id=123456,
    ))
    tracker.add_result(OperationResult(
        title="Kiro Crew", platform="hashnode", action="failed",
        success=False, error_message="API access denied",
    ))

    tracker.print_summary()

    summary = output.getvalue()
    assert "devto: 123456" in summary
    assert "hashnode: API access denied" in summary
    assert "Completed with 1 failures" in summary
