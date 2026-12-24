"""Seam: the review history files, behind the port for recording review history
(ForRecordingReviewHistory).

One JSON-lines file per month: every event the store keeps, as its
events.jsonl line, with the repository, branch, base and review added. For
the same events, the adapter writes the same lines as the old History
(local.py) did: tests/fixtures/todays-review/history.jsonl. The history
folder is a temporary one, never ~/.difftate.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from difftate.adapters.outbound.history_files import HistoryFiles  # noqa: E402
from difftate.adapters.outbound.local_store.lines import read_events  # noqa: E402
from difftate.core.review.model import (  # noqa: E402
    Comment, CommentAdded, DoneCleared, DoneMarked, DoneUndone, FocusChanged, ThreadOpened, ThreadStatusChanged,
)
from difftate.core.review.week import ReviewInHistory  # noqa: E402
from test_core_replay import TODAYS_REVIEW  # noqa: E402

ABOUT = {"repo": {"path": "/repo", "remote": "git@example.com:me/repo.git"}, "branch": "feature",
         "base": "main", "review": "feature-1234abcd"}


def lines_in(folder):
    """Every history file's lines, oldest month first."""
    found = []
    for name in sorted(os.listdir(folder)):
        with open(os.path.join(folder, name), "rb") as f:
            found += f.read().splitlines(keepends=True)
    return found


class TheReviewHistoryFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="difftate-history-test-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_the_same_events_give_the_same_lines_as_today(self):
        with open(os.path.join(TODAYS_REVIEW, "events.jsonl"), encoding="utf-8") as f:
            events = read_events(f.read())
        history = HistoryFiles(ABOUT, os.path.join(self.tmp, "new"))

        history.record(events[:2])
        for event in events[2:]:
            history.record([event])

        with open(os.path.join(TODAYS_REVIEW, "history.jsonl"), "rb") as f:
            self.assertEqual(lines_in(os.path.join(self.tmp, "new")), f.read().splitlines(keepends=True))

    def test_a_line_is_the_stored_line_with_the_review_it_came_from(self):
        folder = os.path.join(self.tmp, "history")

        HistoryFiles(ABOUT, folder).record([ThreadOpened("t1", None, "2026-11-07T10:00:00.000Z")])

        [name] = os.listdir(folder)
        self.assertRegex(name, r"^\d{4}-\d{2}\.jsonl$")
        [line] = lines_in(folder)
        self.assertEqual(json.loads(line), dict(
            {"type": "opened", "thread": "t1", "anchor": None, "time": "2026-11-07T10:00:00.000Z"}, **ABOUT))

    def test_a_comment_and_a_status_change_carry_the_reviewer_name(self):
        folder = os.path.join(self.tmp, "history")
        time = "2026-11-07T10:00:00.000Z"

        HistoryFiles(ABOUT, folder).record([
            CommentAdded("t1", Comment("c1", "reviewer", "comment", "Tests?", time, 1, "security-bot")),
            ThreadStatusChanged("t1", "resolved", time, "security-bot"),
            CommentAdded("t1", Comment("c2", "agent", "reply", "Yes.", time, 2, "opus", "run"))])

        self.assertEqual([json.loads(line) for line in lines_in(folder)], [
            dict({"id": "c1", "author": "reviewer", "by": "security-bot", "kind": "comment", "body": "Tests?",
                  "time": time, "seq": 1, "type": "comment", "thread": "t1"}, **ABOUT),
            dict({"type": "status", "thread": "t1", "status": "resolved", "by": "security-bot", "time": time},
                 **ABOUT),
            dict({"id": "c2", "author": "agent", "by": "opus", "via": "run", "kind": "reply", "body": "Yes.",
                  "time": time, "seq": 2, "type": "comment", "thread": "t1"}, **ABOUT)])

    def test_each_focus_is_a_line_with_its_file_or_none_its_time_and_the_reviewer_name(self):
        folder = os.path.join(self.tmp, "history")
        time = "2026-11-07T10:00:00.000Z"

        HistoryFiles(ABOUT, folder).record([FocusChanged("app.py", time, "Ada"), FocusChanged(None, time)])

        self.assertEqual([json.loads(line) for line in lines_in(folder)], [
            dict({"type": "focus", "file": "app.py", "by": "Ada", "time": time}, **ABOUT),
            dict({"type": "focus", "file": None, "time": time}, **ABOUT)])

    def test_every_done_mark_is_a_line_with_its_time_and_commit(self):
        folder = os.path.join(self.tmp, "history")
        time = "2026-11-07T10:00:00.000Z"

        HistoryFiles(ABOUT, folder).record([DoneMarked("a" * 40, time), DoneUndone("a" * 40, time),
                                            DoneCleared("b" * 40, time)])

        self.assertEqual([json.loads(line) for line in lines_in(folder)], [
            dict({"type": "done", "commit": "a" * 40, "time": time}, **ABOUT),
            dict({"type": "undone", "commit": "a" * 40, "time": time}, **ABOUT),
            dict({"type": "done-cleared", "commit": "b" * 40, "time": time}, **ABOUT)])

    def test_the_review_path_kept_with_a_done_survives_a_replay_and_the_worktree(self):
        folder = os.path.join(self.tmp, "history")
        time = "2026-11-07T10:00:00.000Z"
        text = "---\nbranch: feature\n---\n## 1. app.py \u2605\n### Why?\nAn answer \u2728\n"

        HistoryFiles(ABOUT, folder).record([DoneMarked("a" * 40, time, text), DoneMarked("b" * 40, time)])

        first, second = [json.loads(line) for line in lines_in(folder)]
        self.assertEqual(first["reviewPath"], text)
        self.assertNotIn("reviewPath", second)
        # The history lives outside the worktree and replays to the same events
        self.assertEqual([read_events(line.decode())[0] for line in lines_in(folder)],
                         [DoneMarked("a" * 40, time, text), DoneMarked("b" * 40, time)])

    def test_a_history_it_cannot_write_is_a_warning_not_an_error(self):
        in_the_way = os.path.join(self.tmp, "a-file")
        open(in_the_way, "w").close()
        out = StringIO()

        with redirect_stdout(out):
            HistoryFiles(ABOUT, os.path.join(in_the_way, "history")).record([ThreadOpened("t1", None, "now")])

        self.assertIn("Warning: could not write the review history", out.getvalue())



