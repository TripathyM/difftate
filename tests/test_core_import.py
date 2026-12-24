"""Seam: importing a shared review (GLOSSARY.md, Import; ADR 0013), with a fake
at every driven port.

The memory store keeps the review, and FakeCode is the checkout of the
reviewer who imports. The command's tests (test_import_command.py) show the
same through a running watcher, on git; these show each case of where a thread
goes, and of what is refused.
"""
import os
import sys
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core_fakes import FakeCode, FakeHistory, UnreadableCode  # noqa: E402
from difftate.adapters.outbound.memory_store import MemoryStore  # noqa: E402
from difftate.core.review.model import (  # noqa: E402
    Anchor, Comment, Conflict, CouldNotRead, NotAllowed, NotesInProgress, Review, Thread,
)
from difftate.core.review.use_cases.add_comment import add_comment  # noqa: E402
from difftate.core.review.use_cases.end_run import end_run  # noqa: E402
from difftate.core.review.use_cases.import_review import import_review  # noqa: E402
from difftate.core.review.use_cases.list_threads import list_threads  # noqa: E402
from difftate.core.review.use_cases.move_with_code import move_with_code  # noqa: E402
from difftate.core.review.use_cases.open_thread import open_thread  # noqa: E402
from difftate.core.review.use_cases.place_shared import place_shared  # noqa: E402
from difftate.core.review.use_cases.set_mode import set_mode  # noqa: E402
from difftate.core.review.use_cases.set_status import set_status  # noqa: E402
from difftate.core.review.use_cases.start_run import start_run  # noqa: E402
from difftate.core.review.use_cases.submit import submit  # noqa: E402
from difftate.main import bind_review  # noqa: E402

TIME = "2026-11-07T10:00:00.000Z"
APP = "def greet(name):\n    return f'hello {name}'\n"
CODE = "    return f'hello {name}'"


def a_comment(cid, body="Why?", by="Ann"):
    return Comment(cid, "reviewer", "comment", body, TIME, 0, by)


def a_thread(tid, *comments, anchor=None):
    return Thread(tid, anchor, comments=comments or (a_comment(f"{tid}-c1"),))


class ImportTest(unittest.TestCase):
    def setUp(self):
        self.store, self.notes, self.history = MemoryStore(), NotesInProgress(), FakeHistory()
        self.code = FakeCode({"app.py": APP}, base={"app.py": "def greet(name):\n    return 'hi ' + name\n"})
        set_mode(self.store, self.notes, self.history, "reviewer", "batched")

    def do_import(self, *threads, author="reviewer", of="feature"):
        return import_review(self.store, self.notes, self.code, self.history, author, threads,
                             place_shared(self.store, self.code, "feature", of, threads))

    def an_own_thread(self, anchor=None):
        return open_thread(self.store, self.notes, self.code, self.history, "reviewer", "Is this ready?",
                           anchor).thread.id

    def start_run(self, tid):
        start_run(self.store, self.notes, self.history, [self.listed()[tid].thread])

    def run_answers(self, tid):
        self.start_run(tid)
        add_comment(self.store, self.notes, self.history, "agent", tid, "reply", "Yes.")
        end_run(self.store, self.notes, self.history, "done")

    def listed(self):
        return {t.thread.id: t for t in list_threads(self.store, self.notes, self.code)}


class WhatIsAdded(ImportTest):
    def test_each_thread_is_added_held_with_its_ids_and_times(self):
        self.do_import(a_thread("t1", a_comment("c1", "Why?"), a_comment("c2", "And this?")), a_thread("t2"))

        listed = self.listed()
        self.assertEqual([(tid, t.state, t.thread.status) for tid, t in listed.items()],
                         [("t1", "held", "open"), ("t2", "held", "open")])
        self.assertEqual([(c.id, c.author, c.kind, c.body, c.time) for c in listed["t1"].thread.comments],
                         [("c1", "reviewer", "comment", "Why?", TIME), ("c2", "reviewer", "comment", "And this?", TIME)])


