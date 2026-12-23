"""Placing a shared review's threads in this checkout (GLOSSARY.md, Import;
ADR 0013), before import_review adds them.

The file says where each thread was in the sharer's checkout. Here its code
decides. When this checkout has the version of the file the thread was on, the
thread moves with its code from there, as this review's own do. When it
doesn't, the shared code is compared with the same lines. A thread whose code
isn't here is outdated from the start, and shows the shared code.

It is a use case of its own because it is slow and changes nothing: for a large
file git reads for seconds, and the review goes on meanwhile (main.bind_review)."""
from __future__ import annotations

from dataclasses import replace
from typing import Dict, List, Optional, Sequence, Tuple, Union

from ...changes.model import (OUTDATED, FileInView, LinesOfFile, Moved, Outdated, moved_or_outdated,
                              moved_or_outdated_by_code, same_code)
from ...changes.ports import ForReadingTheCode
from ..model import Anchor, Conflict, CouldNotRead, Placed, Review, Thread, need_branch
from ..ports import ForKeepingTheReview


def place_shared(store: ForKeepingTheReview, code: ForReadingTheCode, branch: str, of: str,
                 shared: Sequence[Thread]) -> Dict[str, Placed]:
    """Where each of the <shared> threads that this review of <branch> doesn't
    have yet goes, by its id; none for a general thread. Raises Conflict for a
    file of another branch (<of>) and while another branch is checked out, and
    CouldNotRead when the code can't be read."""
    if of != branch:
        raise Conflict(f"the file is for the branch {of!r}, and this review is of {branch!r}")
    need_branch(code.on_branch())
    # A thread is never removed, so one that is here now is here when they are added
    here = {t.id for t in Review.from_events(store.load()).threads()}
    placed = _placed(code, {t.id: t.anchor for t in shared if t.anchor is not None and t.id not in here})
    need_branch(code.on_branch())  # a checkout while the code was read: it may be the other branch's
    return placed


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
    there: Dict[str, List[Tuple[str, str]]] = {}  # thread id: the views its file is in, each with the file's id there
    for tid, files in sides.items():
        known = [(f.view, now[f]) for f in files if f in now]
        if not known:
            raise CouldNotRead(f"could not read {anchors[tid].file}")
        there[tid] = [(view, now_id) for view, now_id in known if now_id is not None]
    # Every file that says something, read at once: a process for each thread takes seconds
    on_lines = code.code_on_lines_of({_lines(a, file_id) for tid, a in anchors.items()
                                      for file_id in (a.snapshot_id, *(now_id for _, now_id in there[tid])) if file_id})
    return {tid: _place(code, a, there[tid], on_lines) for tid, a in anchors.items()}


def _lines(anchor: Anchor, file_id: str) -> LinesOfFile:
    return LinesOfFile(file_id, anchor.start_line, anchor.end_line)


def _place(code: ForReadingTheCode, anchor: Anchor, there: List[Tuple[str, str]],
           on_lines: Dict[LinesOfFile, Optional[str]]) -> Placed:
    """Where the thread goes, given <there>, the views its file is in with the
    file's id, and the code <on_lines> of each version."""
    reviewed = _reviewed_version(anchor, on_lines)
    for view, now_id in there:
        since: Union[None, Moved, Outdated]
        if reviewed is not None:
            hunks = None if now_id == reviewed else code.hunks(reviewed, now_id)
            since = moved_or_outdated(anchor.start_line, anchor.end_line, reviewed, now_id, hunks)
            if since != OUTDATED:
                return Placed(replace(anchor, view=view), since)
        else:
            since = moved_or_outdated_by_code(anchor.start_line, anchor.end_line, anchor.code, now_id,
                                              on_lines[_lines(anchor, now_id)])
            if since != OUTDATED:
                return Placed(replace(anchor, view=view, snapshot_id=now_id), None)
    return Placed(anchor, OUTDATED)


def _reviewed_version(anchor: Anchor, on_lines: Dict[LinesOfFile, Optional[str]]) -> Optional[str]:
    """The id of the version of the file the shared anchor names, when this
    checkout has it with the shared code on its lines. A thread that was
    outdated from the start names a version that never had its code."""
    if anchor.snapshot_id is None or anchor.code is None:
        return None
    found = on_lines[_lines(anchor, anchor.snapshot_id)]
    return anchor.snapshot_id if found is not None and same_code(anchor.code, found) else None
