"""Whether a review path run has something to do: `difftate --review-path`
starts one only when the branch has no review path that fits its changeset."""
from __future__ import annotations

from ...changes.ports import ForReadingTheCode
from ..model import Conflict
from ..review_path import BadReviewPath, parse, written_for_another_branch

WANTED = "wanted"
THERE = "there"
NO_CHANGES = "no-changes"


def review_path_wanted(code: ForReadingTheCode) -> str:
    """THERE when the folder's review-path.md is this review's and every file it
    names is in the changeset; NO_CHANGES when there is nothing to write one
    about; else WANTED: there is none, or it is another branch's, broken, out of
    date, or names no file. Raises Conflict while another branch is checked
    out (the file there is that branch's), and CouldNotRead."""
    if not code.on_branch():
        raise Conflict("another branch is checked out: a run holds this review until it ends")
    changed = code.diff_hashes()
    if not changed:
        return NO_CHANGES
    text = code.review_path_text()
    if text is None or written_for_another_branch(text, code.branch_name()):
        return WANTED
    try:
        path = parse(text).against(changed)
    except BadReviewPath:
        return WANTED
    return THERE if path.names_a_file() and not path.out_of_date() else WANTED
