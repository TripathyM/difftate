"""Placing review-path.md at the top of a checked-out folder, kept out of git by
the exclude list that the repository's worktrees share (never by a .gitignore,
which is the repository's own)."""
from __future__ import annotations

import os
import tempfile

from ....core.review.model import CouldNotRead
from . import repository
from .code import REVIEW_PATH


class ReviewPathFile:
    """It plugs into ForPlacingTheReviewPath, for the checked-out folder <cwd>."""

    def __init__(self, cwd: str) -> None:
        self.cwd = cwd

    def exclude(self) -> None:
        try:
            self._exclude()
        except OSError as e:
            raise CouldNotRead(f"could not write the repository's exclude list: {e.strerror or e}") from e

    def place(self, text: str) -> None:
        self.exclude()
        try:
            top = repository.git(self.cwd, "rev-parse", "--show-toplevel") or self.cwd
            self._write(os.path.join(top, REVIEW_PATH), text)
        except OSError as e:
            raise CouldNotRead(f"could not write {REVIEW_PATH}: {e.strerror or e}") from e

    def _exclude(self) -> None:
        given = repository.git(self.cwd, "rev-parse", "--git-path", "info/exclude")
        if given is None:
            raise CouldNotRead("could not find the repository's exclude list")
        path = os.path.join(self.cwd, given)
        try:
            with open(path, encoding="utf-8", errors="surrogateescape") as f:
                listed = f.read()
        except FileNotFoundError:
            listed = ""
        if REVIEW_PATH in listed.splitlines():
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(("\n" if listed and not listed.endswith("\n") else "") + REVIEW_PATH + "\n")

    @staticmethod
    def _write(path: str, text: str) -> None:
        """In one step, over a link too, never through it."""
        fd, tmp = tempfile.mkstemp(prefix=f".{REVIEW_PATH}-", dir=os.path.dirname(path))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            os.chmod(tmp, 0o644)
            os.replace(tmp, path)
        except BaseException:
            os.unlink(tmp)
            raise
