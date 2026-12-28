"""Today's events.jsonl lines, read as the core's events and written from them.

Each line type is one event type (the lines the old local.py wrote, which
existing reviews hold):
  opened → ThreadOpened      comment → CommentAdded     note → NoteWritten (final)
  status → ThreadStatusChanged   moved → ThreadMoved    outdated → ThreadOutdated
  run → RunStarted           run-ended → RunEnded       viewed → FileViewed
  done → DoneMarked          undone → DoneUndone        done-cleared → DoneCleared
  mode → ModeChanged         submitted → ReviewSubmitted
  agent → AgentOverridden    focus → FocusChanged
An "opened" line has "claimAnchor" (after "time") only for a thread on a
claim, so a line from before claim anchors reads back as it was written; its
"media", "box" and "picture" (the marked picture's sha256) only with a marked
picture, and "frame" ({start, end}) only on a video's frame.
A "done" line has "reviewPath", the review path's text, only when there was a file.
A "mode" line has "carried": true only when the review took the mode from the
review its folder showed before: no reviewer chose it (a line with no
"carried", as every line was before, is a reviewer's choice).
A "submitted" line has "comments", the ids of the comments it sent, and
"alone": true when one thread was submitted alone. A line with no "comments",
as every line was before, sends every comment until then: of its threads when
"alone", else of the whole review. A "mode" line to live has "listedOnly": true:
it sends only what the "submitted" line before it did. One without, as before,
sends every reviewer comment until then.
A "note" line is a note's final body: notes are stored only once final. A
note given to the store before it is final (the core gives none: lasting)
keeps "final": false in its line, so it reads back as it was given; no such
line was ever written before the core.

A "focus" line's "file" is null for none.

A line is written with its keys in the order local.py wrote them, so the
same events give the same bytes as the old LocalStore
(tests/fixtures/todays-review). A comment or status line with a reviewer
name has "by" too, after "author", "status" or a focus's "file"; a line with
none has no "by", as no line had before reviewer names. A reply line that says
where it came from has "via" after "by" (or "author"), as no line had before
agent names.
A comment that came from a shared file has "imported": true after them; any
other has no "imported".
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from ....core.review.claims import Proof
from ....core.review.model import (
    AgentOverridden, Anchor, Box, ClaimAnchor, Comment, CommentAdded, DoneCleared, DoneMarked, DoneUndone, Event, FileViewed, FocusChanged, Frame, ModeChanged, NoteWritten,
    ReviewSubmitted, RunEnded, RunStarted, ThreadMoved, ThreadOpened, ThreadOutdated, ThreadStatusChanged,
)


def _anchor(line: Optional[Dict[str, Any]]) -> Optional[Anchor]:
    if line is None:
        return None
    # An anchor from before views has no "view": it was written in all changes
    return Anchor(line["file"], line["side"], line["startLine"], line["endLine"], line.get("code"),
                  line.get("view", ""), line.get("snapshot"), line.get("commit"))


def _claim_anchor(line: Optional[Dict[str, Any]]) -> Optional[ClaimAnchor]:
    if line is None:
        return None
    proof, box, frame = line.get("proof"), line.get("box"), line.get("frame")
    return ClaimAnchor(line["commit"], line["title"], line["source"], line["result"],
                       None if proof is None else Proof(proof["verdict"], proof["text"]),
                       line.get("media"), None if box is None else Box(box["x"], box["y"], box["w"], box["h"]),
                       line.get("picture"), None if frame is None else Frame(frame["start"], frame["end"]))


def _comment(line: Dict[str, Any]) -> Comment:
    return Comment(line["id"], line["author"], line["kind"], line["body"], line["time"], line["seq"],
                   line.get("by"), line.get("via"), line.get("imported") is True)


def event_from_line(line: Dict[str, Any]) -> Event:
    """The event one line holds. Raises KeyError (or TypeError) for a line
    that holds none."""
    kind = line["type"]
    if kind == "opened":
        return ThreadOpened(line["thread"], _anchor(line.get("anchor")), line["time"],
                            _claim_anchor(line.get("claimAnchor")))
    if kind == "comment":
        return CommentAdded(line["thread"], _comment(line))
    if kind == "note":
        return NoteWritten(line["thread"], _comment(line), final=line.get("final", True) is not False)
    if kind == "status":
        return ThreadStatusChanged(line["thread"], line["status"], line["time"], line.get("by"))
    if kind == "moved":
        return ThreadMoved(line["thread"], line["startLine"], line["endLine"], line["snapshot"], line["time"])
    if kind == "outdated":
        return ThreadOutdated(line["thread"], line["time"])
    if kind == "run":
        return RunStarted(line["run"], tuple(line["threads"]), tuple(line["sent"]),
                          {tid: tuple(ids) for tid, ids in line["repliesBefore"].items()}, line["time"])
    if kind == "run-ended":
        return RunEnded(line["run"], line["outcome"], line["time"])
    if kind == "viewed":
        return FileViewed(line["file"], line["diffHash"], line["time"])
    if kind == "done":
        return DoneMarked(line["commit"], line["time"], line.get("reviewPath"))
    if kind == "undone":
        return DoneUndone(line["commit"], line["time"])
    if kind == "done-cleared":
        return DoneCleared(line["commit"], line["time"])
    if kind == "mode":
        return ModeChanged(line["mode"], line["time"], listed_only=line.get("listedOnly") is True,
                           carried=line.get("carried") is True)
    if kind == "agent":
        return AgentOverridden(line["agent"], line["time"])
    if kind == "submitted":
        comments = line.get("comments")
        return ReviewSubmitted(tuple(line["threads"]), line["time"], line.get("alone") is True,
                               None if comments is None else tuple(comments))
    if kind == "focus":
        return FocusChanged(line["file"], line["time"], line.get("by"))
    raise KeyError(f"no event in a {kind!r} line")


def read_events(text: str) -> List[Event]:
    """The events in an events.jsonl file's text, oldest first. A line that
    holds no event (cut short, say) is skipped, as local.py skipped it."""
    events = []
    for raw in text.split("\n"):  # only a newline ends a line: a comment may hold U+2028, say
        try:
            events.append(event_from_line(json.loads(raw)))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return events


def _anchor_line(anchor: Optional[Anchor]) -> Optional[Dict[str, Any]]:
    if anchor is None:
        return None
    return {"file": anchor.file, "side": anchor.side, "startLine": anchor.start_line, "endLine": anchor.end_line,
            "code": anchor.code, "snapshot": anchor.snapshot_id, "view": anchor.view, "commit": anchor.commit}


def _claim_anchor_line(anchor: ClaimAnchor) -> Dict[str, Any]:
    """The claim anchor as JSON: as the review API writes it, but a line has
    "media", "box" and "picture" only with a marked picture, and "frame" only
    on a video's frame."""
    proof, box = anchor.proof, anchor.box
    line = {"commit": anchor.commit, "title": anchor.title, "source": anchor.source, "result": anchor.result,
            "proof": None if proof is None else {"verdict": proof.verdict, "text": proof.text}}
    if anchor.picture is not None:
        line.update(media=anchor.media, box=None if box is None else {"x": box.x, "y": box.y, "w": box.w, "h": box.h},
                    picture=anchor.picture)
    if anchor.frame is not None:
        line["frame"] = {"start": anchor.frame.start, "end": anchor.frame.end}
    return line


