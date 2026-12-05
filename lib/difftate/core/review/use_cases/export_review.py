"""Exporting a review (GLOSSARY.md, Export): a copy of it for an agent session
the reviewer starts.

It holds the review's commit messages, every thread in full with its thread
status and thread state, which threads need an answer, and how to reply. It
holds no other rule: the reviewer says in the session what to do. It keeps and
records nothing, so it changes no thread.
"""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple

from ...changes.ports import ForReadingTheCode
from ..claims import BadClaims, Claims
from ..model import CouldNotRead, ListedThread, NotesInProgress, NotFound
from ..ports import ForKeepingPictures, ForKeepingTheReview
from ..rendering import commits_part, desk_check_part, render_full
from .list_threads import list_threads
from .read_claims import read_claims

AGENT = "coding agent"  # who the export calls the replies' writer: the session reading it didn't write them all

INTRO = """# Review export

A copy of a code review as it stands now: its commit messages, then every thread in full. The reviewer tells you what to do with it.

A '## Desk check' part, when there is one, says how the desk check of the change stands: the commit desk-check.md was verified at, how many commits HEAD is past it, and how many of its ACs are VERIFIED (and hold now), FAILED, OPEN and Stale (VERIFIED, but their code changed since).

Lines starting 'reviewer' are reviewers' comments, with the reviewer's name when it has one ('reviewer security-bot:'). Lines starting '{agent}:' are replies, and lines starting 'agent' are replies with the agent's name ('agent opus:'). A thread's heading names its thread status (open, resolved or dismissed) and, for an open one, its thread state in parentheses: held, waiting, queued, working, replied or failed. A thread marked 'outdated' was written on code that changed since: its code block is the code then, not the file now. A thread on an 'AC' is about an acceptance criterion (AC) of desk-check.md, the desk check: its lines say the AC, its code and the proof the reviewer asks about; one marked 'outdated' shows what the reviewer saw then. A 'Picture:' line names a PNG of the AC's media with the reviewer's box drawn on it: open it to see the spot they ask about. On a video, 'Frame:' or 'Frames:' gives the time (m:ss.ss) of the frame or the range of frames they ask about, and the picture is one frame of it: to see more frames, take them from the 'Media:' video yourself (ffmpeg -ss <time>)."""

HOW_TO_REPLY = """## How to reply

Reply to a thread with: {dt_reply} <thread> "<answer>"
<thread> is the 8 characters after 'Thread'. Write only the answer: difftate posts it as a reply. A reply changes no thread status.
For an answer with quotes or several lines, pass it on stdin: {dt_reply} <thread> <<'EOF' … EOF"""


def needs_an_answer(listed: ListedThread) -> bool:
    """Whether the thread is open and no reply answers its latest reviewer
    comment yet: held, waiting, queued, working or failed."""
    return listed.thread.status == "open" and listed.state != "replied"


def export_review(store: ForKeepingTheReview, notes: NotesInProgress, code: ForReadingTheCode,
                  reply_command: Callable[[Optional[str], Optional[str]], str], folder: Optional[str] = None,
                  thread: Optional[str] = None, name: Optional[str] = None,
                  pictures: Optional[ForKeepingPictures] = None) -> str:
    """The review as text. <reply_command>(folder, name) is how a session
    replies, ready for its shell: with the <folder> and the agent <name>
    (GLOSSARY.md, Agent name) when given, so the session signs its replies
    with the name the reviewer chose rather than one it makes up. Raises
    CouldNotRead when the commit messages can't be read: an export that left
    them out would look as if the review had none. With a <thread> (its id, or
    its first 8 characters) the export holds that thread alone; NotFound when
    no thread, or more than one, has that id. <pictures> tell where a marked
    picture is on disk."""
    listed = list_threads(store, notes, code)
    if thread is not None:
        listed = [t for t in listed if thread and t.thread.id.startswith(thread)]
        if len(listed) != 1:
            raise NotFound(f"no thread {thread}" if not listed else f"{thread} matches several threads")
    messages = code.commit_messages()
    whole = thread is None
    claims, problem = _claims(code) if whole or any(t.thread.claim_anchor for t in listed) else (None, None)
    needing = [t for t in listed if needs_an_answer(t)]
    others = [t for t in listed if not needs_an_answer(t)]
    parts: List[str] = [INTRO.format(agent=AGENT), "", desk_check_part(claims, problem) if whole else "",
                        commits_part(messages).rstrip("\n")]
    picture_at = pictures.where if pictures is not None else None
    parts += [section("Threads that need an answer", needing, "None.", claims, picture_at),
              section("Other threads", others, "None.", claims, picture_at),
              HOW_TO_REPLY.format(dt_reply=reply_command(folder, name))]
    return "\n\n".join(p for p in parts if p) + "\n"


def _claims(code: ForReadingTheCode) -> Tuple[Optional[Claims], Optional[str]]:
    """desk-check.md as it is now, and why it can't be read; no claims when it is gone or out of shape:
    its threads show what the reviewer saw."""
    try:
        return read_claims(code), None
    except (CouldNotRead, BadClaims) as e:
        return None, str(e)


def section(title: str, threads: List[ListedThread], when_none: str, claims: Optional[Claims] = None,
            picture_at: Optional[Callable[[str], str]] = None) -> str:
    out = f"## {title} ({len(threads)})\n\n"
    if not threads:
        return out + when_none
    return out + "\n\n".join(
        render_full(t.thread, new_ids=(), with_status=True, state=t.state, agent=AGENT, named_replies=True,
                    claims=claims, picture_at=picture_at)
        for t in threads)
