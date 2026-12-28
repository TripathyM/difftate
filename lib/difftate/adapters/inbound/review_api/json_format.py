"""difftate's thread format, the review API's published language: the core's
types written as JSON, and the JSON a viewer sends read back into them.

The checks here are about the JSON itself (a missing key, a body that is
blank, an anchor with no file): a request that fails one gets 400 before the
core is asked. Who may do what is the core's to say.
"""
from __future__ import annotations

import base64
import binascii
from typing import Any, Dict, Optional

from ....core.changes.model import Changeset
from ....core.dispatch.review_path_run import RunStatus
from ....core.review.model import (AUTHOR_OF, MODES, NOTE_KINDS, Anchor, Box, ClaimAnchor, Comment, DoneMark, DoneStatus, Frame, ListedThread,
                                   ModeStatus)
from ....core.review.claims import Claim, Claims, Proof
from ....core.review.feedback import Feedback
from ....core.review.review_path import ReviewPath, Stop
from ....core.review.use_cases.import_review import ImportedReview

KINDS = tuple(AUTHOR_OF)  # comment, reply, queued, progress
THREAD_STATUSES = ("open", "resolved", "dismissed")
SIDES = ("old", "new")
ANCHOR_NEEDS = "anchor needs file, side (old|new), startLine and endLine (1 ≤ start ≤ end)"
CLAIM_ANCHOR_NEEDS = ("acAnchor needs title and result, commit and source as text, proof null or "
                      "{verdict, text}, media null or {path}, box null or {x, y, w, h} as whole numbers, and frame null or "
                      "{start, end} as seconds")
PICTURE_NEEDS = "picture needs a PNG in base64"
NAME_MAX = 100  # characters in a reviewer name or an agent name


class BadRequest(Exception):
    """JSON the review API can't take (400)."""


# ── What a viewer sends ──────────────────────────────────────────────────────
def fields(payload: Any) -> Dict[str, Any]:
    """The request's JSON object ({} for none)."""
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise BadRequest("need a JSON object")
    return payload


def need(payload: Any, key: str) -> Any:
    if not isinstance(payload, dict) or key not in payload:
        raise BadRequest(f"missing {key}")
    return payload[key]


def need_text(value: Any, name: str = "body") -> str:
    if not isinstance(value, str) or not value.strip():
        raise BadRequest(f"need {name}")
    return value


def need_kind(kind: Any, allowed: tuple = KINDS) -> str:
    if kind not in allowed:
        raise BadRequest(f"kind must be one of {', '.join(allowed)}")
    return kind


def need_status(status: Any) -> str:
    if status not in THREAD_STATUSES:
        raise BadRequest(f"status must be one of {', '.join(THREAD_STATUSES)}")
    return status


def need_agent(agent: Any) -> str:
    """An agent name, or "" (or null) to clear the review's choice."""
    if agent is None:
        return ""
    if not isinstance(agent, str):
        raise BadRequest("agent must be an agent's name, or null to clear it")
    return agent.strip()


def a_thread_to_submit(payload: Any) -> Optional[str]:
    """The id of the one thread to submit; None when the request has no
    "thread": all the held ones. A null or blank one is refused, never read as
    all: a viewer that lost its id would send the whole batch."""
    given = fields(payload)
    if "thread" not in given:
        return None
    if not isinstance(given["thread"], str) or not given["thread"].strip():
        raise BadRequest("thread must be a thread id; leave it out to submit every held thread")
    return given["thread"]


def need_mode(mode: Any) -> str:
    if mode not in MODES:
        raise BadRequest(f"mode must be {' or '.join(MODES)}")
    return mode


def a_name(payload: Any, default: Optional[str], key: str = "reviewer") -> Optional[str]:
    """The reviewer name the request gives ("reviewer"), or a reply's agent
    name (<key> "by"), without the spaces around it: one line of text, at most
    NAME_MAX characters. <default> when the request gives none."""
    given = fields(payload)
    if key not in given:
        return default
    name = given[key]
    if not isinstance(name, str) or not name.strip() or "\n" in name or "\r" in name \
            or len(name.strip()) > NAME_MAX:
        raise BadRequest(f"{key} must be a name: one line of text, at most {NAME_MAX} characters")
    return name.strip()


def need_bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise BadRequest(f"{name} must be true or false")
    return value


