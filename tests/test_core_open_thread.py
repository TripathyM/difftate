"""Seam: the open_thread use case, with a fake at every driven port.

The memory store keeps the review, a fake code reader stands in for git, and
a fake history keeps what it was asked to record.
"""
import hashlib
import os
import sys
import unittest
from dataclasses import replace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core_fakes import CodeThatCantKeep, FakeCode, FakeHistory, FakePictures, UnreadableCode, png  # noqa: E402
from difftate.adapters.outbound.memory_store import MemoryStore  # noqa: E402
from difftate.core.changes.model import FileInView  # noqa: E402
from difftate.core.review.claims import Proof  # noqa: E402
from difftate.core.review.model import Anchor, Box, ClaimAnchor, Frame, Conflict, CouldNotRead, NotAllowed, NotesInProgress, Review  # noqa: E402
from difftate.core.review.use_cases.open_thread import open_thread  # noqa: E402

BASE = "def greet(name):\n    return 'hi ' + name\n"
APP = "def greet(name):\n    return f'hello {name}'\n"
# Line 2 of app.py, as the viewer showed it: the same as the file, or changed since
SHOWN = Anchor("app.py", "new", 2, 2, code="    return f'hello {name}'")
CHANGED_SINCE = Anchor("app.py", "new", 2, 2, code="    return 'hello ' + name")
NEW_APP = FileInView("app.py", "new")