class ReadingTheReviewHistory(unittest.TestCase):
    """The week's feedback reads the review history: each review's events, from
    the month files since a time."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="difftate-history-test-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def write(self, month, *lines):
        with open(os.path.join(self.tmp, f"{month}.jsonl"), "a", encoding="utf-8") as f:
            f.write("".join(json.dumps(line) + "\n" for line in lines))

    def focus(self, file, time, review="feature-1", repo="/repo", branch="feature"):
        return {"type": "focus", "file": file, "time": time, "repo": {"path": repo, "remote": None},
                "branch": branch, "base": "main", "review": review}

    def test_each_review_of_the_months_since_is_its_events_in_order(self):
        self.write("2026-10", self.focus("old.ts", "2026-10-30T10:00:00Z"))
        self.write("2026-11", self.focus("a.ts", "2026-11-30T10:00:00Z"),
                   self.focus("b.ts", "2026-11-30T10:01:00Z", review="other-2", branch="other"))
        self.write("2026-12", self.focus(None, "2026-12-01T10:00:00Z"), "cut sh",
                   self.focus("c.ts", "2026-12-01T10:00:00Z", repo="/another"))

        reviews = HistoryFiles({}, self.tmp).reviews_since("2026-11-28T00:00:00Z")

        self.assertEqual(reviews, [
            ReviewInHistory("feature", (FocusChanged("a.ts", "2026-11-30T10:00:00Z"),
                                        FocusChanged(None, "2026-12-01T10:00:00Z"))),
            ReviewInHistory("other", (FocusChanged("b.ts", "2026-11-30T10:01:00Z"),)),
            ReviewInHistory("feature", (FocusChanged("c.ts", "2026-12-01T10:00:00Z"),)),
        ])

    def test_no_history_yet_is_no_review(self):
        self.assertEqual(HistoryFiles({}, os.path.join(self.tmp, "none")).reviews_since("2026-11-28T00:00:00Z"), [])


if __name__ == "__main__":
    unittest.main()
