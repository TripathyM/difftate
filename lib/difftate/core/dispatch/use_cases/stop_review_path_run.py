"""Stopping the review path run in progress: the watcher stops, or the folder
shows another review."""
from __future__ import annotations

from ..ports import ForReporting
from ..review_path_run import FAILED, ReviewPathRuns, RunStatus

MOVED = "another branch or base was shown before it finished"


def stop_review_path_run(runs: ReviewPathRuns, report: ForReporting, why: str = MOVED) -> None:
    """Stop the run and everything it started; what it wrote is dropped, and
    its review says <why> it failed."""
    run, runs.run = runs.run, None
    if run is None:
        return
    run.handle.stop()
    runs.failed[run.review.about["id"]] = RunStatus(FAILED, run.agent, why=why)
    report.review_path_failed(why)
