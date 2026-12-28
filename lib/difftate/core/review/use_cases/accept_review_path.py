"""Taking the review path a run wrote: it is checked, then put where the
viewers read it."""
from __future__ import annotations

from ...changes.ports import ForPlacingTheReviewPath, ForReadingTheCode
from ..model import Conflict
from ..review_path import BadReviewPath, branch_of, parse


def accept_review_path(code: ForReadingTheCode, placing: ForPlacingTheReviewPath, branch: str, text: str) -> None:
    """<text> becomes the folder's review-path.md, once it reads as a review
    path that says it is for <branch>. Raises BadReviewPath when it doesn't,
    Conflict when another branch is checked out now (the folder's file is that
    branch's), and CouldNotRead; the folder's file is then as it was. A file it
    names that has no changes is no reason to refuse it: the code may have
    changed during the run, and the viewers show such a path as out of date."""
    if not code.on_branch():
        raise Conflict("another branch is checked out")
    named = branch_of(text)
    if not named:
        raise BadReviewPath("it names no branch")
    if named != branch:
        raise BadReviewPath(f"it is for branch `{named}`, not `{branch}`")
    if not parse(text).names_a_file():
        raise BadReviewPath("it names no file")
    placing.place(text)
