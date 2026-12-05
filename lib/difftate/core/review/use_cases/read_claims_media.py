"""Reading a claim's media: a picture or video that the folder's desk-check.md
names, as it is now, and nothing else (docs/desk-check-format.md)."""
from __future__ import annotations

import posixpath
import re
from typing import BinaryIO, NamedTuple, Set

from ...changes.ports import ForReadingTheCode
from ..claims import BadClaims, parse
from ..model import NotFound

# The kinds of media that may be served, by the end of their name: how their
# first bytes look (the file's signature)
SIGNATURES = {
    "png": re.compile(rb"\x89PNG\r\n\x1a\n"),
    "jpg": re.compile(rb"\xff\xd8\xff"),
    "gif": re.compile(rb"GIF8[79]a"),
    "webm": re.compile(rb"\x1a\x45\xdf\xa3"),
    "mp4": re.compile(rb"....ftyp", re.S),
}
HEAD = 12  # bytes enough to know each kind


class ClaimMedia(NamedTuple):
    """A claim's media: its <kind> (a key of SIGNATURES) and the <file>, open for reading."""
    kind: str
    file: BinaryIO


def read_claims_media(code: ForReadingTheCode, path: str) -> ClaimMedia:
    """The media at <path>, when the desk-check.md as it is now names <path>
    exactly, as a png, jpg, gif, webm or mp4 file (by its name, and by its
    first bytes), with no ".." in it. Raises NotFound otherwise, the same for
    each: the answer doesn't tell what is on the disk."""
    kind = posixpath.splitext(path)[1][1:].lower()
    if kind not in SIGNATURES or ".." in path.split("/") or path not in named_media(code):
        raise NotFound("not found")
    file = code.open_media(path)
    if file is None:
        raise NotFound("not found")
    # A file that changed kind since it was named (a picture rewritten as text) is not served
    try:
        known = SIGNATURES[kind].match(file.read(HEAD))
        file.seek(0)
    except OSError:
        known = False
    if not known:
        file.close()
        raise NotFound("not found")
    return ClaimMedia(kind, file)


def named_media(code: ForReadingTheCode) -> Set[str]:
    """The media desk-check.md names now; none without one, or with one out of shape."""
    text = code.claims_text()
    if text is None:
        return set()
    try:
        return parse(text).media()
    except BadClaims:
        return set()
