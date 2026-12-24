"""Submitting a batched review: its held threads go to the coding agent, as
one run, or one of them alone (GLOSSARY.md, Submit)."""
from __future__ import annotations

from typing import Optional

from ..model import ModeStatus, NotesInProgress, Review, lasting
from ..ports import ForKeepingTheReview, ForRecordingReviewHistory


def submit(store: ForKeepingTheReview, notes: NotesInProgress, history: ForRecordingReviewHistory,
           author: str, thread_id: Optional[str] = None) -> ModeStatus:
    """<author> submits the review: its held comments are sent, their threads become waiting, and
    Dispatch sends them as one run, or queues them while a run is busy. The
    answer names them: none when none was held, and then nothing is kept.
    With a <thread_id>, only that thread is submitted and the others stay
    held. Raises NotAllowed for anyone but a reviewer, NotFound for no such
    thread, Conflict for a thread that isn't held, and CouldNotRead when the
    submit can't be kept; nothing is kept then."""
    review = Review.from_events(store.load() + notes.events())
    events = review.submit(author, thread_id)
    store.append(lasting(events))
    history.record(lasting(events))
    return review.mode_status(events)