class ImportingAgain(ImportTest):
    def test_the_same_file_adds_nothing_and_records_nothing(self):
        self.do_import(a_thread("t1"), a_thread("t2"))
        kept, recorded = self.store.load(), list(self.history.recorded)

        imported = self.do_import(a_thread("t1"), a_thread("t2"))

        self.assertEqual((imported.threads, imported.comments, imported.reviewers), ((), 0, ()))
        self.assertEqual((self.store.load(), self.history.recorded), (kept, recorded))

    def test_a_newer_file_adds_only_its_new_threads_and_comments(self):
        self.do_import(a_thread("t1", a_comment("c1", "Why?")))

        imported = self.do_import(a_thread("t1", a_comment("c1", "Reworded"), a_comment("c2", "And this?", by="Bob")),
                                  a_thread("t2", a_comment("c3", by="Cy")))

        self.assertEqual([(c.id, c.body) for c in self.listed()["t1"].thread.comments],
                         [("c1", "Why?"), ("c2", "And this?")])
        self.assertEqual((imported.threads, imported.comments, imported.reviewers),
                         (("t2",), 2, ("Bob (imported)", "Cy (imported)")))

    def test_an_answered_open_thread_is_held_again_and_keeps_its_reply(self):
        tid = self.an_own_thread()
        submit(self.store, self.notes, self.history, "reviewer")
        self.run_answers(tid)
        self.assertEqual(self.listed()[tid].state, "replied")

        self.do_import(a_thread(tid, a_comment("c9", "I don't agree")))

        listed = self.listed()[tid]
        self.assertEqual(listed.state, "held")
        self.assertEqual([c.body for c in listed.thread.comments], ["Is this ready?", "Yes.", "I don't agree"])

    def test_a_resolved_thread_gets_the_comment_and_stays_resolved(self):
        tid = self.an_own_thread()
        set_status(self.store, self.notes, self.history, "reviewer", tid, "resolved", "Me")

        imported = self.do_import(a_thread(tid, a_comment("c9", "I don't agree")))

        listed = self.listed()[tid]
        self.assertEqual((listed.thread.status, listed.thread.status_by, listed.state), ("resolved", "Me", None))
        self.assertEqual([c.body for c in listed.thread.comments], ["Is this ready?", "I don't agree"])
        self.assertEqual(imported.closed, 1, "one comment is on a thread that isn't open")

    def test_a_comment_imported_during_a_run_is_held_once_the_run_ends(self):
        tid = self.an_own_thread()
        submit(self.store, self.notes, self.history, "reviewer")
        self.start_run(tid)

        self.do_import(a_thread(tid, a_comment("c9", "I don't agree")))
        end_run(self.store, self.notes, self.history, "done")

        self.assertEqual(self.listed()[tid].state, "held")