def anchor_from_json(anchor: Any, view: str) -> Optional[Anchor]:
    """The anchor a viewer sent, written in <view>: file, side, startLine,
    endLine, and optionally the code and the version of the file it showed
    (the changeset's versions). None is a general thread."""
    if anchor is None:
        return None
    if not isinstance(anchor, dict) or not isinstance(anchor.get("file"), str) or not anchor["file"] \
            or anchor.get("side") not in SIDES:
        raise BadRequest(ANCHOR_NEEDS)
    start, end = _line_number(anchor.get("startLine")), _line_number(anchor.get("endLine"))
    if start > end:
        raise BadRequest(ANCHOR_NEEDS)
    code = anchor.get("code")
    if code is not None and not isinstance(code, str):
        raise BadRequest("anchor code must be text")
    version = anchor.get("version")
    if version is not None and (not isinstance(version, str) or not version):
        raise BadRequest("anchor version must be text: a version the changeset names")
    return Anchor(anchor["file"], anchor["side"], start, end, code, view=view, snapshot_id=version)


def claim_anchor_from_json(anchor: Any) -> Optional[ClaimAnchor]:
    """The claim anchor a viewer sent: the claim as it showed it (commit,
    title, source, result) and the proof (verdict, text), null for the whole
    claim. None is no claim anchor. A blank title or result is the core's to
    refuse."""
    if anchor is None:
        return None
    if not isinstance(anchor, dict) or not all(isinstance(anchor.get(k, ""), str)
                                               for k in ("commit", "title", "source", "result")) \
            or "title" not in anchor or "result" not in anchor:
        raise BadRequest(CLAIM_ANCHOR_NEEDS)
    proof, media, box, frame = anchor.get("proof"), anchor.get("media"), anchor.get("box"), anchor.get("frame")
    if proof is not None and (not isinstance(proof, dict) or not isinstance(proof.get("verdict"), str)
                              or not isinstance(proof.get("text"), str)):
        raise BadRequest(CLAIM_ANCHOR_NEEDS)
    if media is not None and (not isinstance(media, dict) or not isinstance(media.get("path"), str)):
        raise BadRequest(CLAIM_ANCHOR_NEEDS)
    if box is not None and (not isinstance(box, dict) or not all(
            isinstance(box.get(k), int) and not isinstance(box.get(k), bool) for k in ("x", "y", "w", "h"))):
        raise BadRequest(CLAIM_ANCHOR_NEEDS)
    if frame is not None and (not isinstance(frame, dict) or not all(
            isinstance(frame.get(k), (int, float)) and not isinstance(frame.get(k), bool) for k in ("start", "end"))):
        raise BadRequest(CLAIM_ANCHOR_NEEDS)
    # The picture's hash is never read from a viewer: difftate gives it (open_thread)
    return ClaimAnchor(anchor.get("commit", ""), anchor["title"], anchor.get("source", ""), anchor["result"],
                       None if proof is None else Proof(proof["verdict"], proof["text"]),
                       None if media is None else media["path"],
                       None if box is None else Box(box["x"], box["y"], box["w"], box["h"]),
                       frame=None if frame is None else Frame(frame["start"], frame["end"]))


def picture_from_json(picture: Any) -> Optional[bytes]:
    """The marked picture a viewer sent, in base64: its bytes, None for none.
    Whether they are a PNG of the right size is the core's to say."""
    if picture is None:
        return None
    if not isinstance(picture, str):
        raise BadRequest(PICTURE_NEEDS)
    try:
        return base64.b64decode(picture, validate=True)
    except (binascii.Error, ValueError) as e:
        raise BadRequest(PICTURE_NEEDS) from e


def _line_number(value: Any) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise BadRequest(ANCHOR_NEEDS)
    return value


# ── What the review API answers ──────────────────────────────────────────────
def anchor_json(anchor: Anchor) -> Dict[str, Any]:
    return {"file": anchor.file, "side": anchor.side, "startLine": anchor.start_line,
            "endLine": anchor.end_line, "code": anchor.code, "snapshot": anchor.snapshot_id,
            "view": anchor.view, "commit": anchor.commit}


def claim_anchor_json(anchor: ClaimAnchor) -> Dict[str, Any]:
    """The claim anchor; with a marked picture, its "media", "box" and "picture"
    (its sha256: GET /api/threads/<id>/picture serves it), and on a video its
    "frame" ({start, end} in seconds), else null."""
    proof, box = anchor.proof, anchor.box
    return {"commit": anchor.commit, "title": anchor.title, "source": anchor.source, "result": anchor.result,
            "proof": None if proof is None else {"verdict": proof.verdict, "text": proof.text},
            "media": None if anchor.media is None else {"path": anchor.media},
            "box": None if box is None else {"x": box.x, "y": box.y, "w": box.w, "h": box.h},
            "picture": anchor.picture,
            "frame": None if anchor.frame is None else {"start": anchor.frame.start, "end": anchor.frame.end}}


