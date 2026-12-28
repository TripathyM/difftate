"""The Review's driven ports: what the Review needs from outside the core.

Each is a typing.Protocol: any object with these methods plugs in, with no
base class to inherit. The adapters in difftate/adapters/outbound/ do.
"""
from __future__ import annotations

from typing import BinaryIO, List, Optional, Protocol

from .model import Event
from .week import ReviewInHistory


class ForKeepingTheReview(Protocol):
    """Keeps a review's events. A store applies no rules and changes nothing:
    the Review decides, and the store keeps what it decided. That includes
    which events last: the core gives a store no note that isn't final yet
    (model.lasting, model.NotesInProgress), so a store keeps every event it
    is given."""

    def load(self) -> List[Event]:
        """Every event of the review, oldest first."""
        ...

    def append(self, events: List[Event]) -> None:
        """Keep <events> after the ones already kept."""
        ...


class ForRecordingReviewHistory(Protocol):
    """The review history: every thread, comment and reply from every review
    on this machine, never deleted."""

    def record(self, events: List[Event]) -> None:
        """Add <events> to the review history: the same events the store
        keeps, never a note that isn't final yet."""
        ...


class ForReadingReviewHistory(Protocol):
    """The review history, read: never changed by reading it."""

    def reviews_since(self, time: str) -> List[ReviewInHistory]:
        """Each review with events in the review history since <time>, its
        events oldest first. It may hold older events too."""
        ...


class ForKeepingPictures(Protocol):
    """Keeps the marked pictures (GLOSSARY.md), each by the sha256 of its
    bytes, for good, like the review history: never in a repository."""

    def keep(self, name: str, png: bytes) -> None:
        """Keep <png> as the picture <name> (its sha256, in hex)."""
        ...

    def open(self, name: str) -> Optional[BinaryIO]:
        """The picture <name>, open for reading; None when it isn't kept."""
        ...

    def where(self, name: str) -> str:
        """Where a coding agent opens the picture <name>: its path on disk."""
        ...
