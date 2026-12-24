"""Seam: the local store over its review folder (beside the store contract in
test_stores.py, which it also passes).

The review in tests/fixtures/todays-review/ was written by the old LocalStore
(local.py), with every kind of line it wrote. The same events, appended to
the local store, give the same bytes in events.jsonl; that events.jsonl
loads; and the store restores and reports lines it didn't write, as the old
one did. Every folder is a temporary one.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core_fakes import FakeCode, FakeHistory, FakePictures, png  # noqa: E402
from difftate.adapters.outbound.history_files import HistoryFiles  # noqa: E402
from difftate.adapters.outbound.local_store import LocalStore  # noqa: E402
from difftate.adapters.outbound.local_store.lines import read_events  # noqa: E402
from difftate.adapters.inbound.review_api.json_format import thread_json  # noqa: E402
from difftate.core.review.model import (  # noqa: E402
    Anchor, Box, ClaimAnchor, Frame, Comment, CommentAdded, CouldNotRead, DoneCleared, DoneMarked, DoneUndone, ListedThread,
    FocusChanged, ModeChanged, NotesInProgress, Review, ReviewSubmitted, ThreadOpened,
)
from difftate.core.review.claims import Proof  # noqa: E402
from difftate.core.review.use_cases.add_comment import add_comment  # noqa: E402
from difftate.core.review.use_cases.list_threads import list_threads  # noqa: E402
from difftate.core.review.use_cases.mark_viewed import mark_viewed  # noqa: E402
from difftate.core.review.use_cases.open_thread import open_thread  # noqa: E402
from difftate.core.review.use_cases.set_status import set_status  # noqa: E402
from difftate.main import OpenReviews, bind_review  # noqa: E402
from test_core_replay import TODAYS_REVIEW, as_stored, read_today, run_as_today, with_no_names  # noqa: E402

TIME = "2026-11-07T10:00:00.000Z"
CLAIMS_WITH_A_PICTURE = ("Branch: feature\nCommit: 9c41e07\n\n"
                         "## Greets\nResult: OPEN\nThumbnail: /tmp/banner.png\n")


def read(path):
    with open(path, "rb") as f:
        return f.read()


class FocusAndPicturesOnASharedStore(unittest.TestCase):
    """Folders on one review share its store (#397): what one of them keeps, the focus events and a
    marked picture too, the other reads, and neither write is taken for a change from outside."""

    def test_two_folders_report_focus_and_keep_a_picture_without_a_warning(self):
        tmp = tempfile.mkdtemp(prefix="difftate-local-store-test-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        warnings = []
        opened = OpenReviews()
        pictures = FakePictures()

        def folder(cwd):
            common = opened.take(os.path.join(tmp, "git", "difftate"), cwd, "feature", "main",
                                 lambda ids, kept: warnings.append(ids))
            code = FakeCode({"app.py": "x = 1\n"}, base={}, claims=CLAIMS_WITH_A_PICTURE,
                            media={"/tmp/banner.png": png(100, 100)})
            return bind_review(common.store, code, FakeHistory(), common.store.review(),
                               common=common, pictures=pictures)

        one, other = folder("/one"), folder("/other")
        one.report_focus("app.py")
        tid = one.open_thread("reviewer", "Here?", claim_anchor=ClaimAnchor(
            "9c41e07", "Greets", "", "OPEN", media="/tmp/banner.png", box=Box(1, 2, 3, 4)),
            picture=png(100, 100)).thread.id
        other.report_focus(None)

        self.assertEqual(other.read_marked_picture(tid).file.read(), png(100, 100))
        self.assertEqual([t.thread.id for t in one.list_threads()], [tid])
        self.assertEqual([e.file for e in opened.take(os.path.join(tmp, "git", "difftate"), "/one", "feature", "main",
                                                      None).store.load() if isinstance(e, FocusChanged)],
                         ["app.py", None])
        self.assertEqual(warnings, [])


class TheLocalStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="difftate-local-store-test-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        # A review the old LocalStore wrote, in its own folder
        self.today_folder = os.path.join(self.tmp, "today")
        os.makedirs(self.today_folder)
        shutil.copy(os.path.join(TODAYS_REVIEW, "events.jsonl"), self.today_folder)
        self.today = read_today()
        ids = self.today["thread_ids"]
        self.threads = ids["moved"], ids["general"], ids["outdated"]
        self.today_file = os.path.join(self.today_folder, "events.jsonl")
        self.folder = os.path.join(self.tmp, "git", "difftate")
        self.warnings = []
        self.replaced = []  # for each warning, the file that holds what the restore replaced

    def tampered(self, thread_ids, kept):
        self.warnings.append(thread_ids)
        self.replaced.append(kept)

    def open_store(self, base="main"):
        return LocalStore.open(self.folder, branch="feature", base=base, on_tamper=self.tampered)

    def events_file(self, store):
        return os.path.join(store.folder, "events.jsonl")

    # ── The same lines as today ──────────────────────────────────────────────
    def test_the_same_events_give_the_same_lines_as_today(self):
        today = read(self.today_file)
        events = read_events(today.decode())
        store = self.open_store()

        store.append(events[:3])
        for event in events[3:]:
            store.append([event])

        self.assertEqual(read(self.events_file(store)), today)

    def test_the_core_keeps_a_review_in_it_and_the_review_history_gets_the_same_lines(self):
        store, notes, history_folder = self.open_store(), NotesInProgress(), os.path.join(self.tmp, "history-new")
        history = HistoryFiles({"review": "r"}, history_folder)
        code = FakeCode({"app.py": "def greet(name):\n    return 'hi ' + name\n"}, diff_hashes={"app.py": "h1"})
        tid = open_thread(store, notes, code, history, "reviewer", "Why concatenate?",
                          Anchor("app.py", "new", 2, 2)).thread.id
        add_comment(store, notes, history, "difftate", tid, "progress", "Thinking…")  # not final: not kept
        add_comment(store, notes, history, "agent", tid, "reply", "It was there before.")
        set_status(store, notes, history, "reviewer", tid, "resolved")
        mark_viewed(store, code, history, "app.py")

        [(thread, state, *_)] = list_threads(self.open_store(), NotesInProgress(), code)
        self.assertEqual([(c.kind, c.body) for c in thread.comments],
                         [("comment", "Why concatenate?"), ("reply", "It was there before.")])
        self.assertEqual((thread.status, thread.anchor.code, state), ("resolved", "    return 'hi ' + name", None))
        stored = [json.loads(line) for line in read(self.events_file(store)).splitlines()]
        [month] = os.listdir(history_folder)
        with open(os.path.join(history_folder, month)) as f:
            self.assertEqual([json.loads(line) for line in f], [dict(line, review="r") for line in stored])
        self.assertEqual([line["type"] for line in stored], ["opened", "comment", "comment", "status", "viewed"])

    def test_a_claim_anchor_is_kept_in_its_opened_line_and_loads_back_as_it_was(self):
        on_proof = ClaimAnchor("abc1234", "Greets", "ticket line 1", "VERIFIED", Proof("PASS", "the unit tests"))
        opened = [ThreadOpened("t1", None, TIME, on_proof),
                  ThreadOpened("t2", None, TIME, ClaimAnchor("abc1234", "Greets", "", "OPEN"))]
        store = self.open_store()

        store.append(opened)

        lines = [json.loads(line) for line in read(self.events_file(store)).splitlines()]
        self.assertEqual(lines[0], {"type": "opened", "thread": "t1", "anchor": None, "time": TIME, "claimAnchor": {
            "commit": "abc1234", "title": "Greets", "source": "ticket line 1", "result": "VERIFIED",
            "proof": {"verdict": "PASS", "text": "the unit tests"}}})
        self.assertIsNone(lines[1]["claimAnchor"]["proof"])
        self.assertEqual(LocalStore(store.folder).load(), opened)

    def test_a_marked_picture_keeps_its_media_box_and_hash_in_the_opened_line_and_loads_back(self):
        marked = ClaimAnchor("abc1234", "Greets", "", "OPEN", media="/tmp/run/greet.png", box=Box(1, 2, 3, 4),
                             picture="ab" * 32)
        store = self.open_store()

        store.append([ThreadOpened("t1", None, TIME, marked)])

        [line] = [json.loads(line) for line in read(self.events_file(store)).splitlines()]
        self.assertEqual({k: line["claimAnchor"][k] for k in ("media", "box", "picture")},
                         {"media": "/tmp/run/greet.png", "box": {"x": 1, "y": 2, "w": 3, "h": 4}, "picture": "ab" * 32})
        self.assertEqual(LocalStore(store.folder).load(), [ThreadOpened("t1", None, TIME, marked)])

    def test_a_frame_of_a_video_keeps_its_times_in_the_opened_line_and_loads_back(self):
        on_video = ClaimAnchor("abc1234", "Greets", "", "OPEN", media="/tmp/run/e2e.webm", picture="ab" * 32,
                               frame=Frame(1.0, 4.5))
        store = self.open_store()

        store.append([ThreadOpened("t1", None, TIME, on_video)])

        [line] = [json.loads(line) for line in read(self.events_file(store)).splitlines()]
        self.assertEqual({k: line["claimAnchor"][k] for k in ("media", "box", "frame")},
                         {"media": "/tmp/run/e2e.webm", "box": None, "frame": {"start": 1.0, "end": 4.5}})
        self.assertEqual(LocalStore(store.folder).load(), [ThreadOpened("t1", None, TIME, on_video)])

    def test_the_done_marks_are_lines_of_their_own_and_load_back_as_they_were(self):
        marks = [DoneMarked("a" * 40, TIME), DoneUndone("a" * 40, TIME), DoneCleared("b" * 40, TIME)]
        store = self.open_store()

        store.append(marks)

        self.assertEqual([json.loads(line) for line in read(self.events_file(store)).splitlines()], [
            {"type": "done", "commit": "a" * 40, "time": TIME},
            {"type": "undone", "commit": "a" * 40, "time": TIME},
            {"type": "done-cleared", "commit": "b" * 40, "time": TIME}])
        self.assertEqual(LocalStore(store.folder).load(), marks)

    def test_text_with_any_line_separator_in_it_loads_back_as_it_was(self):
        """U+2028 and U+0085 end a line for str.splitlines, not in the events file."""
        said = [ThreadOpened("t1", Anchor("a.py", "new", 1, 1, "x\u2028y\x85z"), TIME),
                CommentAdded("t1", Comment("c1", "reviewer", "comment", "a\u2029b", TIME, 1))]
        store = self.open_store()

        store.append(said)

        self.assertEqual(LocalStore(store.folder).load(), said)

    def test_an_imported_comment_says_so_in_its_line_and_any_other_is_the_line_it_always_was(self):
        said = [ThreadOpened("t1", None, TIME),
                CommentAdded("t1", Comment("c1", "reviewer", "comment", "Why?", TIME, 1, "Ann (imported)", imported=True)),
                CommentAdded("t1", Comment("c2", "reviewer", "comment", "Hm", TIME, 2, "Ann (imported)"))]
        store = self.open_store()

        store.append(said)

        self.assertEqual([json.loads(line).get("imported", "none") for line in read(self.events_file(store)).splitlines()],
                         ["none", True, "none"])
        self.assertEqual(LocalStore(store.folder).load(), said)

    def test_a_submit_of_one_thread_says_so_in_its_line_and_a_plain_one_is_the_line_it_always_was(self):
        submits = [ReviewSubmitted(("t1", "t2"), TIME), ReviewSubmitted(("t3",), TIME, alone=True)]
        store = self.open_store()

        store.append(submits)

        self.assertEqual([json.loads(line) for line in read(self.events_file(store)).splitlines()], [
            {"type": "submitted", "threads": ["t1", "t2"], "time": TIME},
            {"type": "submitted", "threads": ["t3"], "time": TIME, "alone": True}])
        self.assertEqual(self.open_store().load(), submits)

    def test_a_submit_names_the_comments_it_sent_and_a_change_to_live_that_it_sends_no_others(self):
        said = [ReviewSubmitted(("t1",), TIME, comments=("c1", "c2")),
                ReviewSubmitted(("t3",), TIME, alone=True, comments=("c3",)),
                ModeChanged("live", TIME, listed_only=True), ModeChanged("batched", TIME)]
        store = self.open_store()

        store.append(said)

        self.assertEqual([json.loads(line) for line in read(self.events_file(store)).splitlines()], [
            {"type": "submitted", "threads": ["t1"], "time": TIME, "comments": ["c1", "c2"]},
            {"type": "submitted", "threads": ["t3"], "time": TIME, "alone": True, "comments": ["c3"]},
            {"type": "mode", "mode": "live", "time": TIME, "listedOnly": True},
            {"type": "mode", "mode": "batched", "time": TIME}])
        self.assertEqual(self.open_store().load(), said)

    def test_a_review_that_was_never_started_is_not_found_and_looking_for_it_starts_nothing(self):
        self.assertIsNone(LocalStore.find(self.folder, "feature", "main"))
        self.assertFalse(os.path.exists(self.folder))

        started = self.open_store()
        started.append([DoneMarked("a" * 40, TIME)])

        found = LocalStore.find(self.folder, "feature", "main")
        self.assertEqual(found.load(), [DoneMarked("a" * 40, TIME)])
        self.assertEqual(found.review(), started.review())
        self.assertIsNone(LocalStore.find(self.folder, "other", "main"))

    # ── Existing reviews load ────────────────────────────────────────────────
    def test_an_events_file_written_today_loads(self):
        store = LocalStore(self.today_folder)
        review = Review.from_events(store.load())

        self.assertEqual([as_stored(thread_json(ListedThread(t, None))) for t in review.threads()],
                         with_no_names(self.today["threads"]))
        self.assertEqual([run_as_today(r) for r in review.runs()], self.today["runs"])
        self.assertEqual(review.viewed(), self.today["viewed"])

    def test_a_review_written_today_goes_on_in_the_new_store(self):
        moved = self.threads[0]
        reply = Comment("r9", "agent", "reply", "Done.", TIME, 99)
        before = read(self.today_file)
        LocalStore(self.today_folder).append([CommentAdded(moved, reply)])

        self.assertTrue(read(self.today_file).startswith(before), "only appended")
        reopened = Review.from_events(LocalStore(self.today_folder).load())
        self.assertEqual(reopened.thread(moved).comments[-1], reply)

    def test_a_line_that_holds_no_event_is_skipped(self):
        with open(self.today_file, "a") as f:
            f.write('{"type": "comment", "thread": "x"\n')  # cut short
        self.assertEqual(LocalStore(self.today_folder).load(), read_events(read(self.today_file).decode()))

    # ── The review's folder ──────────────────────────────────────────────────
    def test_the_review_is_one_branch_against_its_base(self):
        store = self.open_store()

        review = store.review()
        self.assertEqual((review["branch"], review["base"]), ("feature", "main"))
        with open(os.path.join(store.folder, "review.json")) as f:
            self.assertEqual({k: v for k, v in json.load(f).items() if k != "started"}, review)
        self.assertEqual(self.open_store().review(), review, "reused")
        self.assertNotEqual(self.open_store(base="develop").review()["id"], review["id"],
                            "another base is another review")

    def test_the_reviews_it_keeps_are_the_review_folders_there(self):
        self.assertEqual(LocalStore.review_ids(self.folder), [], "none yet")
        main, develop = self.open_store().review()["id"], self.open_store(base="develop").review()["id"]

        self.assertEqual(sorted(LocalStore.review_ids(self.folder)), sorted([main, develop]))

        shutil.rmtree(os.path.join(self.folder, "reviews", develop))
        self.assertEqual(LocalStore.review_ids(self.folder), [main])

    def test_lines_are_only_appended(self):
        store = self.open_store()
        store.append([ThreadOpened("t1", None, TIME)])
        before = read(self.events_file(store))

        store.append([CommentAdded("t1", Comment("c1", "reviewer", "comment", "Hi", TIME, 1))])

        self.assertTrue(read(self.events_file(store)).startswith(before))

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes anywhere")
    def test_a_review_it_cannot_write_is_not_kept(self):
        store = self.open_store()
        os.chmod(store.folder, 0o500)
        self.addCleanup(os.chmod, store.folder, 0o700)

        with self.assertRaises(CouldNotRead):
            store.append([ThreadOpened("t1", None, TIME)])
        self.assertEqual(store.load(), [])

    # ── Lines it didn't write ────────────────────────────────────────────────
    def test_lines_the_store_didnt_write_are_restored_and_reported(self):
        shutil.copytree(self.today_folder, os.path.join(self.folder, "copy"))
        store = LocalStore(os.path.join(self.folder, "copy"), on_tamper=self.tampered)
        events = store.load()
        kept = read(self.events_file(store))
        moved, general, outdated = self.threads

        # An edit (a comment changed by hand) and an appended line (a forged reply)
        text = kept.decode().replace('"Why an f-string?"', '"Fine."')
        text += json.dumps({"type": "comment", "thread": general, "id": "x", "author": "agent", "kind": "reply",
                            "body": "Forged.", "time": TIME, "seq": 99}) + "\n"
        with open(self.events_file(store), "w") as f:
            f.write(text)

        self.assertEqual(store.load(), events)
        self.assertEqual(read(self.events_file(store)), kept)
        self.assertEqual(self.warnings, [sorted([moved, general])])
        store.load()
        self.assertEqual(len(self.warnings), 1, "reported once")

    def test_a_line_appended_by_another_is_restored_before_the_stores_own(self):
        store = self.open_store()
        store.append([ThreadOpened("t1", None, TIME)])
        with open(self.events_file(store), "a") as f:
            f.write(json.dumps({"type": "status", "thread": "t1", "status": "resolved", "time": TIME}) + "\n")

        store.append([CommentAdded("t1", Comment("c1", "reviewer", "comment", "Hi", TIME, 1))])

        self.assertEqual(self.warnings, [["t1"]])
        self.assertEqual(read_events(read(self.events_file(store)).decode()), store.load())
        self.assertEqual([type(e).__name__ for e in store.load()], ["ThreadOpened", "CommentAdded"])

    def test_a_deleted_events_file_is_restored(self):
        store = self.open_store()
        store.append([ThreadOpened("t1", None, TIME)])
        kept = read(self.events_file(store))
        os.remove(self.events_file(store))

        self.assertEqual(store.load(), [ThreadOpened("t1", None, TIME)])
        self.assertEqual(read(self.events_file(store)), kept)
        self.assertEqual(self.warnings, [["t1"]])

    def test_what_each_restore_replaces_is_kept_beside_the_review(self):
        store = self.open_store()
        store.append([ThreadOpened("t1", None, TIME)])
        theirs = [b"written by someone else\n", b"and again\n"]

        for content in theirs:
            with open(self.events_file(store), "wb") as f:
                f.write(content)
            store.load()

        self.assertEqual([read(path) for path in self.replaced], theirs)
        self.assertEqual({os.path.dirname(path) for path in self.replaced}, {store.folder})
        self.assertEqual(store.load(), [ThreadOpened("t1", None, TIME)])

    def test_a_restore_of_a_deleted_events_file_has_nothing_to_keep(self):
        store = self.open_store()
        store.append([ThreadOpened("t1", None, TIME)])
        os.remove(self.events_file(store))

        store.load()

        self.assertEqual(self.replaced, [None])
        self.assertEqual(sorted(os.listdir(store.folder)), ["events.jsonl", "review.json"])

    def test_a_file_touched_but_unchanged_is_not_reported(self):
        store = self.open_store()
        store.append([ThreadOpened("t1", None, TIME)])
        st = os.stat(self.events_file(store))
        os.utime(self.events_file(store), ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))

        store.load()

        self.assertEqual(self.warnings, [])


if __name__ == "__main__":
    unittest.main()
