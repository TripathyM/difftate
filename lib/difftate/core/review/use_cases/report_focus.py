"""Reporting the reviewer's focus: the file they have open in a viewer, or
none (idle, away, or reading threads). The feedback reads the time per file
from these facts (GLOSSARY.md, Focus)."""
from __future__ import annotations

from typing import Optional

from ...changes.ports import ForReadingTheCode
from ..model import FocusChanged, Review
from ..ports import ForKeepingTheReview, ForRecordingReviewHistory


def report_focus(store: ForKeepingTheReview, code: ForReadingTheCode, history: ForRecordingReviewHistory,
                 file: Optional[str], by: Optional[str] = None) -> FocusChanged:
    """The reviewer <by> has <file> open now (None: none). Raises NotFound for
    a file not in the changeset, Conflict for a file while another branch is
    checked out, and CouldNotRead when the changeset can't be read; nothing is
    kept then. None reads no code."""
    review = Review.from_events(store.load())
    on_branch = code.on_branch()
    changed = code.diff_hashes() if file is not None and on_branch else {}
    events = review.report_focus(file, changed, on_branch, by)
    store.append(events)
    history.record(events)
    return events[0]
