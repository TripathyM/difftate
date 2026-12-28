"""Seam: the feedback (GLOSSARY.md, Focus), the time per file the core reads
from a review's focus events, beside the review path's estimates. Pure: the
events, the path and the clock are given, with fixed times.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))

from difftate.core.review.feedback import feedback  # noqa: E402
from difftate.core.review.model import FocusChanged, ThreadOpened  # noqa: E402
from difftate.core.review.review_path import parse  # noqa: E402

CHANGED = ["a.ts", "b.ts", "c.ts"]


def at(clock):
    """10:07 as the time the store keeps."""
    return f"2026-12-05T{clock}:00.000Z"


def focus(clock, file, by=None):
    return FocusChanged(file, at(clock), by)


def minutes(answer):
    return {f.file: f.minutes for f in answer.files}


class TimePerFile(unittest.TestCase):
    def test_each_file_gets_the_time_to_the_next_focus_and_idle_ends_it(self):
        answer = feedback([focus("10:00", "a.ts"), focus("10:07", "b.ts"), focus("10:10", None)],
                          None, CHANGED, at("10:30"))

        self.assertTrue(answer.recorded)
        self.assertEqual(minutes(answer), {"a.ts": 7, "b.ts": 3, "c.ts": 0})
        self.assertEqual((answer.minutes, answer.estimate_minutes), (10, None))

    def test_idle_is_counted_apart_and_left_out_of_the_total(self):
        answer = feedback([focus("10:00", "a.ts"), focus("10:05", None), focus("10:09", "a.ts"),
                           focus("10:10", None)], None, CHANGED, at("10:30"))

        self.assertEqual((minutes(answer)["a.ts"], answer.minutes, answer.idle_minutes), (6, 6, 4))

    def test_an_open_interval_counts_up_to_now(self):
        answer = feedback([focus("10:00", "a.ts")], None, CHANGED, at("10:12"))

        self.assertEqual(minutes(answer)["a.ts"], 12)

    def test_an_interval_longer_than_20_minutes_is_unknown_and_left_out(self):
        open_too_long = feedback([focus("10:00", "a.ts")], None, CHANGED, at("10:25"))
        died_then_back = feedback([focus("10:00", "a.ts"), focus("11:00", "b.ts"), focus("11:02", None)],
                                  None, CHANGED, at("11:30"))
        long_idle = feedback([focus("10:00", None), focus("12:00", "a.ts"), focus("12:01", None)],
                             None, CHANGED, at("12:30"))

        self.assertEqual(minutes(open_too_long)["a.ts"], 0)
        self.assertEqual(minutes(died_then_back), {"a.ts": 0, "b.ts": 2, "c.ts": 0})
        self.assertEqual((long_idle.minutes, long_idle.idle_minutes), (1, 0))

    def test_two_viewers_make_one_timeline_where_the_newest_focus_wins(self):
        answer = feedback([focus("10:00", "a.ts", "Ada"), focus("10:04", "b.ts", "nvim"),
                           focus("10:06", None, "Ada")], None, CHANGED, at("10:30"))

        self.assertEqual((minutes(answer), answer.minutes), ({"a.ts": 4, "b.ts": 2, "c.ts": 0}, 6))

    def test_other_events_of_the_review_take_no_time(self):
        answer = feedback([focus("10:00", "a.ts"), ThreadOpened("t1", None, at("10:02")), focus("10:05", None)],
                          None, CHANGED, at("10:30"))

        self.assertEqual(minutes(answer)["a.ts"], 5)

    def test_a_review_with_no_focus_says_no_time_was_recorded(self):
        answer = feedback([ThreadOpened("t1", None, at("10:02"))], None, CHANGED, at("10:30"))

        self.assertFalse(answer.recorded)
        self.assertEqual((minutes(answer), answer.minutes, answer.idle_minutes), ({"a.ts": 0, "b.ts": 0, "c.ts": 0}, 0, 0))

    def test_time_on_a_file_no_longer_in_the_changeset_is_still_shown(self):
        answer = feedback([focus("10:00", "gone.ts"), focus("10:03", None)], None, CHANGED, at("10:30"))

        self.assertEqual(minutes(answer), {"a.ts": 0, "b.ts": 0, "c.ts": 0, "gone.ts": 3})
        self.assertEqual(answer.minutes, 3)


PATH = """## 1 `a.ts` ★
Depth: read, 10 min

### Side file: `c.ts`
What a.ts calls.

## 2 `b.ts`
Depth: skim, 5 min
"""


class AgainstTheReviewPath(unittest.TestCase):
    def rows(self, answer):
        return {f.file: (f.stop, f.side_file_of, f.depth, f.estimate, f.key, f.stop_minutes, f.mark)
                for f in answer.files}

    def test_a_stop_compares_its_estimate_with_the_time_on_its_file_and_its_side_files(self):
        answer = feedback([focus("10:00", "a.ts"), focus("10:08", "c.ts"), focus("10:12", "b.ts"),
                           focus("10:13", None)], parse(PATH), CHANGED, at("10:30"))

        self.assertEqual(self.rows(answer), {
            "a.ts": ("1", None, "read", 10, True, 12, "most over"),
            "c.ts": ("1", "a.ts", None, None, False, None, None),
            "b.ts": ("2", None, "skim", 5, False, 1, "most under"),
        })
        self.assertEqual([f.file for f in answer.files], ["a.ts", "c.ts", "b.ts"])
        self.assertEqual((answer.minutes, answer.estimate_minutes), (13, 15))

    def test_files_not_on_the_path_are_shown_with_their_time_and_no_estimate(self):
        answer = feedback([focus("10:00", "b.ts"), focus("10:05", "c.ts"), focus("10:07", None)],
                          parse("## 1 `b.ts`\nDepth: skim, 5 min\n"), CHANGED, at("10:30"))

        self.assertEqual(self.rows(answer)["c.ts"], (None, None, None, None, False, None, None))
        self.assertEqual(minutes(answer), {"b.ts": 5, "c.ts": 2, "a.ts": 0})
        self.assertEqual(self.rows(answer)["b.ts"][-1], None)  # on the estimate: neither over nor under

    def test_a_stop_with_no_depth_line_has_no_estimate_and_no_mark(self):
        answer = feedback([focus("10:00", "a.ts"), focus("10:09", None)], parse("## 1 `a.ts`\n"), CHANGED,
                          at("10:30"))

        self.assertEqual(self.rows(answer)["a.ts"], ("1", None, None, None, False, 9, None))
        self.assertEqual(answer.estimate_minutes, 0)


if __name__ == "__main__":
    unittest.main()
