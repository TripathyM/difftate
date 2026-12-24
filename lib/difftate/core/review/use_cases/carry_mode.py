"""A review its folder moved to takes the mode of the review shown before it,
when no reviewer chose its own (GLOSSARY.md, Review mode)."""
from __future__ import annotations

from ..model import NotesInProgress, Review, lasting
from ..ports import ForKeepingTheReview, ForRecordingReviewHistory


def carry_mode(store: ForKeepingTheReview, notes: NotesInProgress, history: ForRecordingReviewHistory,
               mode: str) -> None:
    """The review in <mode>, live or batched, carried from another review: see
    Review.carry_mode for when it keeps its own. Raises CouldNotRead when the
    change can't be kept; nothing is kept then."""
    events = Review.from_events(store.load() + notes.events()).carry_mode(mode)
    store.append(lasting(events))
    history.record(lasting(events))
