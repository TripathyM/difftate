"""The week's feedback (GLOSSARY.md, Feedback): the reviewer's habits across
the reviews of the last 7 days in the review history. How the read and skim
stops' measured time compares with their estimates, and the kinds of files
the reviewer spent no time on and wrote no comment on.

A review counts when it has a focus event in the 7 days; its time is read as
the feedback reads one review's (feedback.time_per_file), from those focus
events. Its estimates come from the review path of its newest Done. The demo
and the reviewer names of tests are left out.

Pure: the reviews and the time now are given.
"""
from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Dict, Optional, Sequence, Set, Tuple

from .feedback import time_per_file
from .model import CommentAdded, DoneMarked, Event, FileViewed, FocusChanged, ThreadOpened, ThreadStatusChanged
from .review_path import BadReviewPath, parse

WEEK_S = 7 * 24 * 60 * 60
# The demo review's branch (difftate demo)
DEMO_BRANCH = "demo-languages"
# The reviewer names tests and trials gave, which reached the real review history
TEST_REVIEWERS = frozenset({"Tester", "Test Person", "Check Reviewer", "Rev Iewer", "Rita Reviewer", "tester",
                            "Scratch", "T"})
# Less time than this on a file is no time: scrolled past, not checked
CHECKED_AFTER_S = 30

STYLES = (".css", ".scss", ".sass", ".less", ".styl")
DOCS = (".md", ".rst", ".adoc", ".txt")
KINDS = ("tests", "config", "migrations", "styles", "docs")  # the order they are shown in
CONFIG = (".json", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf", ".env")


def file_kind(path: str) -> Optional[str]:
    """The kind of the file at <path>, from its path alone: "tests",
    "migrations", "styles", "docs" or "config"; None for any other file."""
    *folders, name = path.split("/")
    stem = name.rsplit(".", 1)[0]
    if (".test." in name or ".spec." in name or stem.endswith("_test") or name.startswith("test_")
            or {"tests", "test", "__tests__", "spec"} & set(folders)):
        return "tests"
    if {"migrations", "migrate"} & set(folders):
        return "migrations"
    if name.endswith(STYLES):
        return "styles"
    if name.endswith(DOCS):
        return "docs"
    if name.endswith(CONFIG):
        return "config"
    return None


@dataclass(frozen=True)
class NeverChecked:
    """A <kind> of file with no time and no comment in any review of the 7 days:
    <files> of it, in <reviews> reviews."""
    kind: str
    files: int
    reviews: int


@dataclass(frozen=True)
class ReviewInHistory:
    """One review's events in the review history, oldest first, and its <branch>."""
    branch: str
    events: Tuple[Event, ...]


@dataclass(frozen=True)
class WeekFeedback:
    """<reviews>: how many reviews of the 7 days count. <read_ratio>,
    <skim_ratio>: the measured time of the read (skim) stops over their
    estimates, None with no such stop. <never_checked>: the kinds of files
    never checked, in the order of KINDS."""
    reviews: int
    read_ratio: Optional[float]
    skim_ratio: Optional[float]
    never_checked: Tuple[NeverChecked, ...] = ()


def _seconds(time: str) -> float:
    return datetime.datetime.fromisoformat(time.replace("Z", "+00:00")).timestamp()


def week_start(now: str) -> str:
    """The time 7 days before <now>."""
    start = datetime.datetime.fromtimestamp(_seconds(now) - WEEK_S, datetime.timezone.utc)
    return start.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _from_a_test(review: ReviewInHistory) -> bool:
    """Whether <review> is the demo, or has a reviewer name of the tests."""
    names = {e.comment.by if isinstance(e, CommentAdded) else e.by for e in review.events
             if isinstance(e, (CommentAdded, FocusChanged, ThreadStatusChanged))}
    return review.branch == DEMO_BRANCH or bool(names & TEST_REVIEWERS)


def _review_path(events: Sequence[Event]):
    texts = [e.review_path for e in events if isinstance(e, DoneMarked) and e.review_path is not None]
    try:
        return parse(texts[-1]) if texts else None
    except BadReviewPath:
        return None


def _files(review: ReviewInHistory, path) -> Set[str]:
    """The files <review> names: focus, viewed marks, thread anchors and the
    review path's stops and side files (the history keeps no changeset)."""
    named = {e.file for e in review.events if isinstance(e, (FocusChanged, FileViewed)) and e.file}
    named |= {e.anchor.file for e in review.events if isinstance(e, ThreadOpened) and e.anchor}
    return named | {f for s in (path.stops if path else ()) for f in s.files()}


def _commented(review: ReviewInHistory, since: float) -> Set[str]:
    """The files the reviewer commented on since <since>: a reviewer's comment
    in a thread anchored on the file, whenever the thread was opened."""
    anchored = {e.thread_id: e.anchor.file for e in review.events if isinstance(e, ThreadOpened) and e.anchor}
    return {anchored[e.thread_id] for e in review.events
            if isinstance(e, CommentAdded) and e.thread_id in anchored and e.comment.author == "reviewer"
            and _seconds(e.comment.time) >= since}


def week_feedback(reviews: Sequence[ReviewInHistory], now: str) -> WeekFeedback:
    """The feedback on the <reviews> of the 7 days before <now>. A review's
    files come from all its events; only its time and comments in the 7 days
    check them."""
    since = _seconds(week_start(now))
    counted = 0
    # Per kind: (the review's count, file) for each of its files, and the kinds checked
    kind_files: Dict[str, Set[Tuple[int, str]]] = {}
    checked: Set[str] = set()
    took: Dict[str, float] = {"read": 0.0, "skim": 0.0}
    estimated: Dict[str, float] = {"read": 0.0, "skim": 0.0}
    for review in reviews:
        focus = [e for e in review.events if isinstance(e, FocusChanged) and _seconds(e.time) >= since]
        if not focus or _from_a_test(review):
            continue
        counted += 1
        spent, _ = time_per_file(focus, now)
        path = _review_path(review.events)
        for stop in path.all_stops() if path else ():
            if stop.depth in took and stop.minutes is not None:
                took[stop.depth] += sum(spent.get(f, 0.0) for f in (stop.file, *(s.file for s in stop.side_files)))
                estimated[stop.depth] += stop.minutes * 60
        commented = _commented(review, since)
        for f in _files(review, path):
            kind = file_kind(f)
            if kind:
                kind_files.setdefault(kind, set()).add((counted, f))
                if spent.get(f, 0.0) >= CHECKED_AFTER_S or f in commented:
                    checked.add(kind)
    ratio = {d: round(took[d] / estimated[d], 1) if estimated[d] else None for d in took}
    never = tuple(NeverChecked(k, len({f for _, f in kind_files[k]}), len({r for r, _ in kind_files[k]}))
                  for k in KINDS if k in kind_files and k not in checked)
    return WeekFeedback(counted, ratio["read"], ratio["skim"], never)
