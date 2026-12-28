"""Stopping the review path run in progress: the watcher stops, or the folder
shows another review."""
from __future__ import annotations

from ..ports import ForReporting
from ..review_path_run import ReviewPathRuns

MOVED = "another branch or base was checked out or shown before it finished"


def stop_review_path_run(runs: ReviewPathRuns, report: ForReporting, why: str = MOVED) -> None:
    """Stop the run and everything it started; what it wrote is dropped, and
    its review says <why> it failed."""
    run = runs.run
    if run is None:
        return
    run.handle.stop()
    run.handle.news()  # its last: the run is over, and its folder goes
    runs.fail(run.review, run.agent, why, report)
