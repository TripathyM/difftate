"""A review path run (GLOSSARY.md): what the loop keeps of the run that writes a
folder's review path, and its prompt.

It goes beside the runs on threads and is none of them: it holds no thread, posts
no note and is no review event, so the review stays usable meanwhile and a
batched review sends nothing. Where it stands shows where the path goes.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable, Optional

from .model import Finished

if TYPE_CHECKING:
    from .ports import CodingAgentRun, ForReporting, ReviewForDispatch

WRITING = "writing"
FAILED = "failed"

PROMPT = """Write the review path of the branch checked out in this folder: the order a reviewer should read its changes in.

Write the review path to this file: {target}
The instructions below say how. Where they differ from these rules, these rules win:
- Write only that file. difftate checks it and puts it at the top of the folder as `review-path.md`: don't write it there, and skip the step that excludes it from git. A `review-path.md` that is there already is out of date: don't use it.
- Change no code and nothing else in this folder: no edit, no commit, no formatter, no build.
- Answer no review comment and call no difftate command.
- The base is `{base}`. Read the changes from it, and the reasons in the commit log: `git log {base}..HEAD`.
- You have no ticket: put the instructions' no-ticket line at the top.
- The file's first lines are exactly these, with the time now for <time>:

---
branch: {branch}
createdAt: <time>
---

# The instructions

{instructions}"""


def prompt(target: str, branch: str, base: str, instructions: str) -> str:
    """The prompt of a run that writes the review path of <branch> against
    <base> to the file <target>, as <instructions> (the bundled skill) say."""
    return PROMPT.format(target=target, branch=branch, base=base, instructions=instructions)


@dataclass
class ReviewPathRunInProgress:
    """<branch>: the name the path must give; <agent>: who writes it; <step>:
    the last thing it did; <ended>: how it said it finished; <text>: what it wrote."""
    handle: CodingAgentRun
    review: ReviewForDispatch
    branch: str
    agent: str
    started: float
    step: str = ""
    ended: Optional[Finished] = None
    text: Optional[str] = None


@dataclass(frozen=True)
class RunStatus:
    """Where a review's review path run stands: WRITING, with its last <step>,
    or FAILED, and <why>."""
    state: str
    agent: str
    step: str = ""
    why: str = ""


@dataclass
class ReviewPathRuns:
    """What the loop of one folder keeps: the run in progress, or None, and the
    last failure ({review id: status}) of each review, until a run starts again."""
    clock: Callable[[], float] = time.time
    run: Optional[ReviewPathRunInProgress] = None
    failed: dict[str, RunStatus] = field(default_factory=dict)

    def in_progress_for(self, review: ReviewForDispatch) -> Optional[ReviewPathRunInProgress]:
        """The run in progress, when it writes <review>'s path."""
        run = self.run  # read once: a viewer asks while the loop may end it
        return run if run is not None and run.review.about["id"] == review.about["id"] else None

    def fail(self, review: ReviewForDispatch, agent: str, why: str, report: ForReporting) -> None:
        """<agent>'s run on <review> is over, and gave no path."""
        self.run = None
        self.failed[review.about["id"]] = RunStatus(FAILED, agent, why=why)
        report.review_path_failed(why)
