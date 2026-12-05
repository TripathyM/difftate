"""A review's state as text for a coding agent: its commit messages and its
threads in full. A run's prompt (core/dispatch/prompt.py) and an export
(use_cases/export_review.py) show the review the same way, and each keeps
only its own rules and sections on top.

The commit messages record the decisions behind the code: an agent session
starts fresh (ADR 0005, 0006), so they are how it knows why code it didn't
write is as it is. They are every commit from the base to the branch,
whatever the view; no section when there are none.

A thread is shown in full: a link in the middle of a long comment is not lost.
An outdated thread says so, and shows the code it was written on: that code
is no longer on its lines. Notes are left out: they cost tokens every time and
say nothing about the code. Each comment names its reviewer, by reviewer name
when it has one; an export also names a reply's agent, by agent name. Threads are the core's (model.py, Thread).

A claim thread shows its claim as desk-check.md has it now (<claims>, read_claims):
title, source, result with the verified commit, how far behind it is and
whether it is Stale, its Code: lines, and the proof. When desk-check.md no longer
has the claim or the proof, it shows the copy of what the reviewer saw, and
says it is outdated.
"""
from __future__ import annotations

import math
from typing import Callable, Collection, List, Optional, Sequence, Tuple

from .claims import Claim, Claims, CodeRef, Summary
from .model import ClaimAnchor, Comment, Thread

ANCHOR_MAX_LINES = 20
OUTDATED_MARK = " — outdated: its code changed after the thread was written"
CLAIM_OUTDATED_MARK = " — outdated: desk-check.md no longer has this AC or proof"


def commits_part(messages: Sequence[str]) -> str:
    """The review's commit messages, each under a heading, and a blank line
    after them; "" when there are none."""
    if not messages:
        return ""
    out = [f"## The decisions behind the code: the review's commit messages ({len(messages)}), oldest first", "",
           "Each commit from the base to the branch. Read them to know why the code is as it is.", ""]
    for n, message in enumerate(messages, 1):
        out += [f"### Commit {n}", message, ""]
    return "\n".join(out) + "\n"


def summary_line(summary: Summary) -> str:
    """The desk check's summary as one line, 0 counts too: "3 VERIFIED · 1 FAILED · 1 OPEN · 1 Stale"."""
    return f"{summary.verified} VERIFIED · {summary.failed} FAILED · {summary.open} OPEN · {summary.stale} Stale"


def behind_text(claims: Claims) -> str:
    """How far HEAD is past the commit the desk check was verified at: "2 commits behind"."""
    if claims.commits_behind is None:
        return "git doesn't know that commit"
    return f"{claims.commits_behind} commit{'' if claims.commits_behind == 1 else 's'} behind"


def desk_check_part(claims: Optional[Claims], problem: Optional[str]) -> str:
    """How the desk check stands, under its heading: the file, the verified
    commit, how far behind, and the summary; or why there are no counts.
    "" with no desk-check.md."""
    if problem:
        said = f"desk-check.md can't be read: {problem}"
    elif claims is None:
        return ""
    elif claims.summary is None:
        said = f"desk-check.md is for another branch ({claims.branch}): no counts"
    else:
        said = f"desk-check.md, verified at {claims.commit}, {behind_text(claims)}: {summary_line(claims.summary)}"
    return f"## Desk check\n\n{said}"


def location(t: Thread, claims: Optional[Claims] = None) -> str:
    if t.claim_anchor is not None:
        found = _found(t, claims)
        return (found[0].label if found else "AC") + f" · {t.claim_anchor.title}"
    a = t.anchor
    if a is None:
        return "general thread (not tied to a line)"
    start, end = a.start_line, a.end_line
    loc = f"{a.file}:{start}" + (f"-{end}" if end != start else "")
    return loc + (" (old side, before the change)" if a.side == "old" else "")


def conversation(t: Thread) -> List[Comment]:
    """The thread's comments and replies, without notes."""
    return [c for c in t.comments if c.kind in ("comment", "reply")]


def speaker(c: Comment, new_ids: Collection[str] = (), agent: str = "you", named_replies: bool = False) -> str:
    """Who wrote <c>: the coding agent (<agent>, or "agent <name>" for a reply
    with an agent name when <named_replies>), or the reviewer, with their
    reviewer name when it has one. The role always comes before a name."""
    if c.kind == "reply":
        return f"agent {c.by}" if named_replies and c.by is not None else agent
    reviewer = "reviewer" if c.by is None else f"reviewer {c.by}"
    return f"{reviewer} (new)" if c.id in new_ids else reviewer


def _found(t: Thread, claims: Optional[Claims]) -> Optional[Tuple[Claim, Optional[int]]]:
    """The claim thread's claim, and the place of its proof, in <claims>; None
    when the thread is outdated (list_threads decides it) or <claims> can't
    say."""
    a = t.claim_anchor
    return None if claims is None or a is None or t.outdated else claims.find(a.title, a.proof)


