"""The format of a shared file (GLOSSARY.md, Share; ADR 0013), which one
difftate writes and another reads:

  {"version": 1,           the format's version: an import refuses a newer one
   "branch": "feature",    the branch the review is of
   "threads": [            the open threads, oldest first
     {"id",
      "anchor":            null for a general thread, else
        {"file", "side" ("old" or "new"), "startLine", "endLine",
         "code"            the code the thread was written on (null for none)
         "snapshot"        git's id for the content of the file that the lines
                           are in (null for none)
         "view"},          the view whose side of the file the anchor is on
                           ("" for all changes): without it, the old side of
                           HEAD~1 would be read as the old side of the review
      "comments": [        the reviewers' comments, oldest first
        {"id", "body", "time", "reviewer" (the reviewer name; null for none)}]}]}

An outdated thread isn't marked: whether its code is there is for the checkout
that imports it to say. The code on its lines in the snapshot can then differ
from "code" (a thread that was outdated from the start), so an import compares
them before it trusts the snapshot.

The file an import reads comes from another person, so every field is checked
as untrusted (read_shared_file), and a file with anything wrong is refused
whole. Keys it doesn't know are ignored. Who the comments are from is only what
the file says: the core marks each name as imported. Whether the file is for
this review, and what its views are here, is the core's to say.

What the review API takes, an import takes too: comments and code as written,
control characters included, and a name on one line. The few threads it
wouldn't take (a file outside the repository) are refused when they are shared.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ....core.review.model import IMPORTED, REVIEWER, Anchor, Comment, Conflict, Thread
from ....core.review.use_cases.share_review import SharedReview
from .json_format import NAME_MAX, SIDES, BadRequest

FORMAT_VERSION = 1
_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")  # as difftate makes them
_SNAPSHOT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")  # git's id: SHA-1 or SHA-256
_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?Z")
MAX_IMPORT = 4 << 20  # bytes of an import request: a shared file holds a whole review's open threads, with their code


def shared_file_json(shared: SharedReview, branch: str) -> Dict[str, Any]:
    """The shared file of the review of <branch>. Raises the core's Conflict
    for one that an import would refuse: the sharer can still do something
    about it, the reviewer who gets the file can't."""
    threads = [_thread(t) for t in shared.threads]
    for thread in threads:
        try:
            _read_thread(thread, f"thread {thread['id'][:8]}")
        except BadRequest as e:
            raise Conflict(f"an import would refuse it: {e}. Resolve or dismiss that thread to leave it out") from e
    file = {"version": FORMAT_VERSION, "branch": branch, "threads": threads}
    if len(json.dumps({"shared": file})) > MAX_IMPORT:  # as the command sends it: ASCII, a byte a character
        raise Conflict(f"its open threads are too large for an import, which takes at most {MAX_IMPORT >> 20} MiB. "
                       "Resolve or dismiss some to leave them out")
    return file


def _thread(thread: Thread) -> Dict[str, Any]:
    return {"id": thread.id, "anchor": _anchor(thread.anchor) if thread.anchor else None,
            "comments": [{"id": c.id, "body": c.body, "time": c.time, "reviewer": c.by} for c in thread.comments]}


def _anchor(anchor: Anchor) -> Dict[str, Any]:
    return {"file": anchor.file, "side": anchor.side, "startLine": anchor.start_line, "endLine": anchor.end_line,
            "code": anchor.code, "snapshot": anchor.snapshot_id, "view": anchor.view}


# ── Reading a file someone else wrote ────────────────────────────────────────
def read_shared_file(given: Any) -> Tuple[str, List[Thread]]:
    """The branch and the threads of the shared file whose JSON is <given>.
    Raises BadRequest, saying what is wrong, for a file that isn't as share
    writes it."""
    if not isinstance(given, dict):
        raise _bad("it is no JSON object")
    version = given.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise _bad("it has no format version")
    if version > FORMAT_VERSION:
        raise BadRequest(f"the file is from a newer difftate: it has format version {version}, and this one reads "
                         f"version {FORMAT_VERSION}. Update difftate first")
    of = given.get("branch")
    if not isinstance(of, str) or not of:
        raise _bad("it names no branch")
    if not isinstance(given.get("threads"), list):
        raise _bad("it has no list of threads")
    return of, [_read_thread(t, f"thread {n}") for n, t in enumerate(given["threads"], 1)]


