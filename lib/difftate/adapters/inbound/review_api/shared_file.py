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
"""
from __future__ import annotations

from typing import Any, Dict

from ....core.review.model import Anchor, Thread
from ....core.review.use_cases.share_review import SharedReview

FORMAT_VERSION = 1


def shared_file_json(shared: SharedReview, branch: str) -> Dict[str, Any]:
    return {"version": FORMAT_VERSION, "branch": branch, "threads": [_thread(t) for t in shared.threads]}


def _thread(thread: Thread) -> Dict[str, Any]:
    return {"id": thread.id, "anchor": _anchor(thread.anchor) if thread.anchor else None,
            "comments": [{"id": c.id, "body": c.body, "time": c.time, "reviewer": c.by} for c in thread.comments]}


def _anchor(anchor: Anchor) -> Dict[str, Any]:
    return {"file": anchor.file, "side": anchor.side, "startLine": anchor.start_line, "endLine": anchor.end_line,
            "code": anchor.code, "snapshot": anchor.snapshot_id, "view": anchor.view}
