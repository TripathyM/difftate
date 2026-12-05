"""Reading a claim's media: a picture or video that the folder's claims.md
names, as it is now, and nothing else (docs/claims-format.md)."""
from __future__ import annotations

import posixpath
import re
from typing import BinaryIO, Tuple

from ...changes.ports import ForReadingTheCode
from ..claims import BadClaims, parse
from ..model import NotFound

# The media that may be served, by the end of their name: their Content-Type,
# and how their first bytes look (the file's signature)
MEDIA_TYPES = {
    ".png": ("image/png", re.compile(rb"\x89PNG\r\n\x1a\n")),
    ".jpg": ("image/jpeg", re.compile(rb"\xff\xd8\xff")),
    ".gif": ("image/gif", re.compile(rb"GIF8[79]a")),
    ".webm": ("video/webm", re.compile(rb"\x1a\x45\xdf\xa3")),
    ".mp4": ("video/mp4", re.compile(rb"....ftyp", re.S)),
}
HEAD = 12  # bytes enough to know each type


def read_claims_media(code: ForReadingTheCode, path: str) -> Tuple[str, BinaryIO]:
    """The media at <path> as (its Content-Type, the open file), when the
    claims.md as it is now names <path> exactly, as a png, jpg, gif, webm or
    mp4 file (by its name, and by its first bytes), with no ".." in it. Raises NotFound otherwise,
    the same for each: the answer doesn't tell what is on the disk."""
    media_type = MEDIA_TYPES.get(posixpath.splitext(path)[1].lower())
    if media_type is None or ".." in path.split("/") or path not in _named(code):
        raise NotFound("not found")
    content_type, signature = media_type
    file = code.open_media(path)
    if file is None:
        raise NotFound("not found")
    # A file that changed type since it was named (a picture rewritten as text) is not served
    if not signature.match(file.read(HEAD)):
        file.close()
        raise NotFound("not found")
    file.seek(0)
    return content_type, file


def _named(code: ForReadingTheCode):
    """The media claims.md names now; none without one, or with one out of shape."""
    text = code.claims_text()
    if text is None:
        return set()
    try:
        return parse(text).media()
    except BadClaims:
        return set()