def _bad(why: str) -> BadRequest:
    return BadRequest(f"not a shared file difftate can read: {why}")


def _read_thread(given: Any, where: str) -> Thread:
    if not isinstance(given, dict):
        raise _bad(f"{where} is no JSON object")
    if "anchor" not in given:
        raise _bad(f"{where}: anchor is missing (null for a general thread)")
    comments = given.get("comments")
    if not isinstance(comments, list) or not comments:
        raise _bad(f"{where} has no comments")
    return Thread(_match(_ID, given.get("id"), f"{where}: id"), _read_anchor(given["anchor"], where),
                  comments=tuple(_read_comment(c, f"{where}, comment {n}") for n, c in enumerate(comments, 1)))


def _read_comment(given: Any, where: str) -> Comment:
    if not isinstance(given, dict):
        raise _bad(f"{where} is no JSON object")
    body = _text(given.get("body"), f"{where}: body")
    if not body.strip():
        raise _bad(f"{where}: body is blank")
    time = _match(_TIME, given.get("time"), f"{where}: time")
    try:
        datetime.fromisoformat(time)
    except ValueError:
        raise _bad(f"{where}: time is no time") from None
    if "reviewer" not in given:
        raise _bad(f"{where}: reviewer is missing (null for no name)")
    # Its place in the review (seq) is the Review's to give
    return Comment(_match(_ID, given.get("id"), f"{where}: id"), REVIEWER, "comment", body, time, 0,
                   _read_name(given["reviewer"], f"{where}: reviewer"))


def _read_name(given: Any, where: str) -> Optional[str]:
    """A reviewer name, maybe marked as imported before. It is made to fit, not
    refused: the review API takes a name with a tab in it, say, and git's
    user.name, the default one, has no limit. It is put on one line and cut to
    the API's length (with the mark). A character that doesn't show is left
    out: one that turns the writing direction could hide the mark."""
    if given is None:
        return None
    if not _text(given, where).strip():
        raise _bad(f"{where} is blank")
    name = "".join(c for c in " ".join(given.split()) if c.isprintable())
    return name[:NAME_MAX + len(f" {IMPORTED}")]


def _read_anchor(given: Any, where: str) -> Optional[Anchor]:
    if given is None:
        return None
    if not isinstance(given, dict):
        raise _bad(f"{where}: anchor is no JSON object")
    if given.get("side") not in SIDES:
        raise _bad(f"{where}: side is not old or new")
    start, end = given.get("startLine"), given.get("endLine")
    if any(not isinstance(n, int) or isinstance(n, bool) for n in (start, end)) or not 1 <= start <= end:
        raise _bad(f"{where}: startLine and endLine are not lines (1 ≤ start ≤ end)")
    code, snapshot = given.get("code"), given.get("snapshot")
    return Anchor(_read_path(given.get("file"), f"{where}: file"), given["side"], start, end,
                  None if code is None else _text(code, f"{where}: code"),
                  _no_nul(given.get("view"), f"{where}: view"),
                  None if snapshot is None else _match(_SNAPSHOT, snapshot, f"{where}: snapshot"))


def _read_path(given: Any, where: str) -> str:
    """A file's path in the repository: never one that leads out of it, or
    into git's own folder."""
    parts = _no_nul(given, where).split("/")
    if not parts[0] or any(part == ".." or part.lower() == ".git" for part in parts):
        raise _bad(f"{where} is no path of a file in the repository")
    return given


def _match(pattern: "re.Pattern[str]", given: Any, where: str) -> str:
    if not isinstance(given, str) or not pattern.fullmatch(given):
        raise _bad(f"{where} is missing, or not as difftate writes it")
    return given


def _no_nul(given: Any, where: str) -> str:
    """Text that can name something to git or the file system."""
    if "\0" in _text(given, where):
        raise _bad(f"{where} is not text")
    return given


def _text(given: Any, where: str) -> str:
    """<given>, once it is text that can be kept (UTF-8)."""
    if not isinstance(given, str):
        raise _bad(f"{where} is not text")
    try:
        given.encode("utf-8")
    except UnicodeEncodeError:
        raise _bad(f"{where} is not text") from None
    return given