def comment_json(comment: Comment) -> Dict[str, Any]:
    return {"id": comment.id, "author": comment.author, "by": comment.by, "via": comment.via, "kind": comment.kind,
            "body": comment.body, "time": comment.time}


def thread_json(listed: ListedThread) -> Dict[str, Any]:
    """A thread with its thread state; "held": whether it has a held comment,
    as each of its comments says of itself; "inView": false when the view
    doesn't show its code. A claim thread has "anchor": null, so a viewer that
    knows no claim anchor shows it as a general thread."""
    t = listed.thread
    thread = {"id": t.id, "anchor": anchor_json(t.anchor) if t.anchor else None,
              "acAnchor": claim_anchor_json(t.claim_anchor) if t.claim_anchor else None, "outdated": t.outdated,
              "status": t.status, "statusBy": t.status_by,
              "comments": [dict(comment_json(c), held=c.id in listed.held) for c in t.comments],
              "state": listed.state, "held": bool(listed.held)}
    if not listed.in_view:
        thread["inView"] = False
    return thread


def changeset_json(changeset: Changeset) -> Dict[str, Any]:
    """The changeset, with "versions": {file: {"old", "new"}}, the version of
    each side the diff shows (null for none). A viewer sends the one it showed
    as its anchor's "version"."""
    return {"view": changeset.view, "base": changeset.base, "commit": changeset.commit, "diff": changeset.diff,
            "versions": {f: {"old": v.old, "new": v.new} for f, v in changeset.versions.items()}}


def _stop_json(stop: Stop) -> Dict[str, Any]:
    return {"number": stop.number, "file": stop.file, "key": stop.key, "viewed": stop.viewed,
            "in_changeset": stop.in_changeset,
            "depth": stop.depth, "minutes": stop.minutes,
            "questions": [{"question": q.question, "answer": q.answer} for q in stop.questions],
            "ranges": [list(r) for r in stop.ranges],
            "specs": [{"file": sp.file, "name": sp.name} for sp in stop.specs], "see": list(stop.see),
            "side_files": [{"file": f.file, "viewed": f.viewed, "ranges": [list(r) for r in f.ranges], "text": f.text,
                            "in_changeset": f.in_changeset}
                           for f in stop.side_files],
            "children": [_stop_json(c) for c in stop.children]}


def review_path_json(path: Optional[ReviewPath]) -> Dict[str, Any]:
    """{"path": null} with no review path; else its top-level stops in reading
    order, each ({"number", "file", "key", "viewed", "in_changeset", "depth" ("read", "skim" or null),
    "minutes" (the agent's estimate or null), "questions": [{"question",
    "answer"}], "ranges": [[first, last]], "specs": [{"file", "name"}], "see":
    [the names of the path sections its answers point to], "side_files":
    [{"file", "viewed", "ranges", "text", "in_changeset"}], "children": [stops]}),
    the files skipped on purpose ({"file", "reason", "in_changeset"}),
    "in_changeset" false for a file with no changes (the path is out of date), "not_on_the_path": the changed
    files it names nowhere, and "sections": [{"name", "text"}], the path sections, "intro": the text before the first stop
    (the overview, "" for none), and "estimate": {"minutes": the stops' minutes added up, "noEstimate":
    the stops with no minutes and the files not on the path}, for the view asked for."""
    if path is None:
        return {"path": None}
    minutes, no_estimate = path.estimate()
    return {"path": {
        "stops": [_stop_json(s) for s in path.stops],
        "skipped": [{"file": s.file, "reason": s.reason, "in_changeset": s.in_changeset} for s in path.skipped],
        "not_on_the_path": list(path.not_on_the_path),
        "sections": [{"name": s.name, "text": s.text} for s in path.sections],
        "intro": path.intro,
        "estimate": {"minutes": minutes, "noEstimate": no_estimate},
    }}


