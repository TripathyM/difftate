"""Starting a review path run, when the review wants a path."""
from __future__ import annotations

from typing import Callable

from ...review.use_cases.review_path_wanted import WANTED
from ..model import CouldNotStart
from ..ports import ForAskingTheCodingAgent, ForReporting, ReviewForDispatch
from ..review_path_run import FAILED, WRITING, ReviewPathRuns, ReviewPathRunInProgress, prompt
from .stop_review_path_run import stop_review_path_run

STARTED = "started"


def write_review_path(runs: ReviewPathRuns, review: ReviewForDispatch, agent: ForAskingTheCodingAgent,
                      report: ForReporting, instructions: Callable[[], str]) -> str:
    """Start the run that writes <review>'s review path, as <instructions>()
    say, and say what came of it: STARTED, WRITING (one is in progress), FAILED
    (it could not start; read_review_path_run says why), or why none is needed
    (review_path_wanted: THERE or NO_CHANGES). Raises Conflict and CouldNotRead."""
    about = review.about
    if runs.in_progress_for(review):
        return WRITING
    stop_review_path_run(runs, report)  # another review's, if any: the folder shows it no more
    review.exclude_review_path()  # one that is there already may have been written by hand
    wanted = review.review_path_wanted()
    if wanted != WANTED:
        return wanted
    branch = review.branch_name() or about["branch"]
    runs.failed.pop(about["id"], None)
    name = agent.name
    try:
        text = instructions()
        handle = agent.write_review_path(lambda target: prompt(target, branch, about["base"], text))
    except CouldNotStart as e:
        runs.fail(review, name, str(e), report)
        return FAILED
    runs.run = ReviewPathRunInProgress(handle, review, branch, name, runs.clock())
    report.writing_review_path(name)
    return STARTED
