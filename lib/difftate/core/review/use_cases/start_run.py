"""Starting a run: the waiting threads go to the coding agent, with every
reviewer comment no run was sent yet."""
from __future__ import annotations

from typing import Optional, Sequence

from ..model import NotesInProgress, Review, StartedRun, Thread, lasting
from ..ports import ForKeepingTheReview, ForRecordingReviewHistory


def start_run(store: ForKeepingTheReview, notes: NotesInProgress, history: ForRecordingReviewHistory,
              threads: Sequence[Thread]) -> Optional[StartedRun]:
    """A run on those of <threads>, as Dispatch listed them, that are waiting
    now: the review may have changed since. It is sent their reviewer comments
    that no run was sent, and the answer has every thread as it was then, so
    the run's prompt shows what was recorded and nothing held. None, with
    nothing kept, when none is waiting any more. The run is kept and recorded
    before the coding agent starts, so a restarted watcher doesn't send it
    again. Raises NotFound for a thread the review doesn't have, and
    CouldNotRead when the run can't be kept; no run starts then."""
    review = Review.from_events(store.load() + notes.events())
    listed = review.listed()
    events = review.start_run([t.id for t in threads])
    if not events:
        return None
    store.append(lasting(events))
    history.record(lasting(events))
    return StartedRun(review.runs()[-1], tuple(listed))
