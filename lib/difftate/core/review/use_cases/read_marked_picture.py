"""Reading a thread's marked picture (GLOSSARY.md): the claim's media with the
reviewer's box drawn on it. It stays with the thread, Outdated or not, after
the verifier's media is gone."""
from __future__ import annotations

from typing import Optional

from ..model import NotesInProgress, NotFound, Review
from ..ports import ForKeepingPictures, ForKeepingTheReview
from .read_claims_media import SIGNATURES, ClaimMedia


def read_marked_picture(store: ForKeepingTheReview, notes: NotesInProgress, pictures: Optional[ForKeepingPictures],
                        thread_id: str) -> ClaimMedia:
    """The marked picture of the thread <thread_id>, as a png. Raises NotFound
    for no such thread, a thread with none, or a picture that isn't kept."""
    thread = Review.from_events(store.load() + notes.events()).thread(thread_id)  # NotFound for no such thread
    name = thread.claim_anchor.picture if thread.claim_anchor else None
    file = pictures.open(name) if name and pictures is not None else None
    if file is None:
        raise NotFound("no marked picture")
    if not SIGNATURES["png"].match(file.read(8)):  # never serve a kept file that is no longer a PNG
        file.close()
        raise NotFound("no marked picture")
    file.seek(0)
    return ClaimMedia("png", file)