def _names(by: Optional[str], via: Optional[str] = None) -> Dict[str, Any]:
    """The "by" key of a line with a name, and the "via" key of a reply that
    says where it came from; none without them."""
    return {**({} if by is None else {"by": by}), **({} if via is None else {"via": via})}


def _comment_line(kind: str, thread_id: str, comment: Comment) -> Dict[str, Any]:
    return {"id": comment.id, "author": comment.author, **_names(comment.by, comment.via),
            **({"imported": True} if comment.imported else {}), "kind": comment.kind,
            "body": comment.body, "time": comment.time, "seq": comment.seq, "type": kind, "thread": thread_id}


def line_from_event(event: Event) -> Dict[str, Any]:
    """The line that holds <event>."""
    if isinstance(event, ThreadOpened):
        line = {"type": "opened", "thread": event.thread_id, "anchor": _anchor_line(event.anchor),
                "time": event.time}
        if event.claim_anchor is not None:
            line["claimAnchor"] = _claim_anchor_line(event.claim_anchor)
        return line
    if isinstance(event, CommentAdded):
        return _comment_line("comment", event.thread_id, event.comment)
    if isinstance(event, NoteWritten):
        line = _comment_line("note", event.thread_id, event.comment)
        return line if event.final else dict(line, final=False)
    if isinstance(event, ThreadStatusChanged):
        return {"type": "status", "thread": event.thread_id, "status": event.status, **_names(event.by),
                "time": event.time}
    if isinstance(event, ThreadMoved):
        return {"type": "moved", "thread": event.thread_id, "startLine": event.start_line,
                "endLine": event.end_line, "snapshot": event.snapshot_id, "time": event.time}
    if isinstance(event, ThreadOutdated):
        return {"type": "outdated", "thread": event.thread_id, "time": event.time}
    if isinstance(event, RunStarted):
        return {"type": "run", "run": event.run_id, "threads": list(event.threads), "sent": list(event.sent),
                "repliesBefore": {tid: list(ids) for tid, ids in event.replies_before.items()},
                "time": event.time}
    if isinstance(event, RunEnded):
        return {"type": "run-ended", "run": event.run_id, "outcome": event.outcome, "time": event.time}
    if isinstance(event, FileViewed):
        return {"type": "viewed", "file": event.file, "diffHash": event.diff_hash, "time": event.time}
    if isinstance(event, DoneMarked):
        line = {"type": "done", "commit": event.commit, "time": event.time}
        if event.review_path is not None:
            line["reviewPath"] = event.review_path
        return line
    if isinstance(event, DoneUndone):
        return {"type": "undone", "commit": event.commit, "time": event.time}
    if isinstance(event, DoneCleared):
        return {"type": "done-cleared", "commit": event.commit, "time": event.time}
    if isinstance(event, ModeChanged):
        line = {"type": "mode", "mode": event.mode, "time": event.time}
        if event.listed_only:
            line["listedOnly"] = True
        if event.carried:
            line["carried"] = True
        return line
    if isinstance(event, AgentOverridden):
        return {"type": "agent", "agent": event.agent, "time": event.time}
    if isinstance(event, ReviewSubmitted):
        line = {"type": "submitted", "threads": list(event.threads), "time": event.time}
        if event.alone:
            line["alone"] = True
        if event.comments is not None:
            line["comments"] = list(event.comments)
        return line
    if isinstance(event, FocusChanged):
        return {"type": "focus", "file": event.file, **_names(event.by), "time": event.time}
    raise TypeError(f"no line for {event!r}")


def lines_text(events: List[Event], added: Optional[Dict[str, Any]] = None) -> str:
    """The lines that hold <events>, as local.py wrote them, each with the
    keys in <added> after its own (the review history adds the review)."""
    return "".join(json.dumps(dict(line_from_event(e), **(added or {})), ensure_ascii=False,
                              separators=(",", ":")) + "\n" for e in events)
