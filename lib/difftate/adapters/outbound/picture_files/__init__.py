"""The marked pictures (GLOSSARY.md), as files in the difftate folder of the
machine: `~/.difftate/pictures/<sha256>.png`, never in a repository, kept for
good like the review history. Only the user reads them; a run of the coding
agent may read this folder, and nothing else of the difftate folder
(main.ChosenAtRunStart).

A name is the picture's sha256 in lowercase hex, and nothing else: it is the
only part of a path that comes from a request, so it is never a path.
"""
from __future__ import annotations

import os
import re
import tempfile
from typing import BinaryIO, Optional

from ....core.review.model import CouldNotRead

NAME = re.compile(r"[0-9a-f]{64}")


class PictureFiles:
    def __init__(self, folder: str) -> None:
        """<folder>: where the pictures go (~/.difftate/pictures)."""
        self.folder = folder

    def where(self, name: str) -> str:
        if not NAME.fullmatch(name):
            raise ValueError(f"not a picture's name: {name!r}")
        return os.path.join(self.folder, name + ".png")

    def keep(self, name: str, png: bytes) -> None:
        """Write the picture whole or not at all: a reader never sees half of
        one. CouldNotRead (the core's word) when it can't be written."""
        path = self.where(name)
        try:
            os.makedirs(self.folder, mode=0o700, exist_ok=True)
            fd, temp = tempfile.mkstemp(dir=self.folder, prefix=".keeping-")  # mode 0o600
        except OSError as e:
            raise CouldNotRead(f"could not keep the marked picture ({e})") from e
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(png)
            os.replace(temp, path)
        except BaseException as e:
            try:
                os.unlink(temp)
            except OSError:
                pass
            if isinstance(e, OSError):
                raise CouldNotRead(f"could not keep the marked picture ({e})") from e
            raise

    def open(self, name: str) -> Optional[BinaryIO]:
        try:
            path = self.where(name)
            if os.path.islink(path):
                return None
            return open(path, "rb")
        except (ValueError, OSError):
            return None
