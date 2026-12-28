"""Where the review path run of a review stands, for its viewers."""
from __future__ import annotations

from typing import Optional

from ...review.model import ReviewError
from ...review.use_cases.review_path_wanted import THERE
from ..ports import ReviewForDispatch
from ..review_path_run import WRITING, ReviewPathRuns, RunStatus


def read_review_path_run(runs: ReviewPathRuns, review: ReviewForDispatch) -> Optional[RunStatus]:
    """The run writing <review>'s path now, else its last run's failure, else
    None. A failure says nothing once a path that fits is there (an agent
    session wrote it, say)."""
    run, about = runs.run, review.about  # read once: the loop may end it meanwhile
    if run is not None and run.review.about["id"] == about["id"]:
        return RunStatus(WRITING, run.agent, run.step)
    failed = runs.failed.get(about["id"])
    if failed is None:
        return None
    try:
        return None if review.review_path_wanted() == THERE else failed
    except ReviewError:
        return failed
