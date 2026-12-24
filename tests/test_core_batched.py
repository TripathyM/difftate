"""Seam: the review mode, held threads and Submit (GLOSSARY.md, Review mode),
with a fake at every driven port.

The memory store keeps the review and a fake history keeps what it was asked
to record. The watcher tests show the same through a running watcher; these
show each case of the held rule.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core_fakes import FakeCode, FakeHistory  # noqa: E402
from difftate.adapters.outbound.memory_store import MemoryStore  # noqa: E402
from difftate.core.review.model import (  # noqa: E402
    ClaimAnchor, Conflict, ModeChanged, NotAllowed, NotesInProgress, NotFound, Review, ReviewSubmitted,
)
from difftate.core.review.use_cases.add_comment import add_comment  # noqa: E402
from difftate.core.review.use_cases.carry_mode import carry_mode  # noqa: E402
from difftate.core.review.use_cases.end_run import end_run  # noqa: E402
from difftate.core.review.use_cases.list_threads import list_threads  # noqa: E402
from difftate.core.review.use_cases.open_thread import open_thread  # noqa: E402
from difftate.core.review.use_cases.read_mode import read_mode  # noqa: E402
from difftate.core.review.use_cases.set_mode import set_mode  # noqa: E402
from difftate.core.review.use_cases.set_status import set_status  # noqa: E402
from difftate.core.review.use_cases.start_run import start_run  # noqa: E402
from difftate.core.review.use_cases.submit import submit  # noqa: E402


class BatchedTest(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.code = FakeCode({})
        self.history = FakeHistory()
        self.notes = NotesInProgress()

    def a_thread(self, body="Is this ready?"):
        return open_thread(self.store, self.notes, self.code, self.history, "reviewer", body).thread.id

    def comment(self, tid, body="And the tests?"):
        add_comment(self.store, self.notes, self.history, "reviewer", tid, "comment", body)

    def reply(self, tid, body="Yes."):
        add_comment(self.store, self.notes, self.history, "agent", tid, "reply", body)

    def change_mode(self, mode="batched"):
        return set_mode(self.store, self.notes, self.history, "reviewer", mode)

    def submit(self, author="reviewer", thread_id=None):
        return submit(self.store, self.notes, self.history, author, thread_id)

    def states(self):
        return {t.thread.id: t.state for t in list_threads(self.store, self.notes, self.code)}

    def thread(self, tid):
        return next(t.thread for t in list_threads(self.store, self.notes, self.code) if t.thread.id == tid)

    def run_on(self, *tids):
        threads = [t.thread for t in list_threads(self.store, self.notes, self.code) if t.thread.id in tids]
        started = start_run(self.store, self.notes, self.history, threads)
        return started and started.run

    def end(self, outcome="done"):
        end_run(self.store, self.notes, self.history, outcome)

    def held_comments(self, tid):
        """The bodies of the comments the thread lists as held."""
        listed = next(t for t in list_threads(self.store, self.notes, self.code) if t.thread.id == tid)
        return [c.body for c in listed.thread.comments if c.id in listed.held]

    def set_status(self, tid, status):
        set_status(self.store, self.notes, self.history, "reviewer", tid, status)

    def waiting(self):
        return [tid for tid, state in self.states().items() if state == "waiting"]


class ANewReview(BatchedTest):
    def test_is_live_with_nothing_held(self):
        status = read_mode(self.store)

        self.assertEqual((status.mode, status.held), ("live", ()))

    def test_a_comment_waits_for_a_run_as_today(self):
        tid = self.a_thread()

        self.assertEqual(self.states(), {tid: "waiting"})


class ABatchedReview(BatchedTest):
    def test_a_new_comment_makes_its_thread_held_and_nothing_waits_for_a_run(self):
        self.change_mode()

        tid = self.a_thread()

        self.assertEqual(self.states(), {tid: "held"})
        self.assertEqual(read_mode(self.store).held, (tid,))

    def test_a_follow_up_on_a_replied_thread_is_held_too(self):
        tid = self.a_thread()
        self.run_on(tid)
        self.reply(tid)
        end_run(self.store, self.notes, self.history, "done")
        self.change_mode()

        self.comment(tid, "One more thing")

        self.assertEqual(self.states(), {tid: "held"})

    def test_a_comment_written_while_live_that_no_run_has_yet_is_held_too(self):
        tid = self.a_thread()

        self.change_mode()

        self.assertEqual(self.states(), {tid: "held"})

    def test_a_thread_queued_behind_a_run_is_held_with_its_later_comment(self):
        busy, queued = self.a_thread(), self.a_thread("And this?")
        self.run_on(busy)
        self.change_mode()
        self.comment(queued, "One more thing")

        end_run(self.store, self.notes, self.history, "done")

        self.assertEqual(self.states()[queued], "held")
        self.assertEqual(self.submit().submitted, (queued,))
        self.assertEqual(self.run_on(queued).sent, tuple(c.id for c in self.thread(queued).comments))

    def test_submit_makes_every_held_thread_wait_for_one_run_and_names_them(self):
        self.change_mode()
        first, second = self.a_thread(), self.a_thread("And this?")

        status = self.submit()

        self.assertEqual(self.states(), {first: "waiting", second: "waiting"})
        self.assertEqual((status.mode, status.held, status.submitted), ("batched", (), (first, second)))
        run = self.run_on(first, second)
        self.assertEqual(run.threads, (first, second))

    def test_submit_while_a_run_is_busy_queues_the_held_threads(self):
        busy = self.a_thread()
        self.run_on(busy)
        self.change_mode()
        tid = self.a_thread("And this?")

        self.submit()

        self.assertEqual(self.states(), {busy: "working", tid: "queued"})

    def test_submit_with_nothing_held_sends_nothing_and_keeps_nothing(self):
        self.change_mode()
        kept = self.store.load()

        status = self.submit()

        self.assertEqual(status.submitted, ())
        self.assertEqual(self.store.load(), kept)

    def test_a_comment_after_a_submit_is_held_again(self):
        self.change_mode()
        tid = self.a_thread()
        self.submit()
        self.run_on(tid)
        self.reply(tid)
        end_run(self.store, self.notes, self.history, "done")

        self.comment(tid)

        self.assertEqual(self.states(), {tid: "held"})

    def test_changing_to_live_submits_the_held_threads(self):
        self.change_mode()
        tid = self.a_thread()

        status = self.change_mode("live")

        self.assertEqual(self.states(), {tid: "waiting"})
        self.assertEqual((status.mode, status.held, status.submitted), ("live", (), (tid,)))
        kinds = [type(e).__name__ for e in self.store.load()][-2:]
        self.assertEqual(kinds, ["ReviewSubmitted", "ModeChanged"], "the switch is a submit too")

    def test_changing_to_batched_leaves_a_run_in_progress_alone(self):
        tid = self.a_thread()
        self.run_on(tid)

        self.change_mode()

        self.assertEqual(self.states(), {tid: "working"})

    def test_a_follow_up_on_a_thread_a_run_is_working_on_is_held_once_the_run_ends(self):
        tid = self.a_thread()
        self.run_on(tid)
        self.change_mode()
        self.comment(tid)
        self.reply(tid)

        end_run(self.store, self.notes, self.history, "done")

        self.assertEqual(self.states(), {tid: "held"}, "the run's reply was not to the held comment")

    def test_a_reply_on_a_thread_held_with_a_comment_from_before_batched_makes_it_replied(self):
        tid = self.a_thread()
        self.change_mode()
        self.comment(tid)

        self.reply(tid)

        self.assertEqual(self.states(), {tid: "replied"})
        self.assertEqual(self.submit().submitted, ())

    def test_a_reply_on_a_held_thread_makes_it_replied_and_a_later_submit_does_not_send_it(self):
        self.change_mode()
        answered, other = self.a_thread(), self.a_thread("And this?")

        self.reply(answered)

        self.assertEqual(self.states(), {answered: "replied", other: "held"})
        self.assertEqual(self.submit().submitted, (other,))
        self.assertEqual(self.waiting(), [other])

    def test_a_held_thread_resolved_is_not_held(self):
        self.change_mode()
        tid = self.a_thread()

        set_status(self.store, self.notes, self.history, "reviewer", tid, "resolved")

        self.assertEqual(read_mode(self.store).held, ())

    def test_a_thread_resolved_while_held_and_reopened_in_a_live_review_waits(self):
        self.change_mode()
        tid = self.a_thread()
        set_status(self.store, self.notes, self.history, "reviewer", tid, "resolved")
        self.change_mode("live")

        set_status(self.store, self.notes, self.history, "reviewer", tid, "open")

        self.assertEqual(self.states(), {tid: "waiting"})


class AFollowUpOnAWorkingThread(BatchedTest):
    def asked_live_then_batched(self):
        tid = self.a_thread("Q1")
        self.run_on(tid)
        self.change_mode()
        self.comment(tid, "Q2")
        return tid

    def test_is_listed_as_held_while_the_thread_stays_working(self):
        tid = self.asked_live_then_batched()

        self.assertEqual(self.states(), {tid: "working"})
        self.assertEqual(read_mode(self.store).held, (tid,))
        self.assertEqual(self.held_comments(tid), ["Q2"])

    def test_stays_held_under_the_runs_answer(self):
        tid = self.asked_live_then_batched()

        self.reply(tid, "A1")
        self.end()

        self.assertEqual(self.states(), {tid: "held"})
        self.assertEqual(self.held_comments(tid), ["Q2"])

    def test_a_submit_names_it_and_it_goes_in_the_next_run(self):
        for thread_id in (False, True):
            with self.subTest(alone=thread_id):
                tid = self.asked_live_then_batched()

                status = self.submit(thread_id=tid if thread_id else None)

                self.assertEqual((status.submitted, status.held), ((tid,), ()))
                self.assertEqual(self.states()[tid], "working")
                self.assertEqual(self.held_comments(tid), [])
                self.end()
                self.assertEqual(self.states()[tid], "waiting")
                self.set_status(tid, "resolved")
                self.change_mode("live")


class ACommentSubmittedAndAnotherWrittenSince(BatchedTest):
    """What a submit sent goes in the next run, whatever was written after it."""

    def submitted_on_a_working_thread_then_written_again(self):
        self.change_mode()
        tid = self.a_thread("Q1")
        self.submit()
        self.run_on(tid)
        self.comment(tid, "Q2")
        self.submit()
        self.comment(tid, "Q3")
        self.end()
        return tid

    def test_the_thread_waits_for_a_run_and_says_it_holds_one(self):
        tid = self.submitted_on_a_working_thread_then_written_again()

        self.assertEqual(self.states(), {tid: "waiting"})
        self.assertEqual(read_mode(self.store).held, (tid,))
        self.assertEqual(self.held_comments(tid), ["Q3"])

    def test_the_next_run_is_sent_the_submitted_one_only_and_the_other_stays_held(self):
        tid = self.submitted_on_a_working_thread_then_written_again()

        run = self.run_on(tid)

        bodies = {c.id: c.body for c in self.thread(tid).comments}
        self.assertEqual([bodies[cid] for cid in run.sent], ["Q2"])
        self.end()
        self.assertEqual(self.states(), {tid: "held"})
        self.assertEqual(self.held_comments(tid), ["Q3"])

    def test_a_reply_from_an_agent_session_does_not_drop_the_submitted_one(self):
        tid = self.submitted_on_a_working_thread_then_written_again()

        self.reply(tid)

        self.assertEqual(self.states(), {tid: "waiting"})
        self.assertEqual(len(self.run_on(tid).sent), 1)

    def test_so_it_is_for_a_thread_queued_behind_a_run(self):
        busy = self.a_thread()
        self.run_on(busy)
        self.change_mode()
        tid = self.a_thread("Q1")
        self.submit()
        self.comment(tid, "Q2")

        self.assertEqual(self.states()[tid], "queued")
        self.assertEqual(self.held_comments(tid), ["Q2"])


class WhatASubmitSends(BatchedTest):
    def closed_with_a_held_comment(self, status="resolved"):
        tid = self.a_thread("Drop it?")
        self.set_status(tid, status)
        return tid

    def test_is_what_was_listed_and_not_a_comment_on_a_closed_thread(self):
        self.change_mode()
        closed, listed = self.closed_with_a_held_comment(), self.a_thread()
        before = read_mode(self.store).held

        status = self.submit()

        self.assertEqual((before, status.submitted), ((listed,), (listed,)))
        self.set_status(closed, "open")
        self.assertEqual(self.states()[closed], "held")
        self.assertEqual(self.held_comments(closed), ["Drop it?"])

    def test_a_change_to_live_and_back_does_not_send_a_comment_on_a_closed_thread(self):
        for other_held in (False, True):
            with self.subTest(other_held=other_held):
                self.change_mode("batched")
                closed = self.closed_with_a_held_comment("dismissed")
                if other_held:
                    self.a_thread()

                self.change_mode("live")
                self.change_mode("batched")
                self.set_status(closed, "open")

                self.assertEqual(self.states()[closed], "held")

    def test_no_run_is_shown_one_after_a_change_to_live_either(self):
        self.change_mode()
        closed = self.closed_with_a_held_comment()

        self.change_mode("live")
        other = self.a_thread()
        started = start_run(self.store, self.notes, self.history, [self.thread(other)])

        [listed] = [t for t in started.threads if t.thread.id == closed]
        self.assertEqual(listed.hidden, {c.id for c in listed.thread.comments})
        self.end()
        self.set_status(closed, "open")
        self.assertEqual(self.states()[closed], "waiting", "a live review sends what is open")

    def test_what_a_submit_covered_stays_covered_on_a_thread_closed_and_reopened(self):
        self.change_mode()
        tid = self.a_thread()
        self.submit()

        self.set_status(tid, "resolved")
        self.set_status(tid, "open")

        self.assertEqual(self.states(), {tid: "waiting"})


class ARunsStart(BatchedTest):
    def test_takes_no_thread_that_is_held_by_the_time_it_is_recorded(self):
        first, second = self.a_thread(), self.a_thread()
        threads = [self.thread(first), self.thread(second)]  # as Dispatch read them, live
        self.change_mode()
        self.submit(thread_id=second)

        started = start_run(self.store, self.notes, self.history, threads)

        self.assertEqual(started.run.threads, (second,))
        self.assertEqual(self.states(), {first: "held", second: "working"})
        self.assertEqual({t.thread.id: t.state for t in started.threads}, {first: "held", second: "waiting"})

    def test_records_nothing_when_every_thread_is_held_by_then(self):
        tid = self.a_thread()
        threads = [self.thread(tid)]
        self.change_mode()
        kept = len(self.store.load())

        self.assertIsNone(start_run(self.store, self.notes, self.history, threads))
        self.assertEqual(len(self.store.load()), kept)


class LogsFromBefore(BatchedTest):
    """A "submitted" event with no comments, and a change to live that says
    nothing of what it covers, as every one was before: they cover all."""

    def test_a_submit_of_all_covers_a_comment_on_a_closed_thread(self):
        self.change_mode()
        closed, other = self.a_thread(), self.a_thread()
        self.set_status(closed, "resolved")
        self.store.append([ReviewSubmitted((other,), "2026-12-01T10:00:00.000Z")])

        self.set_status(closed, "open")

        self.assertEqual(self.states(), {closed: "waiting", other: "waiting"})

    def test_a_change_to_live_covers_a_comment_on_a_closed_thread(self):
        self.change_mode()
        closed = self.a_thread()
        self.set_status(closed, "resolved")
        self.store.append([ModeChanged("live", "2026-12-01T10:00:00.000Z"),
                           ModeChanged("batched", "2026-12-01T10:01:00.000Z")])

        self.set_status(closed, "open")

        self.assertEqual(self.states(), {closed: "waiting"})


class SubmittingOneThread(BatchedTest):
    def test_only_that_thread_waits_and_the_others_stay_held_in_a_batched_review(self):
        self.change_mode()
        first, second, third = self.a_thread(), self.a_thread("And this?"), self.a_thread("And that?")

        status = self.submit(thread_id=second)

        self.assertEqual(self.states(), {first: "held", second: "waiting", third: "held"})
        self.assertEqual((status.mode, status.held, status.submitted), ("batched", (first, third), (second,)))

    def test_a_plain_submit_afterwards_sends_the_others(self):
        self.change_mode()
        first, second = self.a_thread(), self.a_thread("And this?")
        self.submit(thread_id=first)

        self.assertEqual(self.submit().submitted, (second,))
        self.assertEqual(self.states(), {first: "waiting", second: "waiting"})

    def test_a_follow_up_on_a_thread_a_run_works_on_stays_held_even_when_the_other_was_the_only_one_held(self):
        busy = self.a_thread()
        self.run_on(busy)
        self.change_mode()
        self.comment(busy)
        tid = self.a_thread("And this?")

        self.submit(thread_id=tid)
        self.assertEqual(self.states(), {busy: "working", tid: "queued"})
        self.reply(busy)
        end_run(self.store, self.notes, self.history, "done")

        self.assertEqual(self.states(), {busy: "held", tid: "waiting"})

    def test_a_new_comment_on_it_is_held_again(self):
        self.change_mode()
        tid = self.a_thread()
        self.submit(thread_id=tid)

        self.comment(tid)

        self.assertEqual((self.states(), self.held_comments(tid)), ({tid: "waiting"}, ["And the tests?"]))
        self.submit(thread_id=tid)
        self.assertEqual((self.states(), self.held_comments(tid)), ({tid: "waiting"}, []))

    def test_a_thread_that_is_not_held_is_refused_and_nothing_is_kept(self):
        working, waiting, resolved = self.a_thread(), self.a_thread("And this?"), self.a_thread("And that?")
        self.run_on(working)
        self.change_mode()
        self.submit(thread_id=waiting)
        set_status(self.store, self.notes, self.history, "reviewer", resolved, "resolved")
        held = self.a_thread("Held")
        kept, recorded = self.store.load(), list(self.history.recorded)

        for tid in (working, waiting, resolved):
            with self.subTest(state=self.states()[tid]):
                with self.assertRaisesRegex(Conflict, f"thread {tid[:8]} is not held"):
                    self.submit(thread_id=tid)
        with self.assertRaises(NotFound):
            self.submit(thread_id="no-such-thread")
        with self.assertRaises(NotAllowed):
            self.submit("agent", thread_id=held)

        self.assertEqual((self.store.load(), self.history.recorded), (kept, recorded))
        self.assertEqual(self.states()[held], "held")

    def test_a_run_may_not_reply_to_a_held_thread_and_an_agent_session_may(self):
        self.change_mode()
        tid = self.a_thread()

        with self.assertRaisesRegex(Conflict, "held"):
            add_comment(self.store, self.notes, self.history, "agent", tid, "reply", "Yes.", via="run")
        self.assertEqual(self.states(), {tid: "held"})

        add_comment(self.store, self.notes, self.history, "agent", tid, "reply", "Yes.", via="session")
        self.assertEqual(self.states(), {tid: "replied"})


class TheRules(BatchedTest):
    def test_only_a_reviewer_changes_the_mode_or_submits(self):
        self.change_mode()
        self.a_thread()

        for author in ("agent", "difftate"):
            with self.subTest(author=author):
                with self.assertRaises(NotAllowed):
                    set_mode(self.store, self.notes, self.history, author, "live")
                with self.assertRaises(NotAllowed):
                    self.submit(author)
        self.assertEqual(read_mode(self.store).mode, "batched")
        self.assertEqual(len(read_mode(self.store).held), 1)

    def test_a_mode_that_is_not_one_is_refused(self):
        with self.assertRaises(ValueError):
            self.change_mode("pending")

    def test_the_mode_already_set_keeps_nothing_more(self):
        self.change_mode()
        kept = self.store.load()

        self.change_mode()

        self.assertEqual(self.store.load(), kept)

    def test_each_change_and_submit_is_kept_and_recorded_in_the_review_history_with_the_threads_sent(self):
        self.change_mode()
        tid = self.a_thread()
        self.submit()

        kept = [e for e in self.history.recorded if isinstance(e, (ModeChanged, ReviewSubmitted))]
        self.assertEqual([type(e) for e in kept], [ModeChanged, ReviewSubmitted])
        self.assertEqual((kept[0].mode, kept[1].threads), ("batched", (tid,)))
        self.assertEqual(self.store.load()[-1], kept[1])

    def test_the_review_rebuilt_from_its_events_has_the_same_mode_and_held_threads(self):
        self.change_mode()
        first, second = self.a_thread(), self.a_thread("And this?")
        self.reply(first)

        review = Review.from_events(self.store.load())

        self.assertEqual((review.mode(), [t.id for t in review.held()]), ("batched", [second]))


class ACarriedMode(BatchedTest):
    """The mode of the review the folder showed before, taken by a review whose
    mode no reviewer chose (#394)."""

    def carry(self, mode="batched"):
        return carry_mode(self.store, self.notes, self.history, mode)

    def test_a_review_with_no_mode_chosen_takes_it_and_keeps_it(self):
        self.carry()

        self.assertEqual(read_mode(self.store).mode, "batched")
        self.assertEqual(Review.from_events(self.store.load()).mode(), "batched")
        self.assertEqual(self.history.recorded, self.store.load())

    def test_a_comment_no_run_was_sent_is_held_then(self):
        tid = self.a_thread()

        self.carry()

        self.assertEqual(self.states(), {tid: "held"})

    def test_a_review_whose_mode_was_chosen_keeps_it(self):
        self.change_mode()
        self.change_mode("live")
        kept = self.store.load()

        self.carry()

        self.assertEqual((read_mode(self.store).mode, self.store.load()), ("live", kept))

    def test_a_carried_mode_is_not_a_chosen_one(self):
        self.carry()

        self.carry("live")

        self.assertEqual(read_mode(self.store).mode, "live")
        self.carry()
        self.assertEqual(read_mode(self.store).mode, "batched")

    def test_the_mode_already_in_place_keeps_nothing(self):
        self.carry("live")

        self.assertEqual(self.store.load(), [])

    def test_a_reviewer_who_names_the_carried_mode_has_chosen_it(self):
        self.carry()

        self.change_mode()
        self.carry("live")

        self.assertEqual(read_mode(self.store).mode, "batched")

    def test_a_reviewer_who_names_live_on_a_review_never_set_has_chosen_it(self):
        self.change_mode("live")

        self.carry()

        self.assertEqual(read_mode(self.store).mode, "live")

    def test_a_carried_live_never_sends_a_held_thread(self):
        self.carry()
        held = self.a_thread()

        self.carry("live")

        self.assertEqual((read_mode(self.store).mode, self.states()[held]), ("batched", "held"))

    def test_a_carried_live_is_taken_when_only_a_closed_thread_has_a_comment_not_submitted(self):
        self.carry()
        tid = self.a_thread()
        set_status(self.store, self.notes, self.history, "reviewer", tid, "resolved")

        self.carry("live")

        self.assertEqual(read_mode(self.store).mode, "live")
        review = Review.from_events(self.store.load())
        self.assertEqual(review.hidden_from_runs(tid), frozenset(c.id for c in self.thread(tid).comments),
                         "what was not submitted is not sent as context either")

    def test_naming_live_on_a_live_review_hides_nothing_from_runs(self):
        tid = self.a_thread()
        set_status(self.store, self.notes, self.history, "reviewer", tid, "resolved")

        self.change_mode("live")

        self.assertEqual(Review.from_events(self.store.load()).hidden_from_runs(tid), frozenset())

    def test_a_carried_live_is_taken_once_every_comment_was_submitted(self):
        self.carry()
        self.a_thread()
        self.submit()

        self.carry("live")

        self.assertEqual(read_mode(self.store).mode, "live")


class AClaimThread(BatchedTest):
    def test_is_held_until_submit_and_then_waits_like_a_general_thread(self):
        self.change_mode()
        on_claim = open_thread(self.store, self.notes, self.code, self.history, "reviewer", "Why OPEN?",
                               claim_anchor=ClaimAnchor("abc1234", "Greets", "", "OPEN")).thread.id
        general = self.a_thread()

        self.assertEqual(self.states(), {on_claim: "held", general: "held"})
        self.assertEqual(self.submit().submitted, (on_claim, general))
        self.assertEqual(self.waiting(), [on_claim, general])

    def test_a_comment_written_while_a_run_has_it_is_listed_held_and_submitted_alone(self):
        self.change_mode()
        on_claim = open_thread(self.store, self.notes, self.code, self.history, "reviewer", "Why OPEN?",
                               claim_anchor=ClaimAnchor("abc1234", "Greets", "", "OPEN")).thread.id
        self.submit()
        self.run_on(on_claim)

        self.comment(on_claim, "And why?")

        self.assertEqual((self.states()[on_claim], self.held_comments(on_claim)), ("working", ["And why?"]))
        self.assertEqual(self.submit(thread_id=on_claim).submitted, (on_claim,))
        self.assertEqual(self.held_comments(on_claim), [])


if __name__ == "__main__":
    unittest.main()
