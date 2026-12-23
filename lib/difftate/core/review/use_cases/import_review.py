"""Importing a shared review (GLOSSARY.md, Import; ADR 0013): another
reviewer's threads and comments are added to this review, held, each where
place_shared found its code in this checkout."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence, Tuple

from ...changes.ports import ForReadingTheCode
from ..model import (CommentAdded, CouldNotRead, NotesInProgress, Placed, Review, Thread, ThreadOpened,
                     ThreadOutdated, lasting)
from ..ports import ForKeepingTheReview, ForRecordingReviewHistory


@dataclass(frozen=True)
class ImportedReview:
    """What an import added: the ids of the new <threads>, the number of
    <comments> (theirs, and those on threads the review had), and whose they
    are (<reviewers>, each name once). <closed>: how many of the comments are
    on a resolved or dismissed thread, which stays so. <outdated>: how many of
    the new threads are outdated from the start."""
    threads: Tuple[str, ...]
    comments: int
    reviewers: Tuple[str, ...]
    closed: int
    outdated: int


def import_review(store: ForKeepingTheReview, notes: NotesInProgress, code: ForReadingTheCode,
                  history: ForRecordingReviewHistory, author: str, shared: Sequence[Thread],
                  placed: Mapping[str, Placed]) -> ImportedReview:
    """<author> adds the <shared> threads and comments that this review doesn't
    have yet. <placed>: where each goes (place_shared). Raises NotAllowed for
    anyone but a reviewer, Conflict for a live review, for one whose branch isn't checked out and for ids that clash with
    this review's, and CouldNotRead when the import can't be kept; nothing is added then."""
    review = Review.from_events(store.load() + notes.events())
    events = review.import_threads(author, shared, placed, code.on_branch())
    store.append(lasting(events))
    history.record(lasting(events))
    if placed and events:
        try:
            code.keep(review.snapshots())  # so git gc can't take them
        except CouldNotRead:
            pass  # the threads are kept: the next poll keeps their snapshots (move_with_code)
    added = [e for e in events if isinstance(e, CommentAdded)]
    return ImportedReview(
        threads=tuple(e.thread_id for e in events if isinstance(e, ThreadOpened)),
        comments=len(added),
        reviewers=tuple(dict.fromkeys(e.comment.by for e in added if e.comment.by is not None)),
        closed=sum(review.thread(e.thread_id).status != "open" for e in added),
        outdated=sum(isinstance(e, ThreadOutdated) for e in events))

