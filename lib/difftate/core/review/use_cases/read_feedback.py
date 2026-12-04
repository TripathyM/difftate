"""Reading the feedback: where the reviewer's time went in the review, from
its focus events, beside the review path's estimates (GLOSSARY.md, Focus)."""
from __future__ import annotations

from typing import Optional

from ...changes.ports import ForReadingTheCode
from ..feedback import Feedback, feedback
from ..model import Conflict, _now
from ..ports import ForKeepingTheReview, ForRecordingReviewHistory
from ..review_path import BadReviewPath
from .read_review_path import read_review_path


def read_feedback(store: ForKeepingTheReview, code: ForReadingTheCode, history: ForRecordingReviewHistory,
                  now: Optional[str] = None) -> Feedback:
    """The feedback on the review at <now> (default: now). A broken
    review-path.md counts as none: the time is still shown. Raises Conflict
    while another branch is checked out (the changeset on disk isn't this
    review's), and CouldNotRead when the changeset can't be read."""
    if not code.on_branch():
        raise Conflict("another branch is checked out: the watcher moves to its review "
                       "once the run in progress ends")
    try:
        path = read_review_path(store, code, history)
    except BadReviewPath:
        path = None
    return feedback(store.load(), path, list(code.diff_hashes()), now or _now())
