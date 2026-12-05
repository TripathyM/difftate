"""Opening a thread: a reviewer writes the first comment, on an anchor or on
the changeset as a whole."""
from __future__ import annotations

import hashlib
import posixpath
import struct
from dataclasses import replace
from typing import Optional, Tuple, Union

from ...changes.model import Moved, Outdated, Snapshot, moved_or_outdated
from ...changes.ports import ForReadingTheCode
from ..model import Anchor, ClaimAnchor, CouldNotRead, ListedThread, NotAllowed, NotesInProgress, Review, lasting
from ..ports import ForKeepingPictures, ForKeepingTheReview, ForRecordingReviewHistory
from .read_claims_media import SIGNATURES, named_media

PICTURE_MAX = 5 * 1024 * 1024  # bytes in a marked picture
PICTURES = ("png", "jpg", "gif")  # the media a box is drawn on
VIDEOS = ("webm", "mp4")  # the media a frame time is on: the picture is one of its frames


def open_thread(store: ForKeepingTheReview, notes: NotesInProgress, code: ForReadingTheCode,
                history: ForRecordingReviewHistory, author: str, body: str,
                anchor: Optional[Anchor] = None, by: Optional[str] = None,
                claim_anchor: Optional[ClaimAnchor] = None, picture: Optional[bytes] = None,
                pictures: Optional[ForKeepingPictures] = None) -> ListedThread:
    """A thread on <anchor> or on <claim_anchor> (neither: a general thread), with <author>'s comment
    <body> by the reviewer named <by>, and its thread state now. Raises
    NotAllowed for anyone but a reviewer, Conflict while another branch is
    checked out, and CouldNotRead when the code can't be read; nothing is
    kept then.

    <picture> is a marked picture (GLOSSARY.md), the bytes a viewer sent: a
    PNG of at most PICTURE_MAX bytes, of a claim anchor with the path of a
    picture that desk-check.md names now and a box inside the PNG (it is the
    picture with the box drawn on it, at the picture's size). It is kept in <pictures> by its
    sha256, which the claim anchor keeps; NotAllowed otherwise."""
    if picture is not None and claim_anchor is None:
        raise NotAllowed("a marked picture needs a claim anchor")
    if claim_anchor is not None:  # the picture's hash is difftate's to give, never a viewer's
        claim_anchor = replace(claim_anchor, picture=_checked(code, claim_anchor, picture))
    review = Review.from_events(store.load() + notes.events())  # notes too: a comment's seq comes after them
    on_branch = code.on_branch()
    snapshot, shown, since = None, None, None
    if anchor is not None and on_branch:  # off the branch, the files on disk aren't this review's
        snapshot = code.snapshot(anchor.file, anchor.side, anchor.view, anchor.start_line, anchor.end_line)
        if anchor.snapshot_id is not None and anchor.snapshot_id != snapshot.id:
            shown, since = _since_shown(code, anchor, snapshot)
    events = review.open_thread(author, body, anchor, snapshot, on_branch, shown, since, by, claim_anchor)
    if picture is not None:  # kept before the thread, so a thread never names a picture that isn't there
        if pictures is None:
            raise CouldNotRead("marked pictures can't be kept here")
        pictures.keep(claim_anchor.picture, picture)
    store.append(lasting(events))
    history.record(lasting(events))
    if snapshot is not None:
        try:
            code.keep(review.snapshots())  # so git gc can't take it
        except CouldNotRead:
            pass  # the thread is kept: the next poll keeps its snapshot (move_with_code)
    thread_id = events[0].thread_id  # events[0] is the ThreadOpened
    return ListedThread(review.thread(thread_id), review.state(thread_id))


def _since_shown(code: ForReadingTheCode, anchor: Anchor,
                 now: Snapshot) -> Tuple[Optional[Snapshot], Union[None, Moved, Outdated]]:
    """The version of the file the viewer showed (the anchor's snapshot_id),
    with the code on the anchor's lines in it, and how those lines changed
    from it to the file <now>. (None, None) when the code reader can't read
    that version: the thread is written on the file now, as with no version."""
    shown_id = anchor.snapshot_id
    try:
        shown_code = code.code_on_lines(shown_id, anchor.start_line, anchor.end_line)
        if shown_code is None:
            return None, None
        hunks = None if now.id is None else code.hunks(shown_id, now.id)
    except CouldNotRead:
        return None, None
    return (Snapshot(shown_id, now.commit, shown_code),
            moved_or_outdated(anchor.start_line, anchor.end_line, shown_id, now.id, hunks))


def _checked(code: ForReadingTheCode, claim_anchor: ClaimAnchor, picture: Optional[bytes]) -> Optional[str]:
    """The sha256 of <picture>, once it is a PNG of at most PICTURE_MAX bytes
    for media desk-check.md names now; None for no picture."""
    if picture is None:
        return None
    if len(picture) > PICTURE_MAX:
        raise NotAllowed(f"a marked picture is at most {PICTURE_MAX // (1024 * 1024)} MB")
    size = _png_size(picture)
    if size is None:
        raise NotAllowed("a marked picture is a PNG")
    media = claim_anchor.media
    kinds = PICTURES if claim_anchor.frame is None else VIDEOS
    if media is None or posixpath.splitext(media)[1][1:].lower() not in kinds or media not in named_media(code):
        raise NotAllowed("a marked picture is of a picture desk-check.md names now, or with a frame time of a video")
    box = claim_anchor.box
    if box is not None and (box.x + box.w > size[0] or box.y + box.h > size[1]):
        raise NotAllowed("a box is inside the picture")
    return hashlib.sha256(picture).hexdigest()


def _png_size(data: bytes) -> Optional[Tuple[int, int]]:
    """The (width, height) a PNG's IHDR chunk gives, right after its signature; None for no PNG."""
    if not SIGNATURES["png"].match(data) or data[12:16] != b"IHDR" or len(data) < 24:
        return None
    width, height = struct.unpack(">II", data[16:24])
    return (width, height) if width and height else None

