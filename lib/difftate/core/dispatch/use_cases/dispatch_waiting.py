"""Dispatching the waiting threads: as one run when none is in progress, else
each gets a queued note."""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from ...review.claims import BadClaims, Claims
from ...review.model import DIFFTATE, CouldNotRead, ListedThread, ReviewError, Thread, as_of
from .. import prompt
from ..model import (
    HELD_NOTE, PICKED_UP_NOTE, QUEUED_NOTE, THINKING_NOTE, CouldNotStart, Dispatch, NotStarted, RunInProgress, not_held,
    queued, reused_queued_notes, waiting,
)
from ..ports import ForAskingTheCodingAgent, ForReporting
from .end_run import end_run


def dispatch_waiting(dispatch: Dispatch, agent: ForAskingTheCodingAgent, report: ForReporting) -> None:
    """The waiting threads go to the coding agent as one run. While a run is
    in progress, runs stay one at a time: each thread that became waiting
    gets a queued note instead."""
    listed = every_thread(dispatch)
    update_queued_notes(dispatch, listed)
    if dispatch.run is not None:
        post_queued_notes(dispatch, report, listed)
    else:
        start_run(dispatch, agent, report, listed)


def every_thread(dispatch: Dispatch) -> List[ListedThread]:
    """Every thread of the review, open, resolved and dismissed: the prompt
    shows them all but the held ones, and only the waiting ones are sent."""
    try:
        return dispatch.review.list_threads()
    except CouldNotRead:
        return []


def commit_messages(dispatch: Dispatch) -> List[str]:
    """The review's commit messages; none when they can't be read: they help
    the run, it doesn't need them."""
    try:
        return dispatch.review.commit_messages()
    except CouldNotRead:
        return []


def claims_now(dispatch: Dispatch, threads: Sequence[Thread]) -> Optional[Claims]:
    """desk-check.md as it is now, for the claim threads; None when there are
    none, or it is gone or can't be read: those threads show what the reviewer saw."""
    if not any(t.claim_anchor for t in threads):
        return None
    try:
        return dispatch.review.read_claims()
    except (CouldNotRead, BadClaims):
        return None


def start_run(dispatch: Dispatch, agent: ForAskingTheCodingAgent, report: ForReporting,
              listed: Sequence[ListedThread]) -> None:
    sent = waiting(listed)
    if not sent:
        return
    review = dispatch.review
    # The run is kept before anything else: the prompt shows the threads as they
    # were then, and a later comment waits for the next run
    try:
        started = review.start_run(sent)
    except CouldNotRead as e:
        text = f"could not record the run ({e}): it starts once it can be recorded"
        if dispatch.should_warn(text):
            report.warning(text)
        return
    dispatch.warned = None
    if started is None:  # held or closed since they were listed
        return
    recorded = started.run
    name = agent.name  # read once: the run's replies carry the name it started with
    report.dispatching(name)

    threads = not_held(started.threads)
    claims = claims_now(dispatch, threads)
    # The run's threads are as recorded: what desk-check.md says now isn't in the record
    threads = [as_of(t, claims) for t in threads]
    sent = [t for t in threads if t.id in recorded.threads]
    text = prompt.build(threads, [t.id for t in sent], list(recorded.sent), agent.reply_command,
                        commit_messages(dispatch), claims, review.picture_at)
    reply_to = frozenset(t.id for t in threads if t.status == "open")
    run = dispatch.run = RunInProgress(handle=NotStarted(), reply_to=reply_to, started=dispatch.clock(), agent=name)
    # A thread that ends in its queued note gets that note back as its progress note
    picked_up = {t.id: dispatch.queued.pop(t.id) for t in sent if t.id in dispatch.queued}
    reused = reused_queued_notes(sent, picked_up)
    close_queued_notes(dispatch, [nid for tid, nid in picked_up.items() if tid not in reused])
    run.notes = post_progress_notes(dispatch, report, sent, reused)
    run.edited = dispatch.clock()
    try:
        run.handle = agent.start(text, sorted(reply_to))
    except CouldNotStart as e:
        report.warning(f"could not start {agent.name}: {e}")
        end_run(dispatch, report, "failed", f" (could not start {agent.name}: {e})")



def post_progress_notes(dispatch: Dispatch, report: ForReporting, threads: Sequence[Thread],
                        reused: Dict[str, str]) -> Dict[str, str]:
    """A progress note on each of <threads> ({thread id: note id}). A thread
    that ends in its queued note (<reused>) gets that note back."""
    notes = {}
    for t in threads:
        try:
            if t.id in reused:
                note = dispatch.review.edit_note(DIFFTATE, reused[t.id], "progress", THINKING_NOTE)
            else:
                note = dispatch.review.add_comment(DIFFTATE, t.id, "progress", THINKING_NOTE)
            notes[t.id] = note.id
        except ReviewError as e:
            report.warning(f"could not post the progress note on thread {t.id[:8]} ({e})")
    return notes


def post_queued_notes(dispatch: Dispatch, report: ForReporting, listed: Sequence[ListedThread]) -> None:
    """A queued note on each queued thread that has none yet."""
    for t in queued(listed):
        if t.id in dispatch.queued:
            continue
        try:
            dispatch.queued[t.id] = dispatch.review.add_comment(DIFFTATE, t.id, "queued", QUEUED_NOTE).id
        except ReviewError:
            continue
        report.queued(t.id)


def update_queued_notes(dispatch: Dispatch, listed: Sequence[ListedThread]) -> None:
    """A queued note says where its thread stands now: held until the reviewer
    submits, or queued again once they did."""
    for t in listed:
        note_id = dispatch.queued.get(t.thread.id)
        text = {"held": HELD_NOTE, "queued": QUEUED_NOTE}.get(t.state)
        if note_id is None or text is None:
            continue
        if any(c.id == note_id and c.body != text for c in t.thread.comments):
            try:
                dispatch.review.edit_note(DIFFTATE, note_id, "queued", text)
            except ReviewError:
                pass


def close_queued_notes(dispatch: Dispatch, note_ids: Sequence[str]) -> None:
    """A queued note that a later comment pushed up the thread can't become the
    progress note (that must come after every comment the run is sent), so it
    says the run picked the thread up instead."""
    for note_id in note_ids:
        try:
            dispatch.review.edit_note(DIFFTATE, note_id, "queued", PICKED_UP_NOTE)
        except ReviewError:
            pass