def _code_ref(ref: CodeRef) -> str:
    return ref.file + (":" + ",".join(f"{f}-{l}" if l != f else f"{f}" for f, l in ref.ranges) if ref.ranges else "")


def claim_lines(a: ClaimAnchor, claims: Optional[Claims], found: Optional[Tuple[Claim, Optional[int]]],
                outdated: bool) -> List[str]:
    """The claim a thread is on, as <claims> has it now (<found> there), or
    the copy of what the reviewer saw when it is <outdated> or desk-check.md
    can't be read now."""
    if found is None or claims is None:
        said = "Outdated: what the reviewer saw then" if outdated else "What the reviewer saw (desk-check.md can't be read now)"
        lines = [f"{said}, at {a.commit}:", f"Title: {a.title}",
                 f"Source: {a.source}", f"Result: {a.result}"]
        return lines + ([f"Proof: {a.proof.verdict}: {a.proof.text}"] if a.proof else [])
    claim, place = found
    behind = behind_text(claims)
    stale = "Stale: its code changed since" if claim.stale else "not Stale"
    lines = [f"Title: {claim.title}", f"Source: {claim.source}",
             f"Result: {claim.result}; verified at {claims.commit}, {behind}; {stale}"]
    if claim.code:
        lines.append("Code: " + ", ".join(_code_ref(r) for r in claim.code))
    if place is not None:
        proof = claim.proofs[place - 1]
        lines.append(f"Proof {place}: {proof.verdict}: {proof.text}")
    return lines


def frame_time(seconds: float) -> str:
    """<seconds> as m:ss.ss, to the hundredth: 75.5 is "1:15.50"."""
    hundredths = math.floor(seconds * 100 + 0.5)
    return f"{hundredths // 6000}:{hundredths % 6000 / 100:05.2f}"


def marked_lines(a: ClaimAnchor, picture_at: Optional[Callable[[str], str]]) -> List[str]:
    """The marked picture of a claim thread (GLOSSARY.md), for the coding agent
    to open: the media the reviewer drew on, on a video the frame time or the
    range, the box, and where the picture is on disk (<picture_at>; None:
    only its sha256 is known here). None without one."""
    if a.media is None or a.picture is None or (a.box is None and a.frame is None):
        return []
    lines = [f"Media: {a.media}"]
    f = a.frame
    if f is not None:
        lines.append(f"Frame: {frame_time(f.start)}" if f.start == f.end
                     else f"Frames: {frame_time(f.start)}\u2013{frame_time(f.end)}")
    if a.box is not None:
        b = a.box
        lines.append(f"Box: {b.x} {b.y} {b.w} {b.h} (x y w h, pixels of the media)")
    what = ("the media with the box drawn on it" if f is None
            else "a frame of the video with the box drawn on it" if a.box is not None
            else "that frame of the video" if f.start == f.end else "the first frame of the range")
    where = f"{picture_at(a.picture)} ({what}: open it)" if picture_at \
        else f"sha256 {a.picture} (not on this machine)"
    return lines + [f"Picture: {where}"]


def render_full(t: Thread, new_ids: Collection[str], with_status: bool = False, state: Optional[str] = None,
                agent: str = "you", named_replies: bool = False, claims: Optional[Claims] = None,
                picture_at: Optional[Callable[[str], str]] = None) -> str:
    """<t> with its code (or, on a claim, the claim from <claims>, the
    desk-check.md as it is now) and every comment and reply. <with_status> adds
    its thread status to the heading, and <state> its thread state by name
    (held, waiting, replied…), as an open thread has one. The coding agent's
    replies are <agent>'s lines, or their agent's when <named_replies>."""
    shown_state = f" ({state})" if state else ""
    heading = f"### Thread {t.id[:8]} — {location(t, claims)}{f' — {t.status}' if with_status else ''}{shown_state}"
    if t.claim_anchor is not None:
        found = _found(t, claims)
        lines = [heading + (CLAIM_OUTDATED_MARK if t.outdated else ""),
                 *claim_lines(t.claim_anchor, claims, found, t.outdated),
                 *marked_lines(t.claim_anchor, picture_at)]
        lines += [f"{speaker(c, new_ids, agent, named_replies)}: {c.body.strip()}" for c in conversation(t)]
        return "\n".join(lines)
    outdated = t.outdated
    lines = [heading + (OUTDATED_MARK if outdated else "")]
    code = ((t.anchor and t.anchor.code) or "").rstrip("\n")
    if code:
        code_lines = code.split("\n")
        if len(code_lines) > ANCHOR_MAX_LINES:
            code_lines = code_lines[:ANCHOR_MAX_LINES] + [f"… ({len(code_lines) - ANCHOR_MAX_LINES} more lines)"]
        lines += ["Code when the thread was written:" if outdated else "Code:", "```", *code_lines, "```"]
    lines += [f"{speaker(c, new_ids, agent, named_replies)}: {c.body.strip()}" for c in conversation(t)]
    return "\n".join(lines)
