"""Submitting a batched review: its held comments go to the coding agent, as
one run, or those of one thread alone (GLOSSARY.md, Submit)."""
from __future__ import annotations

from typing import Optional

from ..model import ModeStatus, NotesInProgress, Review, lasting
from ..ports import ForKeepingTheReview, ForRecordingReviewHistory


def submit(store: ForKeepingTheReview, notes: NotesInProgress, history: ForRecordingReviewHistory,
           author: str, thread_id: Optional[str] = None) -> ModeStatus:
    """<author> submits the review: its held comments are sent, and Dispatch
    sends their threads as one run, or queues them while a run is busy. The
    answer names those threads: none when nothing was held, and then nothing is
    kept. With a <thread_id>, only that thread's are sent and the others stay
    held. Raises NotAllowed for anyone but a reviewer, NotFound for no such
    thread, Conflict for a thread with no held comment, and CouldNotRead when
    the submit can't be kept; nothing is kept then."""
    review = Review.from_events(store.load() + notes.events())
    events = review.submit(author, thread_id)
    store.append(lasting(events))
    history.record(lasting(events))
    return review.mode_status(events)
