"""Seam: `difftate feedback`, where the reviewer's time went in the review of
the checked-out branch, asked of the running watcher (GET /api/feedback).

Each test runs the real command in a temporary git repository on the branch
"feature", beside the real watcher when the test starts one; HOME and
DIFFTATE_HOME point into the temporary folder. Focus reports come at once, so
the times a watcher gives are 0 minutes: the table with real minutes is
printed from a fixed answer (feedback_lines).
"""
import datetime
import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from difftate.adapters.inbound.cli.feedback import feedback_lines  # noqa: E402
from difftate.adapters.outbound.history_files import HistoryFiles  # noqa: E402
from difftate.core.review.model import DoneMarked, FileViewed, FocusChanged  # noqa: E402
from test_watcher import DIFFTATE, Harness  # noqa: E402


def row(file, minutes, stop=None, side_file_of=None, depth=None, estimate=None, key=False, stop_minutes=None,
        mark=None):
    return {"file": file, "minutes": minutes, "stop": stop, "sideFileOf": side_file_of, "depth": depth,
            "estimate": estimate, "key": key, "stopMinutes": stop_minutes, "mark": mark}


class TheFeedbackCommand(Harness, unittest.TestCase):
    def feedback(self, *args, cwd=None):
        """The command's result: (exit code, what it printed, what it said on stderr)."""
        r = subprocess.run([sys.executable, DIFFTATE, "feedback", *args], cwd=cwd or self.repo, env=self.env,
                           capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout, r.stderr

    def test_json_prints_the_review_apis_answer_as_it_is(self):
        self.start_watcher()
        self.api("PUT", "/api/focus", {"file": "app.py"})
        self.api("PUT", "/api/focus", {"file": None})

        code, out, err = self.feedback("--json")

        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), self.api("GET", "/api/feedback"))
        self.assertTrue(json.loads(out)["recorded"])

    def test_a_review_with_no_focus_says_no_time_was_recorded(self):
        self.start_watcher()

        code, out, err = self.feedback()

        self.assertEqual((code, out), (0, "feature: no time recorded: no viewer has reported the open file "
                                          "in this review\n"), err)

    def test_with_a_focus_it_prints_each_file_with_its_minutes(self):
        self.start_watcher()
        self.api("PUT", "/api/focus", {"file": "app.py"})

        code, out, err = self.feedback()

        self.assertEqual((code, out), (0, "feature  (you took 0 min)\n"
                                          "  app.py            0 min\n"
                                          "  idle (left out)   0 min\n"), err)

    def test_with_no_watcher_running_it_says_so(self):
        code, out, err = self.feedback()

        self.assertEqual((code, out), (1, "No difftate is running: run `difftate` in a terminal\n"))

    def test_outside_a_git_repository_it_fails_and_says_so(self):
        code, out, _ = self.feedback("--cwd", self.home)

        self.assertEqual((code, out), (1, f"Error: {self.home} is not a git repository\n"))

    def test_a_flag_it_does_not_know_is_refused(self):
        code, out, _ = self.feedback("--weak")

        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("Unknown flag: --weak"), out)


class TheTable(unittest.TestCase):
    def test_each_stop_has_its_time_with_its_side_files_its_depth_its_estimate_and_its_mark(self):
        answer = {"branch": "feat/saved-items", "recorded": True, "minutes": 95, "idleMinutes": 22,
                  "estimateMinutes": 66, "files": [
                      row("src/api/client.ts", 14, "1", depth="read", estimate=10, stop_minutes=18,
                          mark="most over"),
                      row("src/api/types.ts", 4, "1", side_file_of="src/api/client.ts"),
                      row("src/router.tsx", 9, "2", depth="read", estimate=5, key=True, stop_minutes=9),
                      row("src/List.test.tsx", 1, "3", depth="skim", estimate=15, stop_minutes=1,
                          mark="most under"),
                      row("src/extra.ts", 63)]}

        self.assertEqual(feedback_lines(answer), [
            "feat/saved-items  (review path estimate 66 min, you took 95 min)",
            "  src/api/client.ts     read  18 min  estimate 10  ← most over",
            "    src/api/types.ts    side   4 min",
            "  src/router.tsx     ★  read   9 min  estimate  5",
            "  src/List.test.tsx     skim   1 min  estimate 15  ← most under",
            "  src/extra.ts                63 min",
            "  idle (left out)             22 min",
        ])