class WhatASubmitCovers(ImportTest):
    """ADR 0013: nothing from a file reaches a coding agent until the reviewer
    submits its thread. A submit submits the threads it names: the held ones."""

    def set_status(self, tid, status):
        set_status(self.store, self.notes, self.history, "reviewer", tid, status)

    def submit(self, tid=None):
        submit(self.store, self.notes, self.history, "reviewer", tid)

    def say(self, tid, body):
        add_comment(self.store, self.notes, self.history, "reviewer", tid, "comment", body)

    def state(self, tid):
        """The thread state, from the kept events alone: what a restarted watcher finds too."""
        return Review.from_events(self.store.load()).state(tid)

    def an_answered_thread(self):
        tid = self.an_own_thread()
        self.submit(tid)
        self.run_answers(tid)
        return tid

    def test_a_comment_imported_on_a_closed_thread_is_held_when_it_is_opened_after_another_submit(self):
        for status in ("resolved", "dismissed"):
            with self.subTest(status):
                tid = self.an_answered_thread()
                self.set_status(tid, status)
                self.do_import(a_thread(tid, a_comment(f"c-{status}", "Delete it all")))
                other = self.an_own_thread()

                self.submit()
                self.assertEqual(self.state(other), "waiting")
                self.set_status(tid, "open")

                self.assertEqual(self.state(tid), "held")
                self.submit()
                self.assertEqual(self.state(tid), "waiting")

    def test_a_comment_imported_during_a_run_is_listed_as_held_and_goes_with_a_submit_of_all(self):
        tid = self.an_own_thread()
        self.submit()
        self.start_run(tid)
        self.do_import(a_thread(tid, a_comment("c9", "Delete it all")))
        self.an_own_thread()
        self.assertEqual(Review.from_events(self.store.load()).mode_status().held[0], tid)

        self.submit()
        end_run(self.store, self.notes, self.history, "done")

        self.assertEqual(self.state(tid), "waiting")

    def test_a_later_comment_of_ones_own_does_not_take_the_imported_one_along(self):
        tid = self.an_answered_thread()
        self.set_status(tid, "resolved")
        self.do_import(a_thread(tid, a_comment("c9", "Delete it all")))
        self.say(tid, "Not sure")
        self.an_own_thread()

        self.submit()
        self.set_status(tid, "open")

        self.assertEqual(self.state(tid), "held")

    def test_a_submit_of_all_takes_ones_own_comment_on_a_working_thread_and_not_one_on_a_closed_thread(self):
        closed, working = self.an_answered_thread(), self.an_own_thread()
        self.set_status(closed, "resolved")
        self.submit()
        self.start_run(working)
        self.say(closed, "And this?")
        self.say(working, "And this?")
        self.an_own_thread()

        self.submit()
        end_run(self.store, self.notes, self.history, "done")
        self.set_status(closed, "open")

        self.assertEqual((self.state(closed), self.state(working)), ("held", "waiting"))

    def test_a_change_to_live_and_back_does_not_submit_a_comment_on_a_closed_thread(self):
        tid = self.an_answered_thread()
        self.set_status(tid, "resolved")
        self.do_import(a_thread(tid, a_comment("c9", "Delete it all")))

        for mode in ("live", "batched"):
            set_mode(self.store, self.notes, self.history, "reviewer", mode)
        self.set_status(tid, "open")

        self.assertEqual(self.state(tid), "held")


class ReviewerNames(ImportTest):
    def names(self, *given):
        self.do_import(*(a_thread(f"t{n}", a_comment(f"c{n}", by=by)) for n, by in enumerate(given)))
        return [t.thread.comments[0].by for t in self.listed().values()]

    def test_every_name_ends_with_imported_once_only(self):
        self.assertEqual(self.names("Ann", "Bob (imported)", "Cy (imported) (imported)", "Di(imported)", "(imported)"),
                         ["Ann (imported)", "Bob (imported)", "Cy (imported)", "Di (imported)", "(imported)"])

    def test_a_comment_with_no_name_still_says_it_was_imported(self):
        self.assertEqual(self.names(None), ["(imported)"])


def on_app(start=2, end=None, code=CODE, snapshot=None, side="new", view="", file="app.py"):
    return Anchor(file, side, start, end or start, code, view, snapshot)


