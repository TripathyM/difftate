"""The feedback (GLOSSARY.md, Focus): where the reviewer's time went, read
from the review's focus events when asked, beside the review path's estimates.

Every focus event of the review is one timeline, whichever viewer sent it: the
newest wins. An interval runs from a focus to the next one, or to now for the
last; it is the file's time, or idle for none. Idle still going on (the last
focus is none) is not counted yet. An interval longer than 20
minutes is unknown and left out, in case a viewer died without sending idle.
A stop's estimate covers its side files, so it is compared with the time on
the stop's file and its side files together.

Pure: the events, the path and the time now are given.
"""
from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Collection, Dict, List, Optional, Sequence, Tuple

from .model import Event, FocusChanged
from .review_path import ReviewPath

# How long an interval may be before it is unknown, in seconds
UNKNOWN_AFTER_S = 20 * 60
MOST_OVER, MOST_UNDER = "most over", "most under"


@dataclass(frozen=True)
class FileFeedback:
    """A file's time, in whole <minutes>. From the review path: <stop>, the
    number of the stop it is the file or a side file of (None: not on the path
    as a stop or side file); <side_file_of>, the stop's file when it is a side
    file. A stop's own row has its <depth>, <estimate> (minutes, None for none)
    and <key> (★), <stop_minutes>, the time on its file and side files, and
    <mark>: "most over" or "most under" for the stops furthest from their
    estimate, None otherwise."""
    file: str
    minutes: int
    stop: Optional[str] = None
    side_file_of: Optional[str] = None
    depth: Optional[str] = None
    estimate: Optional[int] = None
    key: bool = False
    stop_minutes: Optional[int] = None
    mark: Optional[str] = None


@dataclass(frozen=True)
class Feedback:
    """<recorded>: whether the review has any focus event (a review from before
    them has none: no time recorded). <minutes>: the time on files; <idle_minutes>:
    the idle time, left out of it; <estimate_minutes>: the review path's, None
    without a path. <files>: each changed file, in the path's reading order
    (a stop, then its side files), then the others in the changeset's order,
    then any file with time that is no longer changed."""
    recorded: bool
    minutes: int
    idle_minutes: int
    estimate_minutes: Optional[int]
    files: Tuple[FileFeedback, ...]


def _seconds(time: str) -> float:
    return datetime.datetime.fromisoformat(time.replace("Z", "+00:00")).timestamp()


def _whole(seconds: float) -> int:
    return int(seconds / 60 + 0.5)


def time_per_file(events: Sequence[Event], now: str) -> Tuple[Dict[Optional[str], float], bool]:
    """({file: seconds, None: idle seconds}, whether there was a focus event)."""
    focus = [e for e in events if isinstance(e, FocusChanged)]
    spent: Dict[Optional[str], float] = {}
    for this, after in zip(focus, [*(e.time for e in focus[1:]), now]):
        if this.file is None and this is focus[-1]:
            break  # idle still going on: it counts when the reviewer comes back
        interval = _seconds(after) - _seconds(this.time)
        if 0 <= interval <= UNKNOWN_AFTER_S:
            spent[this.file] = spent.get(this.file, 0.0) + interval
    return spent, bool(focus)


def feedback(events: Sequence[Event], path: Optional[ReviewPath], changed: Collection[str], now: str) -> Feedback:
    """The feedback on a review with <events>, its review path (None for none)
    and its <changed> files (in the changeset's order), at <now>."""
    spent, recorded = time_per_file(events, now)
    idle = spent.pop(None, 0.0)
    rows: List[FileFeedback] = []
    if path is not None:
        for stop in path.all_stops():
            sides = [f.file for f in stop.side_files]
            files = [f for f in (stop.file, *sides) if f in changed or f in spent]
            if stop.file in files:
                rows.append(FileFeedback(stop.file, _whole(spent.get(stop.file, 0.0)), stop.number,
                                         depth=stop.depth, estimate=stop.minutes, key=stop.key,
                                         stop_minutes=_whole(sum(spent.get(f, 0.0) for f in files))))
            rows += [FileFeedback(f, _whole(spent.get(f, 0.0)), stop.number, stop.file)
                     for f in files if f != stop.file]
    shown = {r.file for r in rows}
    rows += [FileFeedback(f, _whole(spent.get(f, 0.0))) for f in changed if f not in shown]
    shown |= set(changed)
    rows += [FileFeedback(f, _whole(s)) for f, s in spent.items() if f not in shown]
    return Feedback(recorded, _whole(sum(spent.values())), _whole(idle),
                    None if path is None else path.estimate()[0], tuple(_marked(rows)))


def _marked(rows: List[FileFeedback]) -> List[FileFeedback]:
    """<rows>, the stop furthest over its estimate marked "most over", and the
    one furthest under it "most under"."""
    off = {r.file: r.stop_minutes - r.estimate for r in rows
           if r.estimate is not None and r.stop_minutes is not None}
    over = max(off, key=off.get, default=None)
    under = min(off, key=off.get, default=None)
    marks = {**({under: MOST_UNDER} if under and off[under] < 0 else {}),
             **({over: MOST_OVER} if over and off[over] > 0 else {})}
    return [FileFeedback(**{**r.__dict__, "mark": marks.get(r.file)}) for r in rows]
