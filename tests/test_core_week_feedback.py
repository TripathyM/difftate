"""Seam: the week's feedback (GLOSSARY.md, Feedback), read from the review
history's reviews of the last 7 days: the read and skim stops' measured time
against their estimates, and the kinds of files never checked. Pure: the
reviews and the clock are given, with fixed times.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))

from difftate.core.review.model import Anchor, Comment, CommentAdded, DoneMarked, FileViewed, FocusChanged, ThreadOpened  # noqa: E402
from difftate.core.review.week import NeverChecked, ReviewInHistory, file_kind, week_feedback  # noqa: E402

NOW = "2026-12-05T12:00:00.000Z"

PATH = """## 1 `a.ts` ★
Depth: read, 10 min

### Side file: `c.ts`
What a.ts calls.

## 2 `b.ts`
Depth: skim, 5 min
"""


def at(clock, day=5):
    """10:07 on December <day>, as the time the store keeps."""
    return f"2026-12-{day:02d}T{clock}:00.000Z"


def focus(clock, file, day=5, by=None):
    return FocusChanged(file, at(clock, day), by)


def done(day=5, path=PATH):
    return DoneMarked("commit-1", at("09:00", day), path)


def review(*events, branch="feature"):
    return ReviewInHistory(branch, tuple(events))


class ReadAndSkimSpeed(unittest.TestCase):
    def test_each_depth_compares_its_stops_time_with_their_estimates(self):
        # a.ts 12 min and its side file c.ts 3 min: read 15 of 10; b.ts 2 min: skim 2 of 5
        answer = week_feedback([review(done(), focus("10:00", "a.ts"), focus("10:12", "c.ts"),
                                       focus("10:15", "b.ts"), focus("10:17", None))], NOW)

        self.assertEqual((answer.reviews, answer.read_ratio, answer.skim_ratio), (1, 1.5, 0.4))

    def test_reviews_add_up_before_the_ratio_is_taken(self):
        first = review(done(), focus("10:00", "a.ts"), focus("10:20", None))
        second = review(done(day=4), focus("10:00", "a.ts", day=4), focus("10:10", None, day=4))

        self.assertEqual(week_feedback([first, second], NOW).read_ratio, 1.5)

    def test_a_review_with_no_path_counts_but_gives_no_ratio(self):
        answer = week_feedback([review(focus("10:00", "a.ts"), focus("10:05", None))], NOW)

        self.assertEqual((answer.reviews, answer.read_ratio, answer.skim_ratio), (1, None, None))


class WhichReviewsCount(unittest.TestCase):
    def test_only_the_time_of_the_last_7_days_counts(self):
        older = review(done(day=1), focus("10:00", "a.ts", day=1), focus("10:10", None, day=1))
        both = review(done(day=4), focus("08:00", "a.ts", day=4), focus("08:10", None, day=4),
                      focus("11:00", "a.ts", day=4), focus("11:05", None, day=4))

        answer = week_feedback([older, both], "2026-12-11T09:00:00.000Z")

        self.assertEqual((answer.reviews, answer.read_ratio), (1, 0.5))

    def test_the_demo_and_the_reviewer_names_of_tests_are_left_out(self):
        mine = review(done(), focus("10:00", "a.ts", by="manish"), focus("10:10", None, by="manish"))
        demo = review(done(), focus("10:00", "a.ts"), focus("10:30", None), branch="demo-languages")
        tests = [review(done(), focus("10:00", "a.ts", by=name), focus("10:30", None, by=name))
                 for name in ("Tester", "Test Person", "Check Reviewer", "Rev Iewer", "Rita Reviewer",
                              "tester", "Scratch", "T")]
        commented = review(done(), focus("10:00", "a.ts"), focus("10:30", None),
                           CommentAdded("t1", Comment("c1", "reviewer", "comment", "Why?", at("10:01"), 1, "Tester")))

        answer = week_feedback([mine, demo, *tests, commented], NOW)

        self.assertEqual((answer.reviews, answer.read_ratio), (1, 1.0))



class FileKinds(unittest.TestCase):
    def test_a_files_kind_comes_from_its_path(self):
        kinds = {path: file_kind(path) for path in (
            "src/List.test.tsx", "src/api.spec.ts", "tests/test_core.py", "pkg/store_test.go", "src/__tests__/a.js",
            "package.json", ".github/workflows/ci.yml", "config/app.yaml", "pyproject.toml",
            "db/migrations/0003_add_items.sql", "app/migrations/0001_initial.py",
            "src/app.css", "src/theme.scss", "README.md", "docs/adr/0001.md",
            "src/router.tsx", "lib/core.py")}

        self.assertEqual(kinds, {
            "src/List.test.tsx": "tests", "src/api.spec.ts": "tests", "tests/test_core.py": "tests",
            "pkg/store_test.go": "tests", "src/__tests__/a.js": "tests",
            "package.json": "config", ".github/workflows/ci.yml": "config", "config/app.yaml": "config",
            "pyproject.toml": "config",
            "db/migrations/0003_add_items.sql": "migrations", "app/migrations/0001_initial.py": "migrations",
            "src/app.css": "styles", "src/theme.scss": "styles", "README.md": "docs", "docs/adr/0001.md": "docs",
            "src/router.tsx": None, "lib/core.py": None,
        })


def comment(thread, clock="10:01", day=5, author="reviewer"):
    return CommentAdded(thread, Comment(f"{thread}-{clock}", author, "comment", "Why?", at(clock, day), 1))


def commented_on(thread, file, clock="10:01", day=5):
    return ThreadOpened(thread, Anchor(file, "new", 1, 1, "x", "", None, None), at(clock, day)), comment(thread, clock, day)


class NeverCheckedKinds(unittest.TestCase):
    def test_a_kind_with_no_time_and_no_comment_in_any_review_is_never_checked(self):
        first = review(focus("10:00", "src/a.ts"), focus("10:05", None), FileViewed("package.json", "h1", at("10:06")),
                       FileViewed("db/migrations/1.sql", "h2", at("10:06")))
        second = review(focus("10:00", "src/b.ts", day=4), focus("10:05", None, day=4),
                        FileViewed("tsconfig.json", "h3", at("10:06", day=4)))

        answer = week_feedback([first, second], NOW)

        self.assertEqual(answer.never_checked, (NeverChecked("config", files=2, reviews=2),
                                                NeverChecked("migrations", files=1, reviews=1)))

    def test_time_or_a_comment_on_one_file_of_a_kind_checks_the_kind(self):
        timed = review(focus("10:00", "src/a.test.ts"), focus("10:03", None),
                       FileViewed("src/b.test.ts", "h1", at("10:06")))
        commented = review(focus("10:00", "src/a.ts"), focus("10:05", None), *commented_on("t1", "README.md"),
                           FileViewed("docs/x.md", "h2", at("10:06")))

        self.assertEqual(week_feedback([timed, commented], NOW).never_checked, ())

    def test_a_comment_from_before_the_7_days_checks_nothing_but_its_file_is_the_reviews(self):
        # Nov 20: a comment on README.md and package.json viewed, both before the 7 days
        answer = week_feedback([review(
            ThreadOpened("t1", Anchor("README.md", "new", 1, 1, "x", "", None, None), "2026-11-20T10:00:00.000Z"),
            CommentAdded("t1", Comment("c1", "reviewer", "comment", "Why?", "2026-11-20T10:00:00.000Z", 1)),
            FileViewed("package.json", "h1", "2026-11-20T10:00:00.000Z"),
            focus("10:00", "src/a.ts"), focus("10:05", None))], NOW)

        self.assertEqual(answer.never_checked, (NeverChecked("config", files=1, reviews=1),
                                                NeverChecked("docs", files=1, reviews=1)))

    def test_a_reviewers_comment_in_the_7_days_on_an_older_thread_checks_its_file(self):
        thread = ThreadOpened("t1", Anchor("README.md", "new", 1, 1, "x", "", None, None), "2026-11-20T10:00:00.000Z")
        replied = week_feedback([review(thread, comment("t1", "10:02"), focus("10:00", "src/a.ts"),
                                        focus("10:05", None))], NOW)
        agent_only = week_feedback([review(thread, comment("t1", "10:02", author="agent"), focus("10:00", "src/a.ts"),
                                           focus("10:05", None))], NOW)

        self.assertEqual((replied.never_checked, agent_only.never_checked),
                         ((), (NeverChecked("docs", files=1, reviews=1),)))

    def test_the_review_paths_files_are_the_reviews_files_too(self):
        answer = week_feedback([review(done(path="## 1 `a.ts`\nDepth: read, 10 min\n\n"
                                                  "### Side file: `app.css`\nIts style.\n"),
                                       focus("10:00", "a.ts"), focus("10:10", None))], NOW)

        self.assertEqual(answer.never_checked, (NeverChecked("styles", files=1, reviews=1),))

    def test_less_than_half_a_minute_is_no_time(self):
        answer = week_feedback([review(focus("10:00", "src/a.ts"), FocusChanged("package.json", at("10:05"), None),
                                       FocusChanged(None, "2026-12-05T10:05:20.000Z", None))], NOW)

        self.assertEqual(answer.never_checked, (NeverChecked("config", files=1, reviews=1),))


if __name__ == "__main__":
    unittest.main()