class WhereAThreadGoes(ImportTest):
    """The lines, the snapshot and whether it is outdated: what FakeCode's
    checkout says of the shared code."""

    def version_of(self, text, file="app.py"):
        """The id of a version of the file this checkout has, as one it committed once."""
        return FakeCode._id(self.code, file, text)

    def place(self, anchor):
        imported = self.do_import(a_thread("t1", anchor=anchor))
        thread = self.listed()["t1"].thread
        self.assertEqual(imported.outdated, int(thread.outdated))
        return thread

    def test_on_the_same_version_it_stays_on_its_lines(self):
        same = self.version_of(APP)

        thread = self.place(on_app(snapshot=same))

        self.assertFalse(thread.outdated)
        self.assertEqual(thread.anchor, on_app(snapshot=same))

    def test_it_moves_to_its_codes_lines_from_a_version_this_checkout_has(self):
        reviewed = self.version_of(APP)
        self.code.files["app.py"] = "import os\n\n" + APP

        thread = self.place(on_app(snapshot=reviewed))

        self.assertFalse(thread.outdated)
        self.assertEqual((thread.anchor.start_line, thread.anchor.end_line, thread.anchor.code), (4, 4, CODE))
        self.code.files["app.py"] = "import os\n" + APP
        move_with_code(self.store, self.code, self.history)
        self.assertEqual(self.listed()["t1"].thread.anchor.start_line, 3, "it moves with its code from there")

    def test_when_its_code_changed_since_that_version_it_is_outdated_and_shows_the_shared_code(self):
        reviewed = self.version_of(APP)
        self.code.files["app.py"] = "def greet(name):\n    return name\n"

        thread = self.place(on_app(snapshot=reviewed))

        self.assertTrue(thread.outdated)
        self.assertEqual((thread.anchor.start_line, thread.anchor.code), (2, CODE))

    def test_without_that_version_the_shared_code_on_the_same_lines_places_it(self):
        self.code.files["app.py"] = APP + "# more\n"

        thread = self.place(on_app(snapshot="app.py@unknown"))

        self.assertFalse(thread.outdated)
        self.assertEqual(thread.anchor.start_line, 2)
        self.code.files["app.py"] = "import os\n" + APP
        move_with_code(self.store, self.code, self.history)
        self.assertEqual(self.listed()["t1"].thread.anchor.start_line, 3, "it moves with its code from here")

    def test_without_that_version_other_code_on_the_lines_makes_it_outdated(self):
        self.code.files["app.py"] = "import os\n" + APP

        for tid, snapshot in (("t1", "app.py@unknown"), ("t2", None)):
            self.do_import(a_thread(tid, anchor=on_app(snapshot=snapshot)))
            thread = self.listed()[tid].thread
            self.assertEqual((thread.outdated, thread.anchor.start_line, thread.anchor.code), (True, 2, CODE))

    def test_a_snapshot_whose_lines_are_not_the_shared_code_is_not_trusted(self):
        """The sharer's thread was outdated from the start: its code was never in its snapshot."""
        now = self.version_of(APP)

        thread = self.place(on_app(code="    return name", snapshot=now))

        self.assertEqual((thread.outdated, thread.anchor.code), (True, "    return name"))

    def test_a_file_that_is_gone_and_a_thread_with_no_code_are_outdated(self):
        for tid, anchor in (("t1", on_app(file="gone.py")), ("t2", on_app(code=None, snapshot=self.version_of(APP)))):
            self.do_import(a_thread(tid, anchor=anchor))
            self.assertTrue(self.listed()[tid].thread.outdated, tid)

    def test_code_not_on_its_side_of_the_view_is_looked_for_in_all_changes(self):
        """The view HEAD~1 is another commit here, or none: the staged view stands in for it."""
        self.code.views["staged"] = {}

        thread = self.place(on_app(snapshot=self.version_of(APP), view="staged"))

        self.assertEqual((thread.outdated, thread.anchor.view), (False, ""))

    def test_a_view_this_checkout_does_not_have_is_read_as_all_changes(self):
        placed, outdated = on_app(snapshot=self.version_of(APP), view="HEAD~3"), on_app(code="gone", view="HEAD~3")

        self.do_import(a_thread("t1", anchor=placed), a_thread("t2", anchor=outdated))

        self.assertEqual([(t.thread.outdated, t.thread.anchor.view) for t in self.listed().values()],
                         [(False, ""), (True, "")])

    def test_a_general_thread_has_no_place(self):
        thread = self.place(None)

        self.assertEqual((thread.outdated, thread.anchor), (False, None))

    def test_the_version_a_thread_is_on_is_kept(self):
        reviewed = self.version_of(APP)

        self.place(on_app(snapshot=reviewed))

        self.assertEqual(self.code.asked_to_keep, {reviewed})

    def test_code_that_cannot_be_read_adds_nothing(self):
        self.code = UnreadableCode()

        with self.assertRaises(CouldNotRead):
            self.do_import(a_thread("t0"), a_thread("t1", anchor=on_app()))

        self.assertEqual(self.listed(), {})


