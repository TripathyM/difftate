"""Sharing a review (GLOSSARY.md, Share): what another reviewer of the same
branch gets of it, and how much was left out.

A thread on the desk check stays here, with its marked picture: they are about a
file that is never committed (#383).

Only the open threads, each with its reviewers' comments (a reviewing agent's
too). A reply describes this checkout, and an imported one could make a thread
look answered, so replies stay here, as notes do (ADR 0013). It keeps and
records nothing, so it changes no thread.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from typing import Tuple

from ..model import NOTE_KINDS, NotesInProgress, Review, Thread
from ..ports import ForKeepingTheReview


@dataclass(frozen=True)
class SharedReview:
    """<threads>: the open threads, oldest first, with only their reviewers'
    comments. The rest is what was left out: the <resolved> and <dismissed>
    threads, the open ones on the <desk_check>, and the <replies> and <notes>
    of the <threads>."""
    threads: Tuple[Thread, ...]
    resolved: int
    dismissed: int
    desk_check: int
    replies: int
    notes: int


def share_review(store: ForKeepingTheReview, notes: NotesInProgress) -> SharedReview:
    review = Review.from_events(store.load() + notes.events())
    still_open = review.threads("open")
    threads = [t for t in still_open if t.claim_anchor is None]
    kinds = Counter(c.kind for t in threads for c in t.comments)
    return SharedReview(
        threads=tuple(replace(t, comments=tuple(c for c in t.comments if c.kind == "comment")) for t in threads),
        resolved=len(review.threads("resolved")),
        dismissed=len(review.threads("dismissed")),
        desk_check=len(still_open) - len(threads),
        replies=kinds["reply"],
        notes=sum(kinds[kind] for kind in NOTE_KINDS))
