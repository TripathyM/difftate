"""Importing a shared review (GLOSSARY.md, Import; ADR 0013): another
reviewer's threads and comments are added to this review, held.

The file says where each thread was in the sharer's checkout. Here its code
decides. When this checkout has the version of the file the thread was on, the
thread moves with its code from there, as this review's own do. When it
doesn't, the shared code is compared with the same lines. A thread whose code
isn't here is outdated from the start, and shows the shared code."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Sequence, Tuple, Union

from ...changes.model import (OUTDATED, FileInView, Moved, Outdated, moved_or_outdated, moved_or_outdated_by_code,
                              same_code)
from ...changes.ports import ForReadingTheCode
from ..model import (Anchor, CommentAdded, Conflict, CouldNotRead, NotesInProgress, Placed, Review, Thread, ThreadOpened,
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
                  history: ForRecordingReviewHistory, branch: str, author: str, of: str,
                  shared: Sequence[Thread]) -> ImportedReview:
    """<author> adds the <shared> threads and comments, of a file for the branch
    <of>, that this review of <branch> doesn't have yet. Raises NotAllowed for
    anyone but a reviewer, Conflict for a file of another branch, for a live
    review, for one whose branch isn't checked out and for ids that clash with
    this review's, and CouldNotRead when the code can't be read or the import
    can't be kept; nothing is added then."""
    if of != branch:
        raise Conflict(f"the file is for the branch {of!r}, and this review is of {branch!r}")
    review = Review.from_events(store.load() + notes.events())
    here = {t.id for t in review.threads()}
    on_branch = code.on_branch()
    placed: Dict[str, Placed] = {}
    if on_branch:  # off the branch, the files on disk aren't this review's
        placed = _placed(code, {t.id: t.anchor for t in shared if t.anchor is not None and t.id not in here})
        on_branch = code.on_branch()  # a checkout while the code was read: it may be the other branch's
    events = review.import_threads(author, shared, placed, on_branch)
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


def _placed(code: ForReadingTheCode, anchors: Dict[str, Anchor]) -> Dict[str, Placed]:
    """Where each thread ({its id: its shared anchor}) goes in this checkout.

    A thread is looked for in its view, then in all changes: HEAD~1 may be
    another commit here, and the sharer's staged changes are only theirs. A
    view this checkout doesn't have is read as all changes."""
    here = {view: view if code.has_view(view) else "" for view in {a.view for a in anchors.values()}}
    anchors = {tid: replace(a, view=here[a.view]) for tid, a in anchors.items()}
    sides = {tid: [FileInView(a.file, a.side, view) for view in dict.fromkeys((a.view, ""))]
             for tid, a in anchors.items()}
    now = code.versions(list(dict.fromkeys(f for files in sides.values() for f in files)))
    placed = {}
    for tid, anchor in anchors.items():
        there = [(f.view, now[f]) for f in sides[tid] if f in now]
        if not there:
            raise CouldNotRead(f"could not read {anchor.file}")
        placed[tid] = _place(code, anchor, there)
    return placed


def _place(code: ForReadingTheCode, anchor: Anchor, there: List[Tuple[str, Optional[str]]]) -> Placed:
    """Where the thread goes, given <there>: the views to look in, each with
    the id of its file now (None when it isn't there)."""
    has_version = _has_version(code, anchor)
    for view, now_id in there:
        if now_id is None:
            continue
        since: Union[None, Moved, Outdated]
        if has_version:
            assert anchor.snapshot_id is not None
            hunks = None if now_id == anchor.snapshot_id else code.hunks(anchor.snapshot_id, now_id)
            since = moved_or_outdated(anchor.start_line, anchor.end_line, anchor.snapshot_id, now_id, hunks)
            if since != OUTDATED:
                return Placed(replace(anchor, view=view), since)
        else:
            code_now = code.code_on_lines(now_id, anchor.start_line, anchor.end_line)
            since = moved_or_outdated_by_code(anchor.start_line, anchor.end_line, anchor.code, now_id, code_now)
            if since != OUTDATED:
                return Placed(replace(anchor, view=view, snapshot_id=now_id), None)
    return Placed(anchor, OUTDATED)


def _has_version(code: ForReadingTheCode, anchor: Anchor) -> bool:
    """Whether this checkout has the version of the file the shared anchor
    names, with the shared code on its lines. A thread that was outdated from
    the start names a version that never had its code."""
    if anchor.snapshot_id is None or anchor.code is None:
        return False
    found = code.code_on_lines(anchor.snapshot_id, anchor.start_line, anchor.end_line)
    return found is not None and same_code(anchor.code, found)