class OpeningAThread(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.code = FakeCode({"app.py": APP}, base={"app.py": BASE})
        self.history = FakeHistory()

    def open_a_thread(self, *args):
        return open_thread(self.store, NotesInProgress(), self.code, self.history, *args).thread

    def test_a_review_rebuilt_from_the_store_holds_the_thread_that_was_opened(self):
        thread = self.open_a_thread("reviewer", "Why an f-string?", SHOWN)

        rebuilt = Review.from_events(self.store.load())

        self.assertEqual(rebuilt.thread(thread.id), thread)
        self.assertEqual(thread.anchor.snapshot_id, self.code.versions([FileInView("app.py", "new")])[
            FileInView("app.py", "new")], "the file as it was then")
        self.assertEqual(thread.anchor.commit, "commit-1")
        self.assertFalse(thread.outdated)

    def test_the_history_records_exactly_the_events_the_store_kept(self):
        self.open_a_thread("reviewer", "Is this ready?")
        self.open_a_thread("reviewer", "Why an f-string?", Anchor("app.py", "new", 2, 2))

        self.assertEqual(len(self.store.load()), 4)
        self.assertEqual(self.history.recorded, self.store.load())

    def test_the_code_reader_keeps_the_snapshot_of_each_thread_that_moves_with_its_code(self):
        first = self.open_a_thread("reviewer", "Why an f-string?", SHOWN)
        self.code.files["app.py"] = "import os\n" + APP
        second = self.open_a_thread("reviewer", "Why an f-string here?", Anchor("app.py", "new", 3, 3))
        self.open_a_thread("reviewer", "Is this ready?")

        self.assertEqual(self.code.asked_to_keep, {first.anchor.snapshot_id, second.anchor.snapshot_id})
        self.assertNotEqual(first.anchor.snapshot_id, second.anchor.snapshot_id)

    def test_a_thread_whose_snapshot_cant_be_kept_now_is_opened_all_the_same(self):
        self.code = CodeThatCantKeep({"app.py": APP})

        thread = self.open_a_thread("reviewer", "Why an f-string?", SHOWN)

        self.assertEqual(Review.from_events(self.store.load()).thread(thread.id), thread)

    def test_an_outdated_threads_snapshot_is_kept_too(self):
        thread = self.open_a_thread("reviewer", "Why an f-string?", CHANGED_SINCE)

        self.assertEqual(self.code.asked_to_keep, {thread.anchor.snapshot_id}, "for the review history")

    def test_a_thread_whose_code_changed_since_the_viewer_showed_it_is_outdated_at_once(self):
        thread = self.open_a_thread("reviewer", "Why an f-string?", CHANGED_SINCE)

        self.assertTrue(thread.outdated)
        self.assertTrue(Review.from_events(self.store.load()).thread(thread.id).outdated)

    # ── On the version the viewer showed ─────────────────────────────────────
    def shown(self):
        """The version of app.py the viewer shows now: its id, as the changeset names it."""
        return self.code.changeset("").versions["app.py"].new

    def test_a_thread_on_code_that_only_moved_since_the_viewer_showed_it_moves_with_its_code(self):
        version = self.shown()
        self.code.files["app.py"] = "import os\nimport sys\n" + APP

        thread = self.open_a_thread("reviewer", "Why an f-string?", replace(SHOWN, snapshot_id=version))

        self.assertFalse(thread.outdated)
        self.assertEqual((thread.anchor.start_line, thread.anchor.end_line), (4, 4))
        self.assertEqual(thread.anchor.code, SHOWN.code)
        self.assertEqual(thread.anchor.snapshot_id, self.code.versions([NEW_APP])[NEW_APP], "the file now")
        self.assertEqual(Review.from_events(self.store.load()).thread(thread.id), thread)
        self.assertEqual(self.code.asked_to_keep, {version, thread.anchor.snapshot_id}, "both, for the history")

    def test_a_thread_on_code_that_changed_since_the_viewer_showed_it_is_outdated_on_that_version(self):
        version = self.shown()
        self.code.files["app.py"] = APP.replace("hello", "hi")

        thread = self.open_a_thread("reviewer", "Why an f-string?", replace(SHOWN, snapshot_id=version))

        self.assertTrue(thread.outdated)
        self.assertEqual((thread.anchor.start_line, thread.anchor.snapshot_id), (2, version),
                         "it shows the code it was written on")

    def test_a_change_below_the_code_leaves_the_thread_on_its_lines(self):
        version = self.shown()
        self.code.files["app.py"] = APP + "\nprint(greet('you'))\n"

        thread = self.open_a_thread("reviewer", "Why an f-string?", replace(SHOWN, snapshot_id=version))

        self.assertFalse(thread.outdated)
        self.assertEqual((thread.anchor.start_line, thread.anchor.end_line), (2, 2))

    def test_a_version_the_code_reader_doesnt_have_is_as_if_the_viewer_gave_none(self):
        self.code.files["app.py"] = "import os\nimport sys\n" + APP

        thread = self.open_a_thread("reviewer", "Why an f-string?", replace(SHOWN, snapshot_id="no-such-version"))

        self.assertTrue(thread.outdated, "line 2 of the file now has other code")
        self.assertEqual(thread.anchor.snapshot_id, self.code.versions([NEW_APP])[NEW_APP])

    def test_a_version_without_the_viewers_code_on_those_lines_is_as_if_the_viewer_gave_none(self):
        version = self.shown()

        thread = self.open_a_thread("reviewer", "Why?", replace(CHANGED_SINCE, snapshot_id=version))

        self.assertTrue(thread.outdated)
        self.assertEqual(thread.anchor.code, CHANGED_SINCE.code)

    def test_a_general_thread_opens_with_no_anchor(self):
        thread = self.open_a_thread("reviewer", "Is this ready?")

        self.assertIsNone(thread.anchor)
        self.assertFalse(thread.outdated)
        self.assertEqual([c.body for c in thread.comments], ["Is this ready?"])

    def test_a_thread_opens_waiting_or_queued_while_a_run_works_on_others(self):
        opened = open_thread(self.store, NotesInProgress(), self.code, self.history, "reviewer", "Is this ready?")
        self.assertEqual(opened.state, "waiting")

        self.store.append(Review.from_events(self.store.load()).start_run([opened.thread.id]))
        during = open_thread(self.store, NotesInProgress(), self.code, self.history, "reviewer", "And the docs?")

        self.assertEqual(during.state, "queued")

    def test_anyone_but_a_reviewer_is_not_allowed_and_nothing_is_kept(self):
        with self.assertRaises(NotAllowed):
            self.open_a_thread("agent", "I opened this myself")

        self.assertEqual(self.store.load(), [])
        self.assertEqual(self.history.recorded, [])

    def test_code_that_cannot_be_read_keeps_nothing(self):
        with self.assertRaises(CouldNotRead):
            open_thread(self.store, NotesInProgress(), UnreadableCode(), self.history, "reviewer", "Why?", Anchor("app.py", "new", 2, 2))

        self.assertEqual(self.store.load(), [])
        self.assertEqual(self.history.recorded, [])

    def test_while_another_branch_is_checked_out_it_conflicts_without_reading_the_code(self):
        self.code.checked_out = False

        with self.assertRaises(Conflict):
            self.open_a_thread("reviewer", "Why an f-string?", SHOWN)

        self.assertEqual(self.code.reads, 0)
        self.assertEqual(self.store.load(), [])


ON_A_PROOF = ClaimAnchor("abc1234", "A declined card says why", "ticket, acceptance 3", "FAILED",
                         Proof("FAIL", "the e2e shows an empty banner [video](/tmp/run/1.webm)"))


class OpeningAThreadOnAClaim(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.code = FakeCode({"app.py": APP})
        self.history = FakeHistory()

    def open_on(self, claim_anchor):
        return open_thread(self.store, NotesInProgress(), self.code, self.history, "reviewer", "Why empty?",
                           claim_anchor=claim_anchor).thread

    def test_keeps_the_claim_anchor_with_no_code_anchor_and_reads_no_code(self):
        thread = self.open_on(ON_A_PROOF)

        self.assertEqual(Review.from_events(self.store.load()).thread(thread.id), thread)
        self.assertEqual(thread.claim_anchor, ON_A_PROOF)
        self.assertIsNone(thread.anchor)
        self.assertEqual(self.code.reads, 0)

    def test_a_claim_anchor_with_no_title_or_no_result_is_refused_and_nothing_is_kept(self):
        for refused in (replace(ON_A_PROOF, title=" "), replace(ON_A_PROOF, result="")):
            with self.assertRaises(NotAllowed):
                self.open_on(refused)

        self.assertEqual(self.store.load(), [])

    def test_a_thread_has_a_code_anchor_or_a_claim_anchor_not_both(self):
        with self.assertRaises(NotAllowed):
            open_thread(self.store, NotesInProgress(), self.code, self.history, "reviewer", "Both?", SHOWN,
                        claim_anchor=ON_A_PROOF)


CLAIMS = ("Branch: feature\nCommit: abc1234\n\n## A declined card says why\nSource: ticket, acceptance 3\n"
          "Result: FAILED\nThumbnail: /tmp/run/banner.png\n\n- FAIL: the e2e shows an empty banner [shot](/tmp/run/1.png) [video](/tmp/run/e2e.webm)\n")
PNG = png(100, 100, b"the screenshot with a box drawn on it")
ON_THE_THUMBNAIL = replace(ON_A_PROOF, proof=None, media="/tmp/run/banner.png", box=Box(10, 20, 30, 40))


class OpeningAThreadWithAMarkedPicture(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.code = FakeCode({"app.py": APP}, claims=CLAIMS)
        self.pictures = FakePictures()

    def open_on(self, claim_anchor, picture=PNG):
        return open_thread(self.store, NotesInProgress(), self.code, FakeHistory(), "reviewer", "Why empty here?",
                           claim_anchor=claim_anchor, picture=picture, pictures=self.pictures).thread

    def test_a_box_on_a_screenshot_keeps_the_media_the_box_and_the_pictures_hash(self):
        thread = self.open_on(ON_THE_THUMBNAIL)

        sha = hashlib.sha256(PNG).hexdigest()
        self.assertEqual(thread.claim_anchor, replace(ON_THE_THUMBNAIL, picture=sha))
        self.assertEqual(Review.from_events(self.store.load()).thread(thread.id), thread)
        self.assertEqual(self.pictures.kept, {sha: PNG})

    def test_a_proofs_image_link_may_be_marked_too(self):
        thread = self.open_on(replace(ON_A_PROOF, media="/tmp/run/1.png", box=Box(0, 0, 1, 1)))

        self.assertEqual(thread.claim_anchor.media, "/tmp/run/1.png")

    def test_a_picture_that_is_not_a_png_or_over_5_mb_or_for_media_claims_md_doesnt_name_is_refused(self):
        refused = [(ON_THE_THUMBNAIL, b"GIF89a" + b"x" * 20), (ON_THE_THUMBNAIL, b"\x89PNG\r\n\x1a\n" + b"no IHDR here"),
                   (replace(ON_THE_THUMBNAIL, box=Box(80, 20, 30, 40)), PNG),  # past the picture's right edge
                   (replace(ON_THE_THUMBNAIL, box=Box(10, 70, 30, 40)), PNG),
                   (replace(ON_THE_THUMBNAIL, media="/tmp/run/e2e.webm"), PNG),  # a video needs a frame time
                   (ON_THE_THUMBNAIL, PNG + b"x" * (5 * 1024 * 1024)),
                   (replace(ON_THE_THUMBNAIL, media="/etc/passwd.png"), PNG)]
        for claim_anchor, picture in refused:
            with self.assertRaises(NotAllowed):
                self.open_on(claim_anchor, picture)
        self.code.claims = None
        with self.assertRaises(NotAllowed):
            self.open_on(ON_THE_THUMBNAIL)

        self.assertEqual(self.store.load(), [])
        self.assertEqual(self.pictures.kept, {})

    def test_media_a_box_and_a_picture_go_together(self):
        for claim_anchor, picture in ((ON_THE_THUMBNAIL, None), (replace(ON_THE_THUMBNAIL, box=None), PNG),
                                      (replace(ON_THE_THUMBNAIL, media=None), PNG), (ON_A_PROOF, PNG),
                                      (replace(ON_THE_THUMBNAIL, box=Box(0, 0, 0, 5)), PNG)):
            with self.assertRaises(NotAllowed):
                self.open_on(claim_anchor, picture)

        self.assertEqual(self.store.load(), [])
        self.assertEqual(self.pictures.kept, {})

    def test_a_picture_with_no_claim_anchor_is_refused(self):
        with self.assertRaises(NotAllowed):
            open_thread(self.store, NotesInProgress(), self.code, FakeHistory(), "reviewer", "Hi",
                        picture=PNG, pictures=self.pictures)

        self.assertEqual(self.pictures.kept, {})

    def test_the_picture_is_not_kept_when_the_rules_refuse_the_thread(self):
        with self.assertRaises(NotAllowed):
            open_thread(self.store, NotesInProgress(), self.code, FakeHistory(), "agent", "Hi",
                        claim_anchor=ON_THE_THUMBNAIL, picture=PNG, pictures=self.pictures)

        self.assertEqual(self.pictures.kept, {})


ON_THE_VIDEO = replace(ON_A_PROOF, media="/tmp/run/e2e.webm", box=Box(10, 20, 30, 40), frame=Frame(3.25, 3.25))


class OpeningAThreadOnAVideoFrame(unittest.TestCase):
    """A box on a paused video frame, or a range of frames (#359): the
    picture is one frame of the video, the claim anchor keeps the times."""
    def setUp(self):
        self.store = MemoryStore()
        self.code = FakeCode({"app.py": APP}, claims=CLAIMS)
        self.pictures = FakePictures()

    def open_on(self, claim_anchor, picture=PNG):
        return open_thread(self.store, NotesInProgress(), self.code, FakeHistory(), "reviewer", "Why empty here?",
                           claim_anchor=claim_anchor, picture=picture, pictures=self.pictures).thread

    def test_a_box_on_a_paused_frame_keeps_the_frame_time_with_the_media_and_box(self):
        thread = self.open_on(ON_THE_VIDEO)

        self.assertEqual(thread.claim_anchor, replace(ON_THE_VIDEO, picture=hashlib.sha256(PNG).hexdigest()))
        self.assertEqual(Review.from_events(self.store.load()).thread(thread.id), thread)

    def test_a_range_of_frames_needs_no_box(self):
        thread = self.open_on(replace(ON_THE_VIDEO, box=None, frame=Frame(1.0, 4.5)))

        self.assertEqual((thread.claim_anchor.frame, thread.claim_anchor.box), (Frame(1.0, 4.5), None))

    def test_a_frame_goes_only_on_a_video_with_its_picture_and_in_order(self):
        refused = [(replace(ON_THE_VIDEO, frame=None), PNG),  # a video with no frame time
                   (replace(ON_THE_VIDEO, media="/tmp/run/1.png"), PNG),  # a frame on a picture
                   (ON_THE_VIDEO, None), (replace(ON_THE_VIDEO, media=None, box=None), PNG),
                   (replace(ON_THE_VIDEO, frame=Frame(4.5, 1.0)), PNG), (replace(ON_THE_VIDEO, frame=Frame(-1.0, 2.0)), PNG),
                   (replace(ON_THE_VIDEO, media="/tmp/run/other.webm"), PNG),  # a video desk-check.md doesn't name
                   (replace(ON_THE_VIDEO, frame=Frame(0.0, float("inf"))), PNG), (replace(ON_THE_VIDEO, frame=Frame(1e308, 1e308)), PNG),
                   (replace(ON_THE_VIDEO, frame=Frame(float("nan"), 1.0)), PNG)]
        for claim_anchor, picture in refused:
            with self.subTest(claim_anchor=claim_anchor, picture=picture is not None), self.assertRaises(NotAllowed):
                self.open_on(claim_anchor, picture)

        self.assertEqual(self.store.load(), [])
        self.assertEqual(self.pictures.kept, {})


if __name__ == "__main__":
    unittest.main()
