"""The review history: every thread, comment and reply from every review on
this machine, in one JSON-lines file per month (`~/.difftate/history/
YYYY-MM.jsonl`), never deleted.

A line is the line the local store keeps for the event (local_store/lines.py),
with the review it came from added: {"repo": {"path", "remote"}, "branch",
"base", "review"}. It is read, never changed, by the week's feedback
(reviews_since). Every store gets the review history, so it is its own
adapter, apart from any store (ADR 0003).
"""
from __future__ import annotations

import datetime
import json
import os
from typing import Any, Dict, List, Optional, Tuple

from ....core.review.model import Event
from ....core.review.week import ReviewInHistory
from ..local_store.lines import event_from_line, lines_text


def history_folder() -> str:
    """Where the review history is kept: ~/.difftate/history/."""
    return os.path.join(os.path.expanduser("~"), ".difftate", "history")


class HistoryFiles:
    def __init__(self, about: Dict[str, Any], folder: Optional[str] = None) -> None:
        """<about>: the review the events come from, added to each line.
        <folder>: where the files go (history_folder() when not given)."""
        self.about = about
        self.folder = folder or history_folder()

    def record(self, events: List[Event]) -> None:
        """Add <events> to this month's file. A history that can't be written
        is a warning: the review goes on, as it always did."""
        if not events:
            return
        month = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m")
        try:
            os.makedirs(self.folder, mode=0o700, exist_ok=True)
            with open(os.path.join(self.folder, f"{month}.jsonl"), "a", encoding="utf-8") as f:
                f.write(lines_text(events, self.about))
        except OSError as e:
            print(f"Warning: could not write the review history ({e})")

    def reviews_since(self, time: str) -> List[ReviewInHistory]:
        """Each review in the month files from <time>'s month on, with its
        events oldest first, in the order the reviews first appear. A review is
        one review id in one folder: the same branch in two worktrees is two.
        A line that holds no event is skipped, as read_events skips it."""
        reviews: Dict[Tuple[Any, Any], Tuple[str, List[Event]]] = {}
        names = sorted(n for n in os.listdir(self.folder) if n.endswith(".jsonl")) if os.path.isdir(self.folder) else []
        for name in (n for n in names if n[:7] >= time[:7]):
            with open(os.path.join(self.folder, name), encoding="utf-8") as f:
                for raw in f:
                    try:
                        line = json.loads(raw)
                        event = event_from_line(line)
                        key = ((line.get("repo") or {}).get("path"), line.get("review"))
                    except (ValueError, KeyError, TypeError, AttributeError):
                        continue
                    reviews.setdefault(key, (line.get("branch", ""), []))[1].append(event)
        return [ReviewInHistory(branch, tuple(events)) for branch, events in reviews.values()]