def feedback_json(feedback: Feedback, about: Dict[str, Any]) -> Dict[str, Any]:
    """The feedback, for the review <about> ({"branch", "base"}): "recorded" (false: no focus
    event, so no time recorded), "minutes" (the time on files), "idleMinutes" (left out of it),
    "estimateMinutes" (the review path's, null without one), and "files", each changed file
    in the path's reading order: {"file", "minutes", "stop" (its stop's number, or null),
    "sideFileOf" (the stop's file, for a side file), "depth", "estimate" (the stop's minutes,
    covering its side files; null for none), "key", "stopMinutes" (the time on the stop's
    file and side files, the one to compare with "estimate"), "mark" ("most over", "most
    under" or null)}. Whole minutes throughout."""
    return {"branch": about["branch"], "base": about["base"], "recorded": feedback.recorded,
            "minutes": feedback.minutes, "idleMinutes": feedback.idle_minutes,
            "estimateMinutes": feedback.estimate_minutes,
            "files": [{"file": f.file, "minutes": f.minutes, "stop": f.stop, "sideFileOf": f.side_file_of,
                       "depth": f.depth, "estimate": f.estimate, "key": f.key, "stopMinutes": f.stop_minutes,
                       "mark": f.mark} for f in feedback.files]}


def _claim_json(claim: Claim) -> Dict[str, Any]:
    return {"number": claim.number, "title": claim.title, "source": claim.source, "result": claim.result,
            "stale": claim.stale, "proofs": [{"verdict": p.verdict, "text": p.text} for p in claim.proofs],
            "code": [{"file": c.file, "ranges": [list(r) for r in c.ranges]} for c in claim.code],
            "thumbnail": claim.thumbnail,
            "ac": None if claim.ac is None else {"number": claim.ac, "scenarios": list(claim.scenarios)}}


def claims_json(claims: Optional[Claims], problem: Optional[str] = None) -> Dict[str, Any]:
    """{"deskCheck": null, "problem": null} with no desk-check.md; {"deskCheck": null,
    "problem": why} when it can't be read as claims; else the claims, as
    docs/viewer-guide.md (3.10 Claims) shows them."""
    if claims is None:
        return {"deskCheck": None, "problem": problem}
    return {"problem": None, "deskCheck": {
        "branch": claims.branch, "commit": claims.commit, "report": claims.report,
        "commitsBehind": claims.commits_behind, "checkedOut": claims.checked_out,
        "anotherBranch": claims.another_branch, "trackedByGit": claims.tracked,
        "items": [_claim_json(c) for c in claims.claims]}}


def review_path_run_json(run: Optional[RunStatus]) -> Optional[Dict[str, Any]]:
    """The run that writes the review path: null for none; "state": "writing",
    with the "agent" and its last "step" ("" before the first), or "failed", with "why"."""
    return None if run is None else {"state": run.state, "agent": run.agent, "step": run.step, "why": run.why}


def done_mark_json(mark: Optional[DoneMark]) -> Optional[Dict[str, Any]]:
    return None if mark is None else {"kind": mark.kind, "time": mark.time, "commit": mark.commit}


def done_json(status: DoneStatus) -> Dict[str, Any]:
    """Whether the review is Done: "time" and "commit" are the mark that made
    it Done (null when it isn't), "lastMark" the last mark of any kind (done,
    undone, or cleared by a commit: then with the new commit), "head" the
    commit the branch is at now, and the threads still open, and how many of
    them have a run queued or working."""
    return {"done": status.done, "time": status.mark.time if status.mark else None,
            "commit": status.mark.commit if status.mark else None, "lastMark": done_mark_json(status.last_mark),
            "head": status.head, "openThreads": status.open_threads, "runsInFlight": status.in_flight}


def mode_json(status: ModeStatus) -> Dict[str, Any]:
    """The review mode and the ids of the threads with a held comment."""
    return {"mode": status.mode, "held": list(status.held)}


def submitted_json(status: ModeStatus) -> Dict[str, Any]:
    """The review mode as a change left it, with the ids of the threads it
    submitted ([] for none)."""
    return dict(mode_json(status), submitted=list(status.submitted))


def imported_json(imported: ImportedReview) -> Dict[str, Any]:
    """What an import added: the numbers of new "threads" and of "comments",
    the "reviewers" they are from, how many of the comments are on a thread
    that isn't open ("closed"), and how many of the new threads are "outdated"."""
    return {"threads": len(imported.threads), "comments": imported.comments, "reviewers": list(imported.reviewers),
            "closed": imported.closed, "outdated": imported.outdated}


def agent_json(choice: Any) -> Dict[str, Any]:
    """The agent that replies: its name, where that comes from (review,
    repository or machine) and the names on the machine's list."""
    return {"agent": choice.name, "source": choice.source, "names": list(choice.names)}
