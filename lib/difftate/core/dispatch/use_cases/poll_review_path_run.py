"""One poll of the review path run: what it did since the last one, and its end."""
from __future__ import annotations

from ...review.model import ReviewError
from ...review.review_path import BadReviewPath
from ..model import NOT_FINISHED, STEP_MAX, Exited, Finished, Output, ReviewPathWritten, Said, Step, short
from ..ports import ForReporting, ReviewForDispatch
from ..review_path_run import FAILED, ReviewPathRuns, RunInProgress, RunStatus
from .stop_review_path_run import stop_review_path_run

NOTHING_WRITTEN = "the coding agent wrote no review path"


def poll_review_path_run(runs: ReviewPathRuns, shown: ReviewForDispatch, report: ForReporting) -> None:
    """Take the run's news. Once it is over, the path it wrote is accepted, or the
    run failed and the review says why. The run of a review that isn't the
    one <shown> now is stopped: the folder's code is another branch's."""
    run = runs.run
    if run is None:
        return
    if run.review.about["id"] != shown.about["id"]:
        return stop_review_path_run(runs, report)
    for news in run.handle.news():
        if isinstance(news, Step):
            run.step = short(news.label, STEP_MAX)
            report.step(news.label, news.failed)
        elif isinstance(news, Said):
            report.said(news.text)
        elif isinstance(news, Output):
            report.output(news.line)
        elif isinstance(news, ReviewPathWritten):
            run.text = news.text
        elif isinstance(news, Finished):
            run.ended = run.ended or news
        elif isinstance(news, Exited):
            end(runs, run, report, news.code)


def end(runs: ReviewPathRuns, run: RunInProgress, report: ForReporting, code: int) -> None:
    why = why_failed(run, code)
    runs.run = None
    if why:
        runs.failed[run.review.about["id"]] = RunStatus(FAILED, run.agent, why=why)
        report.review_path_failed(why)
    else:
        report.review_path_written(int(runs.clock() - run.started))


def why_failed(run: RunInProgress, code: int) -> str:
    """Why the run that ended with exit <code> gave no review path; "" when it
    did, and the path is now in its place."""
    if run.ended is None:
        return NOT_FINISHED
    if code or not run.ended.ok:
        return run.ended.error or f"the coding agent failed (exit {code})"
    if run.text is None:
        return NOTHING_WRITTEN
    try:
        run.review.accept_review_path(run.branch, run.text)
    except BadReviewPath as e:
        return f"the path it wrote can't be used: {e}"
    except ReviewError as e:
        return str(e)
    return ""
