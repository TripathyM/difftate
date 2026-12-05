"""Seam: exporting a review (GLOSSARY.md, Export), with a fake at every driven
port.

The export is the review's commit messages, every thread in full with its
thread status and thread state, which threads need an answer, and how to
reply: and no other instruction. It keeps nothing.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core_fakes import FakeCode, FakeHistory, FakePictures, png  # noqa: E402
from difftate.adapters.outbound.memory_store import MemoryStore  # noqa: E402
from difftate.core.changes.model import ChangesSince  # noqa: E402
from difftate.core.review.claims import Proof  # noqa: E402
from difftate.core.review.model import Anchor, Box, ClaimAnchor, CouldNotRead, Frame, NotesInProgress, NotFound  # noqa: E402
from difftate.core.review.use_cases.add_comment import add_comment  # noqa: E402
from difftate.core.review.use_cases.end_run import end_run  # noqa: E402
from difftate.core.review.use_cases.export_review import export_review  # noqa: E402
from difftate.core.review.use_cases.list_threads import list_threads  # noqa: E402
from difftate.core.review.use_cases.open_thread import open_thread  # noqa: E402
from difftate.core.review.use_cases.set_mode import set_mode  # noqa: E402
from difftate.core.review.use_cases.set_status import set_status  # noqa: E402
from difftate.core.review.use_cases.start_run import start_run  # noqa: E402


def reply_command(folder=None, name=None):
    """How the fake reply channel names its command: with the folder and the agent name when given."""
    return "dt-reply" + ("" if folder is None else f" --folder {folder}") + ("" if name is None else f" --by {name}")


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.code = FakeCode({"app.py": "def greet(name):\n    return f'hello {name}'\n"},
                             base={"app.py": "def greet(name):\n    return 'hi ' + name\n"}, messages=["Greet with an f-string\n\nIt reads better than +.", "Spell out three"])
        self.history = FakeHistory()
        self.notes = NotesInProgress()

    def a_thread(self, body="Why an f-string?", by=None):
        anchor = Anchor("app.py", "new", 2, 2, view="")
        return open_thread(self.store, self.notes, self.code, self.history, "reviewer", body, anchor,
                           by=by).thread.id

    def reply(self, tid, body="Because it reads better.", by=None, via=None):
        """A run on the thread answers it: the reply comes after the run took its comments."""
        threads = [t.thread for t in list_threads(self.store, self.notes, self.code) if t.thread.id == tid]
        start_run(self.store, self.notes, self.history, threads)
        add_comment(self.store, self.notes, self.history, "agent", tid, "reply", body, by, via)
        end_run(self.store, self.notes, self.history, "done")

    def export(self, folder=None, code=None, thread=None, name=None):
        return export_review(self.store, self.notes, code or self.code, reply_command, folder, thread, name)

    def section(self, text, heading):
        """The part of <text> under <heading> (its line starts with it), up to the next heading."""
        start = next(i for i, line in enumerate(text.split("\n")) if line.startswith(heading))
        lines = text.split("\n")[start:]
        end = next((i for i, line in enumerate(lines[1:], 1) if line.startswith("## ")), len(lines))
        return "\n".join(lines[:end])


class TheCommitMessages(ExportTest):
    def test_come_oldest_first_each_in_full(self):
        text = self.export()

        self.assertIn("## The decisions behind the code", text)
        self.assertLess(text.index("Greet with an f-string\n\nIt reads better than +."), text.index("Spell out three"))

    def test_have_no_section_when_there_are_none(self):
        text = self.export(code=FakeCode(self.code.files))

        self.assertNotIn("decisions behind the code", text)

    def test_that_cant_be_read_fail_the_export_instead_of_leaving_them_out(self):
        class Unreadable(FakeCode):
            def commit_messages(self):
                raise CouldNotRead("could not read the review's commits")

        with self.assertRaises(CouldNotRead):
            self.export(code=Unreadable(self.code.files))


class TheThreads(ExportTest):
    def test_all_come_in_full_open_resolved_and_dismissed_each_with_its_thread_status(self):
        open_one = self.a_thread("Why an f-string?")
        resolved = self.a_thread("Use a constant here.")
        dismissed = self.a_thread("Rename it to hi?")
        for tid in (open_one, resolved, dismissed):
            self.reply(tid, f"Answer {tid[:8]}.")
        set_status(self.store, self.notes, self.history, "reviewer", resolved, "resolved")
        set_status(self.store, self.notes, self.history, "reviewer", dismissed, "dismissed")

        text = self.export()

        self.assertIn(f"### Thread {open_one[:8]} — app.py:2 — open", text)
        self.assertIn(f"### Thread {resolved[:8]} — app.py:2 — resolved", text)
        self.assertIn(f"### Thread {dismissed[:8]} — app.py:2 — dismissed", text)
        self.assertIn("reviewer: Use a constant here.\ncoding agent: Answer " + resolved[:8] + ".", text)

    def test_show_their_comments_and_replies_uncut_in_order_without_notes(self):
        tid = self.a_thread("First.", by="Ada")
        long_middle = "See " + "why " * 100 + "https://example.com/a-link-at-the-end"
        add_comment(self.store, self.notes, self.history, "reviewer", tid, "comment", long_middle)
        self.reply(tid, "Done.")
        add_comment(self.store, self.notes, self.history, "difftate", tid, "progress", "**Working** on it")

        text = self.export()

        self.assertLess(text.index("reviewer Ada: First."), text.index(long_middle))
        self.assertLess(text.index(long_middle), text.index("coding agent: Done."))
        self.assertNotIn("**", text)

    def test_show_a_named_reply_as_agent_and_its_name_and_an_unnamed_one_as_before(self):
        tid = self.a_thread("Ready?", by="security-bot")
        self.reply(tid, "From the run.", by="opus", via="run")
        self.reply(tid, "From a session.", by="security-pass", via="session")
        self.reply(tid, "From before names.")

        text = self.export()

        self.assertIn("reviewer security-bot: Ready?\nagent opus: From the run.\n"
                      "agent security-pass: From a session.\ncoding agent: From before names.", text)

    def test_show_the_code_they_were_written_on(self):
        self.a_thread()

        self.assertIn("Code:\n```\n    return f'hello {name}'\n```", self.export())

    def test_show_an_outdated_thread_as_such_with_the_code_it_was_written_on(self):
        version = self.code.changeset("").versions["app.py"].new
        self.code.files["app.py"] = self.code.files["app.py"].replace("hello", "hi")
        anchor = Anchor("app.py", "new", 2, 2, "    return f'hello {name}'", view="", snapshot_id=version)
        tid = open_thread(self.store, self.notes, self.code, self.history, "reviewer", "Why hello?", anchor).thread.id

        text = self.export()

        self.assertIn(f"### Thread {tid[:8]} — app.py:2 — open (waiting) — outdated", text)
        self.assertIn("Code when the thread was written:\n```\n    return f'hello {name}'\n```", text)

    def test_name_the_thread_state_of_an_open_thread_and_none_for_the_others(self):
        waiting = self.a_thread("Waiting.")
        replied = self.a_thread("Replied.")
        resolved = self.a_thread("Resolved.")
        self.reply(replied)
        self.reply(resolved)
        set_status(self.store, self.notes, self.history, "reviewer", resolved, "resolved")

        text = self.export()

        self.assertIn(f"### Thread {waiting[:8]} — app.py:2 — open (waiting)", text)
        self.assertIn(f"### Thread {replied[:8]} — app.py:2 — open (replied)", text)
        self.assertIn(f"### Thread {resolved[:8]} — app.py:2 — resolved\n", text)

    def test_name_the_held_state_of_a_thread_in_a_batched_review(self):
        set_mode(self.store, self.notes, self.history, "reviewer", "batched")
        tid = self.a_thread("Held until I submit.")

        self.assertIn(f"### Thread {tid[:8]} — app.py:2 — open (held)", self.export())

    def test_include_a_general_thread(self):
        tid = open_thread(self.store, self.notes, self.code, self.history, "reviewer", "Is this ready?").thread.id

        self.assertIn(f"### Thread {tid[:8]} — general thread (not tied to a line) — open (waiting)", self.export())


class TheThreadsThatNeedAnAnswer(ExportTest):
    def test_are_the_open_threads_with_no_reply_to_the_latest_comment_and_are_marked_as_such(self):
        waiting = self.a_thread("Waiting.")
        replied = self.a_thread("Replied.")
        resolved = self.a_thread("Resolved, no reply.")
        self.reply(replied)
        set_status(self.store, self.notes, self.history, "reviewer", resolved, "resolved")
        set_mode(self.store, self.notes, self.history, "reviewer", "batched")
        held = self.a_thread("Held.")

        text = self.export()

        needing = self.section(text, "## Threads that need an answer")
        self.assertIn("(2)", needing.split("\n")[0])
        self.assertIn(f"### Thread {waiting[:8]}", needing)
        self.assertIn(f"### Thread {held[:8]}", needing)
        others = self.section(text, "## Other threads")
        self.assertIn("(2)", others.split("\n")[0])
        self.assertIn(f"### Thread {replied[:8]}", others)
        self.assertIn(f"### Thread {resolved[:8]}", others)
        self.assertNotIn(f"### Thread {replied[:8]}", needing)

    def test_say_so_when_there_are_none(self):
        self.reply(self.a_thread())

        needing = self.section(self.export(), "## Threads that need an answer")

        self.assertIn("(0)", needing)
        self.assertIn("None.", needing)

    def test_say_so_when_the_review_has_no_thread_at_all(self):
        text = self.export()

        self.assertIn("(0)", self.section(text, "## Threads that need an answer"))
        self.assertIn("(0)", self.section(text, "## Other threads"))


class HowToReply(ExportTest):
    def test_names_the_command_for_the_session(self):
        self.a_thread()

        how = self.section(self.export(), "## How to reply")

        self.assertIn('dt-reply <thread> "<answer>"', how)
        self.assertNotIn("--folder", how)

    def test_names_the_folder_in_the_command_when_one_was_given(self):
        self.a_thread()

        how = self.section(self.export(folder="/work/demo"), "## How to reply")

        self.assertIn('dt-reply --folder /work/demo <thread> "<answer>"', how)

    def test_names_the_agent_name_in_the_command_when_one_was_given(self):
        self.a_thread()

        how = self.section(self.export(name="security-pass"), "## How to reply")
        both = self.section(self.export(folder="/work/demo", name="security-pass"), "## How to reply")

        self.assertIn('dt-reply --by security-pass <thread> "<answer>"', how)
        self.assertIn('dt-reply --folder /work/demo --by security-pass <thread> "<answer>"', both)

    def test_comes_last(self):
        self.a_thread()

        text = self.export()

        self.assertGreater(text.index("## How to reply"), text.index("## Other threads"))
        self.assertTrue(text.index("## How to reply") > text.index("## Threads that need an answer"))


class TheRules(ExportTest):
    def test_the_export_gives_no_instruction_but_how_to_reply(self):
        self.a_thread()

        text = self.export()

        for rule in ("Change code", "NEVER", "Never", "Rules:", "Simplified Technical English", "Summarize"):
            self.assertNotIn(rule, text)

    def test_exporting_changes_no_thread_and_keeps_and_records_nothing(self):
        self.a_thread()
        events, recorded = list(self.store.load()), list(self.history.recorded)

        self.export()
        self.export(folder="/work/demo")

        self.assertEqual(self.store.load(), events)
        self.assertEqual(self.history.recorded, recorded)


class OneThread(ExportTest):
    def test_keeps_the_intro_the_commit_messages_that_thread_in_full_and_how_to_reply(self):
        wanted = self.a_thread("Why an f-string?")
        other = self.a_thread("Rename it to hi?")
        self.reply(wanted, "Because it reads better.")

        for given in (wanted, wanted[:8]):
            text = self.export(thread=given)

            self.assertIn("# Review export", text)
            self.assertIn("Spell out three", text)
            self.assertIn(f"### Thread {wanted[:8]} — app.py:2 — open", text)
            self.assertIn("coding agent: Because it reads better.", text)
            self.assertNotIn(f"Thread {other[:8]}", text)
            self.assertNotIn("Rename it to hi?", text)
            self.assertIn("## How to reply", text)

    def test_a_thread_that_is_not_in_the_review_is_refused(self):
        self.a_thread()

        with self.assertRaises(NotFound):
            self.export(thread="deadbeef")

    def test_an_empty_thread_id_is_refused_not_taken_for_every_thread(self):
        self.a_thread()

        with self.assertRaises(NotFound):
            self.export(thread="")


# The six-AC file of spec #376: AC 1-3 VERIFIED, AC 4 VERIFIED on src/login.py (changed since), AC 5 FAILED, AC 6 OPEN
SIX_ACS = ("Branch: <branch>\nCommit: abc1234\n\n"
           + "".join(f"## Holds {n}\nAC: {n}\nResult: VERIFIED\nCode: `src/other.py`\n\n" for n in (1, 2, 3))
           + "## Logs in\nAC: 4\nResult: VERIFIED\nCode: `src/login.py`\n\n"
           + "## Locks out\nAC: 5\nResult: FAILED\nCode: `src/other.py`\n\n"
           + "## Resets\nAC: 6\nResult: OPEN\nCode: `src/other.py`\n")


class TheDeskCheckPart(ExportTest):
    """A whole-review export says how the desk check stands, after the intro and before the commit messages (#376)."""

    def with_desk_check(self, text, branch="feature"):
        self.code.claims = text.replace("<branch>", branch)
        self.code.since = {"abc1234": ChangesSince(("src/login.py",), 2)}

    def test_names_the_file_the_verified_commit_how_far_behind_and_the_four_counts(self):
        self.with_desk_check(SIX_ACS)

        text = self.export()

        self.assertIn("\n\n## Desk check\n\ndesk-check.md, verified at abc1234, 2 commits behind: "
                      "3 VERIFIED · 1 FAILED · 1 OPEN · 1 Stale\n\n## The decisions behind the code", text)
        self.assertLess(text.index("# Review export"), text.index("## Desk check"))

    def test_the_intro_says_what_the_part_is(self):
        self.with_desk_check(SIX_ACS)

        intro = self.export().split("\n## ", 1)[0]

        self.assertIn("'## Desk check'", intro)

    def test_with_no_desk_check_file_there_is_no_part(self):
        self.code.claims = None

        text = self.export()

        self.assertNotIn("Desk check", text.split("\n## ", 1)[1])

    def test_a_file_out_of_shape_says_it_can_t_be_read_and_why(self):
        self.with_desk_check(SIX_ACS.replace("Commit: abc1234\n", ""))

        self.assertIn("## Desk check\n\ndesk-check.md can't be read: no Commit: line before the first AC\n\n",
                      self.export())

    def test_another_branch_s_desk_check_says_so_with_no_counts(self):
        self.with_desk_check(SIX_ACS, branch="other/branch")

        self.assertIn("## Desk check\n\ndesk-check.md is for another branch (other/branch): no counts\n\n",
                      self.export())

    def test_a_one_thread_export_has_no_part(self):
        self.with_desk_check(SIX_ACS)
        tid = open_thread(self.store, self.notes, self.code, self.history, "reviewer", "Why does it lock out?",
                          claim_anchor=ClaimAnchor("abc1234", "Locks out", "", "FAILED")).thread.id

        text = self.export(thread=tid[:8])

        self.assertIn("AC 5 · Locks out", text)
        self.assertNotIn("\n## Desk check\n", text)


class AClaimThread(ExportTest):
    def test_alone_has_its_claim_its_code_lines_and_its_proof_under_its_heading(self):
        self.code.claims = ("Branch: feature\nCommit: 9c41e07\n\n## Greets\nAC: 3 (S2)\nSource: ticket line 1\nResult: VERIFIED\n"
                            "Code: `app.py:1-2`\n\n- PASS: the unit tests\n")
        self.code.since = {"9c41e07": ChangesSince((), 1)}
        tid = open_thread(self.store, self.notes, self.code, self.history, "reviewer", "Which tests?",
                          claim_anchor=ClaimAnchor("9c41e07", "Greets", "ticket line 1", "VERIFIED",
                                                   Proof("PASS", "the unit tests"))).thread.id

        text = self.export(thread=tid[:8])

        self.assertIn(f"### Thread {tid[:8]} — AC 3 · Greets — open (waiting)\nTitle: Greets\n"
                      "Source: ticket line 1\nResult: VERIFIED; verified at 9c41e07, 1 commit behind; not Stale\n"
                      "Code: app.py:1-2\nProof 1: PASS: the unit tests\nreviewer: Which tests?", text)

        self.code.claims = None
        self.assertIn("— outdated: desk-check.md no longer has this AC or proof\n"
                      "Outdated: what the reviewer saw then, at 9c41e07:", self.export(thread=tid[:8]))


    def test_with_a_marked_picture_has_the_media_the_box_and_where_the_picture_is(self):
        self.code.claims = ("Branch: feature\nCommit: 9c41e07\n\n## Greets\nSource: ticket line 1\nResult: VERIFIED\n"
                            "Thumbnail: /tmp/run/greet.png\n")
        pictures = FakePictures()
        tid = open_thread(self.store, self.notes, self.code, self.history, "reviewer", "Why this word?",
                          claim_anchor=ClaimAnchor("9c41e07", "Greets", "ticket line 1", "VERIFIED",
                                                   media="/tmp/run/greet.png", box=Box(1, 2, 3, 4)),
                          picture=png(10, 10), pictures=pictures).thread.id

        text = export_review(self.store, self.notes, self.code, reply_command, thread=tid[:8], pictures=pictures)

        sha = next(iter(pictures.kept))
        self.assertIn("Media: /tmp/run/greet.png\nBox: 1 2 3 4 (x y w h, pixels of the media)\n"
                      f"Picture: /pictures/{sha}.png (the media with the box drawn on it: open it)\n"
                      "reviewer: Why this word?", text)


    def test_on_a_video_frame_has_the_frame_time_and_says_more_frames_may_be_taken(self):
        self.code.claims = ("Branch: feature\nCommit: 9c41e07\n\n## Greets\nSource: ticket line 1\nResult: VERIFIED\n\n"
                            "- PASS: the e2e [video](/tmp/run/e2e.mp4)\n")
        pictures = FakePictures()
        tid = open_thread(self.store, self.notes, self.code, self.history, "reviewer", "What moves here?",
                          claim_anchor=ClaimAnchor("9c41e07", "Greets", "ticket line 1", "VERIFIED",
                                                   media="/tmp/run/e2e.mp4", frame=Frame(3.25, 3.25)),
                          picture=png(10, 10), pictures=pictures).thread.id

        text = export_review(self.store, self.notes, self.code, reply_command, thread=tid[:8], pictures=pictures)

        self.assertIn("Media: /tmp/run/e2e.mp4\nFrame: 0:03.25\nPicture: ", text)
        self.assertIn("'Frame:' or 'Frames:'", text)


if __name__ == "__main__":
    unittest.main()
