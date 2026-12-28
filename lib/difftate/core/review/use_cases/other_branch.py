"""Whose review path the folder has: git ignores review-path.md, so it stays
when another branch is checked out."""
from __future__ import annotations

from typing import Optional

from ...changes.ports import ForReadingTheCode
from ..review_path import branch_of


def other_branch(text: str, code: ForReadingTheCode) -> Optional[str]:
    """The branch the review path <text> was written for, when that isn't the
    review's: the path is then not this review's. None when it is the review's,
    or when the text or the review names no branch. The names are compared
    exactly."""
    named, own = branch_of(text), code.branch_name()
    return named if named and own and named != own else None