class WhileTheCodeIsRead(ImportTest):
    def test_the_review_answers_and_takes_a_comment_and_the_import_adds_to_it(self):
        """A large file takes git seconds to place: the review isn't locked meanwhile."""
        reading, go_on, versions = threading.Event(), threading.Event(), self.code.versions

        def slow_versions(files):
            reading.set()
            self.assertTrue(go_on.wait(10))
            return versions(files)
        self.code.versions = slow_versions
        review = bind_review(self.store, self.code, self.history, {"id": "r", "branch": "feature", "base": "main"})
        importing = threading.Thread(target=review.import_review, daemon=True,
                                     args=("reviewer", "feature", [a_thread("t1", anchor=on_app())]))
        importing.start()
        self.assertTrue(reading.wait(10))

        done = []
        mine = threading.Thread(target=lambda: done.append(review.open_thread("reviewer", "Mine")), daemon=True)
        mine.start()
        mine.join(5)
        self.assertEqual(len(done), 1, "it doesn't wait for the import")
        go_on.set()
        importing.join(10)

        self.assertEqual([t.thread.comments[0].body for t in review.list_threads()], ["Mine", "Why?"])


class WhatIsRefused(ImportTest):
    def assert_refused(self, error, says, *threads, **kwargs):
        """Refused with <error> that says <says>, and nothing is added: not the good thread before it either."""
        kept, recorded = self.store.load(), list(self.history.recorded)
        with self.assertRaisesRegex(error, says):
            self.do_import(a_thread("good"), *threads, **kwargs)
        self.assertEqual((self.store.load(), self.history.recorded), (kept, recorded))

    def test_a_live_review(self):
        set_mode(self.store, self.notes, self.history, "reviewer", "live")

        self.assert_refused(Conflict, "the review is live.*batched")

    def test_a_file_for_another_branch(self):
        self.assert_refused(Conflict, "for the branch 'other', and this review is of 'feature'", of="other")

    def test_anyone_but_a_reviewer(self):
        self.assert_refused(NotAllowed, "only a reviewer imports", author="agent")

    def test_while_another_branch_is_checked_out(self):
        self.code.checked_out = False

        self.assert_refused(Conflict, "another branch is checked out", a_thread("t1", anchor=on_app()))

    def test_a_checkout_while_the_code_is_read(self):
        versions = self.code.versions

        def then_a_checkout(files):
            self.code.checked_out = False
            return versions(files)
        self.code.versions = then_a_checkout

        self.assert_refused(Conflict, "another branch is checked out", a_thread("t1", anchor=on_app()))

    def test_a_comment_whose_id_is_in_another_thread_or_is_a_reply(self):
        tid = self.an_own_thread()
        [own] = self.listed()[tid].thread.comments
        reply = add_comment(self.store, self.notes, self.history, "agent", tid, "reply", "Yes.")
        note = add_comment(self.store, self.notes, self.history, "difftate", tid, "progress", "Thinking…")

        self.assert_refused(Conflict, "already", a_thread("t1", a_comment(own.id)))
        self.assert_refused(Conflict, "already", a_thread(tid, a_comment(reply.id)))
        self.assert_refused(Conflict, "already", a_thread(tid, a_comment(note.id)))

    def test_an_id_that_is_in_the_file_twice(self):
        self.assert_refused(Conflict, "twice", a_thread("t1"), a_thread("t1", a_comment("c2")))
        self.assert_refused(Conflict, "twice", a_thread("t1", a_comment("c1"), a_comment("c1")))
        self.assert_refused(Conflict, "twice", a_thread("t1", a_comment("c1")), a_thread("t2", a_comment("c1")))

    def test_a_thread_this_review_has_on_another_file_or_side(self):
        on_line, general = self.an_own_thread(on_app()), self.an_own_thread()

        for tid, anchor in ((on_line, None), (on_line, on_app(file="other.py")), (on_line, on_app(side="old")),
                            (general, on_app())):
            self.assert_refused(Conflict, "somewhere else", a_thread(tid, a_comment("c9"), anchor=anchor))

    def test_a_thread_whose_id_starts_like_another_ones(self):
        """A reply names a thread by the first 8 characters of its id."""
        tid = self.an_own_thread()

        self.assert_refused(Conflict, "starts like", a_thread(tid[:8] + "-x"))
        self.assert_refused(Conflict, "starts like", a_thread("12345678-a"), a_thread("12345678-b"))


if __name__ == "__main__":
    unittest.main()
