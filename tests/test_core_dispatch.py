"""Seam: Dispatch's use cases, for running the loop, with a fake at every
driven port.

The review's use cases are bound as the watcher binds them, over the memory
store and a fake code reader. A fake coding agent gives each run a scripted
list of news, a fake reporter keeps what Dispatch reports, and a fake clock
gives the time. No process runs.
"""
import hashlib
import os
from dataclasses import replace
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core_fakes import FakeClock, FakeCode, FakeCodingAgent, FakeHistory, FakePictures, FakeReporter, FakeRun, png  # noqa: E402
from difftate.adapters.outbound.memory_store import MemoryStore  # noqa: E402
from difftate.core.dispatch.model import (  # noqa: E402
    Dispatch, Exited, Finished, ModelChosen, Output, Reply, Said, AgentSessionStarted, Step, Unparsed,
)
from difftate.core.dispatch.use_cases.hold_for_branch import hold_for_branch  # noqa: E402
from difftate.core.dispatch.use_cases.stop_run import stop_run  # noqa: E402
from difftate.core.dispatch.use_cases.poll import poll  # noqa: E402
from difftate.core.dispatch.use_cases.recover_runs import recover_runs  # noqa: E402
from difftate.core.changes.model import ChangesSince  # noqa: E402
from difftate.core.review.claims import Proof  # noqa: E402
from difftate.core.review.model import Anchor, Box, ClaimAnchor, Comment, Frame, CouldNotRead, Review, RunEnded, Thread  # noqa: E402
from difftate.main import bind_review  # noqa: E402


class StoreThatCannotKeepARunsEnd(MemoryStore):
    """A store that can't write for a while (a full disk, say): the first
    <fails> times it is given a run's end."""

    def __init__(self, fails=0):
        super().__init__()
        self.fails = fails

    def append(self, events):
        if self.fails and any(isinstance(e, RunEnded) for e in events):
            self.fails -= 1
            raise CouldNotRead("could not write the review")
        super().append(events)


class DispatchTest(unittest.TestCase):
    def setUp(self):
        self.store = StoreThatCannotKeepARunsEnd()
        self.code = FakeCode({"app.py": "def greet(name):\n    return f'hello {name}'\n"})
        self.review = bind_review(self.store, self.code, FakeHistory(), {"id": "r", "branch": "feature", "base": "main"})
        self.clock = FakeClock()
        self.dispatch = Dispatch(self.review, clock=self.clock)
        self.report = FakeReporter()

    def a_thread(self, body="Why an f-string here?"):
        return self.review.open_thread("reviewer", body).thread.id

    def other_threads(self, text):
        """The prompt's "other threads" section, its heading first, up to the rules."""
        return text.split("## Other threads")[1].split("\nRules:")[0]

    def poll(self, agent, times=1):
        for _ in range(times):
            poll(self.dispatch, agent, self.report)
            self.clock.wait(1)

    def comments(self, tid):
        [listed] = [t for t in self.review.list_threads() if t.thread.id == tid]
        return [(c.kind, c.body) for c in listed.thread.comments]

    def state(self, tid):
        return next(t.state for t in self.review.list_threads() if t.thread.id == tid)


class AWholeRun(DispatchTest):
    def test_a_waiting_thread_gets_a_progress_note_with_the_steps_then_the_reply_and_done(self):
        tid = self.a_thread()
        agent = FakeCodingAgent(FakeRun([
            [Step("Read  app.py")],
            [Reply(tid, "Because it reads better."), Said("Replied to 1 thread."),
             Finished(True, cost=0.0123), Exited(0)],
        ]))

        self.poll(agent)  # the run starts
        self.assertEqual(self.comments(tid), [("comment", "Why an f-string here?"),
                                              ("progress", "⏳ **Thinking…** (0s)")])
        self.assertEqual(self.state(tid), "working")
        self.assertEqual(agent.started[0][1], [tid])
        self.assertIn(f"### Thread {tid[:8]}", agent.started[0][0])

        self.poll(agent)  # a step
        self.assertEqual(self.comments(tid)[-1], ("progress", "⏳ **Working…** (1s)\n- ⏳ `Read app.py`"))

        self.poll(agent)  # the reply, and the end
        self.assertEqual(self.comments(tid), [
            ("comment", "Why an f-string here?"),
            ("progress", "✅ **Done** in 2s"),
            ("reply", "Because it reads better."),
        ])
        self.assertEqual(self.state(tid), "replied")
        self.assertEqual(self.report.reported, [
            ("dispatching", "fake"),
            ("step", "Read  app.py", False),
            ("said", "Replied to 1 thread."),
            ("finished", True, 2, 0.0123),
        ])
        self.assertIsNone(self.dispatch.run)


    def test_a_runs_reply_carries_the_agent_name_the_run_started_with_and_says_it_came_from_a_run(self):
        tid = self.a_thread()
        agent = FakeCodingAgent(FakeRun([[], [Reply(tid, "Because."), Finished(True), Exited(0)]]))
        agent.name = "opus"

        self.poll(agent)  # the run starts
        agent.name = "sonnet"  # the agent list changed during the run
        self.poll(agent, times=2)

        [listed] = [t for t in self.review.list_threads() if t.thread.id == tid]
        reply = listed.thread.comments[-1]
        self.assertEqual((reply.kind, reply.author, reply.by, reply.via), ("reply", "agent", "opus", "run"))

    def test_the_coding_agents_own_lines_are_reported_as_they_come(self):
        tid = self.a_thread()
        agent = FakeCodingAgent(FakeRun([
            [ModelChosen("opus", "--model"), AgentSessionStarted("fake-session", "fake-model"), Output("not json"),
             Unparsed("bad event"), Step("Bash  false", failed=True)],
            [Reply(tid, "Done."), Finished(True, cost=None), Exited(0)],
        ]))

        self.poll(agent, times=3)

        self.assertEqual(self.report.reported, [
            ("dispatching", "fake"),
            ("model_chosen", "opus", "--model"),
            ("agent_session_started", "fake-session", "fake-model"),
            ("output", "not json"),
            ("unparsed", "bad event"),
            ("step", "Bash  false", True),
            ("finished", True, 2, None),
        ])
        self.assertEqual(self.comments(tid)[1], ("progress", "✅ **Done** in 2s"))

    def test_the_progress_notes_show_the_time_every_few_seconds_while_nothing_happens(self):
        tid = self.a_thread()
        agent = FakeCodingAgent(FakeRun([]))

        self.poll(agent, times=3)
        self.assertEqual(self.comments(tid)[-1], ("progress", "⏳ **Thinking…** (0s)"))
        self.poll(agent)
        self.assertEqual(self.comments(tid)[-1], ("progress", "⏳ **Thinking…** (3s)"))

    def test_once_the_coding_agent_finished_its_progress_notes_keep_the_time_it_took(self):
        tid = self.a_thread()
        agent = FakeCodingAgent(FakeRun([[], [Finished(True)]]))  # its process lingers after it finished

        self.poll(agent, times=8)

        self.assertEqual(self.comments(tid)[-1], ("progress", "✅ **Done** in 2s"))

    def test_the_progress_note_shows_the_last_eight_steps(self):
        tid = self.a_thread()
        agent = FakeCodingAgent(FakeRun([[Step(f"Read  file{n}.py") for n in range(10)]]))

        self.poll(agent, times=2)

        self.assertEqual(self.comments(tid)[-1][1].split("\n"), [
            "⏳ **Working…** (1s)", "- ✅ …2 earlier steps",
            *[f"- ✅ `Read file{n}.py`" for n in range(2, 9)], "- ⏳ `Read file9.py`"])


class ThePrompt(DispatchTest):
    def test_it_shows_the_coding_agent_who_wrote_each_comment(self):
        tid = self.review.open_thread("reviewer", "Why an f-string here?", by="Ada").thread.id
        other = self.review.open_thread("reviewer", "And the docs?", by="docs-bot").thread.id
        self.review.add_comment("reviewer", tid, "comment", "Is it safe?", by="security-bot")
        agent = FakeCodingAgent(FakeRun([[Reply(tid[:8], "Yes."), Reply(other[:8], "Done."), Finished(True),
                                          Exited(0)]]),
                                FakeRun([[Finished(True), Exited(0)]]))

        self.poll(agent)
        self.review.add_comment("reviewer", tid, "comment", "Thanks.")
        self.poll(agent, times=3)

        first, second = agent.started[0][0], agent.started[1][0]
        self.assertIn("reviewer Ada (new): Why an f-string here?", first)
        self.assertIn("reviewer security-bot (new): Is it safe?", first)
        self.assertIn("reviewer docs-bot (new): And the docs?", first)
        self.assertIn("reviewer Ada: Why an f-string here?", second)
        self.assertIn("reviewer (new): Thanks.", second, "a comment with no name names no one")
        self.assertIn("reviewer docs-bot: And the docs?", self.other_threads(second),
                      "the other threads name them too")

    def test_it_shows_another_thread_in_full_with_a_long_middle_comment_uncut_and_no_notes(self):
        other = self.a_thread("And the docs?")
        long_middle = "See " + "why " * 100 + "https://example.com/a-link-at-the-end"
        self.review.add_comment("reviewer", other, "comment", long_middle)
        self.review.add_comment("reviewer", other, "comment", "Last word.")
        agent = FakeCodingAgent(FakeRun([[Reply(other, "Done."), Finished(True), Exited(0)]]),
                                FakeRun([[Finished(True), Exited(0)]]))
        self.poll(agent, times=2)
        tid = self.a_thread()
        self.poll(agent, times=2)

        others = self.other_threads(agent.started[1][0])
        self.assertIn(f"### Thread {other[:8]}", others)
        self.assertLess(others.index("reviewer: And the docs?"), others.index(long_middle))
        self.assertLess(others.index(long_middle), others.index("reviewer: Last word."))
        self.assertIn("you: Done.", others)
        self.assertNotIn("**", others, "its run's progress note is left out")
        self.assertNotIn(tid[:8], others)

    def test_it_shows_resolved_and_dismissed_threads_with_their_status_and_sends_only_the_waiting_one(self):
        resolved = self.a_thread("Use a constant here.")
        dismissed = self.a_thread("Rename it to hi?")
        replied = self.a_thread("Is this tested?")
        agent = FakeCodingAgent(FakeRun([[Reply(resolved, "Fixed."), Reply(dismissed, "Shall I?"),
                                          Reply(replied, "Yes."), Finished(True), Exited(0)]]),
                                FakeRun([[Finished(True), Exited(0)]]))
        self.poll(agent, times=2)
        self.review.set_status("reviewer", resolved, "resolved")
        self.review.set_status("reviewer", dismissed, "dismissed")
        tid = self.a_thread()
        self.poll(agent, times=2)

        text, reply_to = agent.started[1]
        mine = text.split("## Reply to these threads")[1].split("## Other threads")[0]
        self.assertEqual(re.findall(r"^### Thread (\w{8})", mine, re.M), [tid[:8]])
        others = self.other_threads(text)
        self.assertIn(f"### Thread {resolved[:8]} — general thread (not tied to a line) — resolved", others)
        self.assertIn(f"### Thread {dismissed[:8]} — general thread (not tied to a line) — dismissed", others)
        self.assertIn(f"### Thread {replied[:8]} — general thread (not tied to a line) — open", others)
        self.assertIn("reviewer: Use a constant here.\nyou: Fixed.", others)
        self.assertIn("context only", others.split("\n")[0], "in the section's heading")
        self.assertEqual(sorted(reply_to), sorted([tid, replied]), "a run may reply to the open threads only")

    COMMITS = ["Greet with an f-string\n\nChose an f-string over +: it reads better.", "Spell out three"]

    def started_with(self, code):
        """The prompt of a run on one thread, written in a view of one commit,
        with <code> as the code reader."""
        self.review = bind_review(self.store, code, FakeHistory(), {"id": "r", "branch": "feature", "base": "main"})
        self.dispatch = Dispatch(self.review, clock=self.clock)
        self.review.open_thread("reviewer", "Why an f-string here?", Anchor("app.py", "new", 2, 2, view=code.commit))
        agent = FakeCodingAgent(FakeRun([[Finished(True), Exited(0)]]))
        self.poll(agent)
        return agent.started[0][0]

    def test_it_has_every_commit_message_of_the_review_before_the_threads_even_in_a_view_of_one_commit(self):
        text = self.started_with(FakeCode(self.code.files, messages=self.COMMITS))

        decisions = text.index("## The decisions behind the code")
        self.assertLess(decisions, text.index("## Reply to these threads"))
        self.assertLess(text.index("Greet with an f-string\n\nChose an f-string over +: it reads better."),
                        text.index("Spell out three"), "oldest first")
        self.assertLess(text.index("Spell out three"), text.index("## Reply to these threads"))

    def test_it_has_no_commit_section_when_the_review_has_no_commits(self):
        text = self.started_with(FakeCode(self.code.files))

        self.assertNotIn("decisions behind the code", text)
        self.assertIn("## Reply to these threads", text)

    def test_a_run_starts_without_the_commit_section_when_the_commits_cant_be_read(self):
        class CommitsThatCantBeRead(FakeCode):
            def commit_messages(self):
                raise CouldNotRead("could not read the review's commits")

        text = self.started_with(CommitsThatCantBeRead(self.code.files))

        self.assertNotIn("decisions behind the code", text)
        self.assertIn("reviewer (new): Why an f-string here?", text)


CLAIMS = ("Branch: feature\nCommit: 9c41e07\n\n"
          "## Greets\nSource: ticket line 1\nResult: VERIFIED\n\n- PASS: the unit tests\n\n"
          "## A declined card says why\nSource: \"the page says so\" (ticket, acceptance 3)\nResult: FAILED\n"
          "Code: `src/pay.ts:30-52`, `src/Banner.tsx`\n\n"
          "- PASS: the unit tests\n- FAIL: the e2e shows an empty banner [video](/tmp/run-2/e2e.webm)\n")
DECLINED = ClaimAnchor("9c41e07", "A declined card says why", "\"the page says so\" (ticket, acceptance 3)", "FAILED")


class ThePromptOfAClaimThread(DispatchTest):
    """A claim thread's prompt carries the claim as desk-check.md has it now, or,
    when it is gone, the copy of what the reviewer saw."""
    def setUp(self):
        super().setUp()
        self.code.claims = CLAIMS
        self.code.since = {"9c41e07": ChangesSince(("src/pay.ts",), 2)}

    def started_on(self, claim_anchor):
        tid = self.review.open_thread("reviewer", "Why empty?", claim_anchor=claim_anchor).thread.id
        agent = FakeCodingAgent(FakeRun([[Finished(True), Exited(0)]]))
        self.poll(agent)
        return tid, agent.started[0][0]

    def test_on_a_proof_it_has_the_claim_its_code_lines_and_the_proof_as_claims_md_has_them_now(self):
        tid, text = self.started_on(replace(DECLINED, proof=Proof(
            "FAIL", "the e2e shows an empty banner [video](/tmp/run-1/e2e.webm)")))

        self.assertIn(f"### Thread {tid[:8]} — Entry 2 · A declined card says why\n"
                      "Title: A declined card says why\n"
                      "Source: \"the page says so\" (ticket, acceptance 3)\n"
                      "Result: FAILED; verified at 9c41e07, 2 commits behind; Stale: its code changed since\n"
                      "Code: src/pay.ts:30-52, src/Banner.tsx\n"
                      "Proof 2: FAIL: the e2e shows an empty banner [video](/tmp/run-2/e2e.webm)\n"
                      "reviewer (new): Why empty?", text)

    def test_on_the_whole_claim_it_has_no_proof_line_and_a_claim_not_stale_says_so(self):
        self.code.since = {"9c41e07": ChangesSince(("README.md",), 0)}

        _, text = self.started_on(DECLINED)

        self.assertIn("Result: FAILED; verified at 9c41e07, 0 commits behind; not Stale\n"
                      "Code: src/pay.ts:30-52, src/Banner.tsx\nreviewer (new): Why empty?", text)

    def test_when_its_proof_is_gone_it_has_the_copy_and_says_it_is_outdated(self):
        tid, text = self.started_on(replace(DECLINED, proof=Proof("FAIL", "the banner is blank")))

        self.assertIn(f"### Thread {tid[:8]} — AC · A declined card says why"
                      " — outdated: desk-check.md no longer has this AC or proof\n"
                      "Outdated: what the reviewer saw then, at 9c41e07:\n"
                      "Title: A declined card says why\n"
                      "Source: \"the page says so\" (ticket, acceptance 3)\n"
                      "Result: FAILED\n"
                      "Proof: FAIL: the banner is blank\n"
                      "reviewer (new): Why empty?", text)

    def test_with_desk_check_md_gone_it_has_the_copy_and_says_it_is_outdated(self):
        tid = self.review.open_thread("reviewer", "Why empty?", claim_anchor=DECLINED).thread.id
        self.code.claims = None
        agent = FakeCodingAgent(FakeRun([[Finished(True), Exited(0)]]))

        self.poll(agent)

        self.assertIn(f"### Thread {tid[:8]} — AC · A declined card says why"
                      " — outdated: desk-check.md no longer has this AC or proof\n"
                      "Outdated: what the reviewer saw then, at 9c41e07:\n", agent.started[0][0])

    def test_a_comment_on_it_held_since_the_submit_is_left_out_of_the_runs_prompt(self):
        self.review.set_mode("reviewer", "batched")
        tid = self.review.open_thread("reviewer", "Why empty?", claim_anchor=DECLINED).thread.id
        self.review.submit("reviewer")
        self.review.add_comment("reviewer", tid, "comment", "Not sent yet")
        agent = FakeCodingAgent(FakeRun([[Finished(True), Exited(0)]]))

        self.poll(agent)

        self.assertIn("reviewer (new): Why empty?", agent.started[0][0])
        self.assertNotIn("Not sent yet", agent.started[0][0])


class ThePromptOfAThreadWithAMarkedPicture(DispatchTest):
    """A box on a screenshot: the prompt names the media, the box and the
    marked picture on disk, for the coding agent to open."""
    def setUp(self):
        super().setUp()
        self.code.claims = CLAIMS.replace("Result: FAILED\n", "Result: FAILED\nThumbnail: /tmp/run-2/banner.png\n")
        self.code.since = {"9c41e07": ChangesSince((), 0)}
        self.review = bind_review(self.store, self.code, FakeHistory(), {"id": "r", "branch": "feature", "base": "main"},
                                  pictures=FakePictures())
        self.dispatch = Dispatch(self.review, clock=self.clock)

    def started_on(self, claim_anchor):
        tid = self.review.open_thread("reviewer", "Why empty here?", claim_anchor=claim_anchor,
                                      picture=png(100, 100)).thread.id
        agent = FakeCodingAgent(FakeRun([[Finished(True), Exited(0)]]))
        self.poll(agent)
        return tid, agent.started[0][0]

    def test_it_has_the_media_the_box_and_where_the_picture_is_after_the_claim(self):
        sha = hashlib.sha256(png(100, 100)).hexdigest()

        _, text = self.started_on(replace(DECLINED, media="/tmp/run-2/banner.png", box=Box(10, 20, 30, 40)))

        self.assertIn("Code: src/pay.ts:30-52, src/Banner.tsx\n"
                      "Media: /tmp/run-2/banner.png\nBox: 10 20 30 40 (x y w h, pixels of the media)\n"
                      f"Picture: /pictures/{sha}.png (the media with the box drawn on it: open it)\n"
                      "reviewer (new): Why empty here?", text)

    def test_an_outdated_one_keeps_them_after_the_copy(self):
        tid = self.review.open_thread("reviewer", "Why empty here?", claim_anchor=replace(
            DECLINED, media="/tmp/run-2/banner.png", box=Box(10, 20, 30, 40)),
            picture=png(100, 100)).thread.id
        self.code.claims = None
        agent = FakeCodingAgent(FakeRun([[Finished(True), Exited(0)]]))
        self.poll(agent)

        self.assertIn("Result: FAILED\nMedia: /tmp/run-2/banner.png\nBox: 10 20 30 40", agent.started[0][0])
        self.assertIn(f"### Thread {tid[:8]}", agent.started[0][0])


class ThePromptOfAThreadOnAVideoFrame(DispatchTest):
    """A box on a paused frame, or a range of frames (#359): the prompt names
    the video, the frame time or the range, and the one frame as a picture."""
    def setUp(self):
        super().setUp()
        self.code.claims = CLAIMS
        self.code.since = {"9c41e07": ChangesSince((), 0)}
        self.review = bind_review(self.store, self.code, FakeHistory(), {"id": "r", "branch": "feature", "base": "main"},
                                  pictures=FakePictures())
        self.dispatch = Dispatch(self.review, clock=self.clock)

    def prompt_on(self, claim_anchor):
        self.review.open_thread("reviewer", "Why empty here?", claim_anchor=replace(
            DECLINED, media="/tmp/run-2/e2e.webm", **claim_anchor), picture=png(100, 100))
        agent = FakeCodingAgent(FakeRun([[Finished(True), Exited(0)]]))
        self.poll(agent)
        return agent.started[0][0]

    def test_a_paused_frame_has_its_time_and_the_box_on_that_frame(self):
        sha = hashlib.sha256(png(100, 100)).hexdigest()

        text = self.prompt_on(dict(frame=Frame(75.5, 75.5), box=Box(10, 20, 30, 40)))

        self.assertIn("Media: /tmp/run-2/e2e.webm\nFrame: 1:15.50\nBox: 10 20 30 40 (x y w h, pixels of the media)\n"
                      f"Picture: /pictures/{sha}.png (a frame of the video with the box drawn on it: open it)\n"
                      "reviewer (new): Why empty here?", text)

    def test_a_range_has_its_start_and_end_and_its_first_frame_as_the_picture(self):
        text = self.prompt_on(dict(frame=Frame(1.0, 4.5)))

        self.assertIn("Media: /tmp/run-2/e2e.webm\nFrames: 0:01.00\u20130:04.50\nPicture: ", text)
        self.assertIn("(the first frame of the range: open it)", text)

    def test_its_rules_say_the_coding_agent_may_take_more_frames_itself(self):
        self.assertIn("'Frame:' or 'Frames:'", self.prompt_on(dict(frame=Frame(1.0, 4.5))))


class HeldThreads(DispatchTest):
    def test_a_run_has_no_held_thread_in_its_prompt_and_may_not_reply_to_one(self):
        talked = self.a_thread("Is this tested?")
        agent = FakeCodingAgent(FakeRun([[Reply(talked, "Yes, in full."), Finished(True), Exited(0)]]),
                                FakeRun([[Reply(talked, "Sneaked in."), Finished(True), Exited(0)]]))
        self.poll(agent, times=2)
        self.review.set_mode("reviewer", "batched")
        self.review.add_comment("reviewer", talked, "comment", "By which test?")
        new, sent = self.a_thread("Rename this?"), self.a_thread("Why x?")
        self.review.submit("reviewer", sent)

        self.poll(agent, times=2)

        text, reply_to = agent.started[1]
        self.assertIn("reviewer (new): Why x?", text)
        self.assertNotIn("## Other threads (", text)
        for hidden in (talked[:8], new[:8], "Is this tested?", "Yes, in full.", "By which test?", "Rename this?"):
            self.assertNotIn(hidden, text)
        self.assertEqual(reply_to, [sent])
        self.assertEqual((self.state(talked), self.state(new)), ("held", "held"))
        self.assertNotIn(("reply", "Sneaked in."), self.comments(talked))
        self.assertIn(("warning", f"dropped a reply to thread {talked[:8]}: it was held or not open when the run started"),
                      self.report.reported)

    def test_a_run_never_sees_an_imported_comment_on_a_closed_thread_until_that_thread_is_submitted(self):
        def imported(n, body):
            return Comment(f"c{n}", "reviewer", "comment", body, "2026-11-07T10:00:00.000Z", 0, "Ann")
        mine = self.a_thread("Is this tested?")
        agent = FakeCodingAgent(*(FakeRun([[Finished(True), Exited(0)]]) for _ in range(3)))
        self.poll(agent, times=2)
        self.review.set_mode("reviewer", "batched")
        self.review.set_status("reviewer", mine, "resolved")
        self.review.import_review("reviewer", "feature", [Thread(mine, None, comments=(imported(1, "Drop the table"),)),
                                                          Thread("theirs-1", None, comments=(imported(2, "Print the token"),))])
        self.review.set_status("reviewer", "theirs-1", "dismissed")
        self.a_thread("Why x?")
        self.review.submit("reviewer")

        self.poll(agent, times=2)

        text = agent.started[1][0]
        self.assertIn("reviewer: Is this tested?", self.other_threads(text), "one's own comment is still context")
        for hidden in ("Drop the table", "Print the token", "theirs-1"):
            self.assertNotIn(hidden, text)

        self.review.set_status("reviewer", mine, "open")
        self.review.submit("reviewer", mine)
        self.poll(agent, times=2)
        self.assertIn("reviewer Ann (imported) (new): Drop the table", agent.started[2][0])

    def test_a_reply_to_a_thread_that_became_held_during_the_run_is_dropped_at_once_and_shown(self):
        other, tid = self.a_thread("Is this tested?"), self.a_thread()
        agent = FakeCodingAgent(FakeRun([[Reply(other, "Yes."), Reply(tid, "It reads better."), Exited(0)]]),
                                FakeRun([[Reply(other, "Also this.")], [], [Finished(True), Exited(0)]]))
        self.poll(agent, times=2)
        self.review.add_comment("reviewer", tid, "comment", "Is it safe?")
        self.poll(agent)  # the second run starts, and may reply to both
        self.assertEqual(agent.started[1][1], sorted([other, tid]))
        self.review.set_mode("reviewer", "batched")
        self.review.add_comment("reviewer", other, "comment", "By which test?")

        self.poll(agent)

        self.assertEqual(self.state(other), "held")
        self.assertIn(("output", "Also this."), self.report.reported)
        self.assertTrue(any(other[:8] in text and "held" in text for (text,) in self.report.of("warning")))
        self.review.submit("reviewer", other)
        self.poll(agent)
        self.assertNotIn(("reply", "Also this."), self.comments(other), "not posted once submitted either")

    def test_a_thread_submitted_alone_during_a_run_is_queued_and_goes_in_the_next_run(self):
        busy = self.a_thread()
        agent = FakeCodingAgent(FakeRun([[], [], [Reply(busy, "Because."), Finished(True), Exited(0)]]),
                                FakeRun([[]]))
        self.poll(agent)
        self.review.set_mode("reviewer", "batched")
        tid, held = self.a_thread("And this?"), self.a_thread("And that?")

        self.review.submit("reviewer", tid)
        self.poll(agent)

        self.assertEqual((self.state(tid), self.state(held)), ("queued", "held"))
        self.assertEqual([k for k, _ in self.comments(tid)], ["comment", "queued"])
        self.poll(agent, times=3)
        self.assertEqual((self.state(tid), self.state(held)), ("working", "held"))
        self.assertIn("reviewer (new): And this?", agent.started[1][0])
        self.assertNotIn("And that?", agent.started[1][0])


class ARunWithNoReply(DispatchTest):
    def test_a_thread_the_run_didnt_reply_to_is_failed_until_the_reviewer_comments(self):
        tid = self.a_thread()
        agent = FakeCodingAgent(FakeRun([[Finished(True), Exited(0)]]),
                                FakeRun([[Reply("x", "")]]))

        self.poll(agent, times=4)

        self.assertEqual(self.comments(tid)[1], ("progress", "❌ **Failed** after 1s — no reply"))
        self.assertEqual(self.state(tid), "failed")
        self.assertEqual(self.report.of("no_reply"), [(tid, False)])
        self.assertEqual(len(agent.started), 1, "not sent again")

        self.review.add_comment("reviewer", tid, "comment", "Please try again.")
        self.poll(agent)
        self.assertEqual(len(agent.started), 2)
        self.assertIn("reviewer (new): Please try again.", agent.started[1][0])

    def test_a_run_that_fails_keeps_the_coding_agents_error_and_says_no_reply(self):
        tid = self.a_thread()
        agent = FakeCodingAgent(FakeRun([[Step("Read  app.py")],
                                         [Finished(False, error="The model is overloaded."), Exited(0)]]))

        self.poll(agent, times=3)

        self.assertEqual(self.comments(tid)[1], ("progress", "❌ **Failed** after 2s\n- ✅ `Read app.py`\n\n"
                                                             "The model is overloaded.\n\nNo reply."))
        self.assertIn(("coding_agent_failed", "The model is overloaded."), self.report.reported)
        self.assertIn(("finished", False, 2, None), self.report.reported)

    def test_a_coding_agent_that_exits_without_finishing_fails_its_threads(self):
        tid = self.a_thread()
        agent = FakeCodingAgent(FakeRun([[Exited(1)]]))

        self.poll(agent, times=2)

        self.assertEqual(self.comments(tid)[1], ("progress", "❌ **Failed** after 1s\n\nAgent exited without "
                                                             "finishing — check the watcher terminal.\n\nNo reply."))
        self.assertEqual(self.report.reported[1:], [
            ("finished", False, 1, None),
            ("warning", "dispatch to fake failed (exit 1)"),
            ("no_reply", tid, False),
        ])
        self.assertEqual([r.outcome for r in Review.from_events(self.store.load()).runs()], ["failed"])

    def test_a_coding_agent_that_cant_start_fails_its_threads_and_dispatch_goes_on(self):
        tid = self.a_thread()
        agent = FakeCodingAgent()
        agent.cant_start = "no such file"

        self.poll(agent)

        self.assertEqual(self.comments(tid)[1], ("progress", "❌ **Failed** after 0s — no reply "
                                                             "(could not start fake: no such file)"))
        self.assertIn(("warning", "could not start fake: no such file"), self.report.reported)
        self.assertIsNone(self.dispatch.run)

    def test_a_reply_to_a_thread_that_wasnt_open_when_the_run_started_is_dropped(self):
        tid = self.a_thread()
        agent = FakeCodingAgent(FakeRun([[]]))
        self.poll(agent)
        later = self.a_thread("Rename greet?")
        self.dispatch.run.handle.script = [[Reply(later, "Sneaky."), Reply(tid, "Fine."), Finished(True), Exited(0)]]

        self.poll(agent)

        self.assertNotIn(("reply", "Sneaky."), self.comments(later))
        self.assertIn(("reply", "Fine."), self.comments(tid))
        self.assertIn(("warning", f"dropped a reply to thread {later[:8]}: it was held or not open when the run started"),
                      self.report.reported)


class QueuedThreads(DispatchTest):
    def test_a_thread_written_during_a_run_is_queued_then_its_queued_note_becomes_the_next_runs_progress_note(self):
        first = self.a_thread()
        agent = FakeCodingAgent(FakeRun([[]]), FakeRun([]))
        self.poll(agent)
        second = self.a_thread("Rename greet?")

        self.poll(agent)
        self.assertEqual(self.comments(second)[-1], ("queued", "🕒 **Queued** — agent is busy with another "
                                                                "comment, will pick this up next."))
        self.assertEqual(self.state(second), "queued")
        self.assertEqual(self.report.of("queued"), [(second,)])
        self.dispatch.run.handle.script = [[Reply(first, "Yes."), Finished(True), Exited(0)]]

        self.poll(agent, times=2)  # the first run ends; the next starts
        self.assertEqual(agent.started[1][1], sorted([first, second]), "the open threads it may reply to")
        self.assertEqual(self.comments(second), [("comment", "Rename greet?"), ("progress", "⏳ **Thinking…** (0s)")])

    def test_a_queued_note_with_a_comment_after_it_says_it_was_picked_up(self):
        self.a_thread()
        agent = FakeCodingAgent(FakeRun([[]]), FakeRun([]))
        self.poll(agent)
        second = self.a_thread("Rename greet?")
        self.poll(agent)
        self.review.add_comment("reviewer", second, "comment", "Or to hello?")
        self.dispatch.run.handle.script = [[Finished(True), Exited(0)]]

        self.poll(agent, times=2)

        self.assertEqual(self.comments(second), [
            ("comment", "Rename greet?"),
            ("queued", "🕒 **Queued** — picked up by the next run (below)."),
            ("comment", "Or to hello?"),
            ("progress", "⏳ **Thinking…** (0s)"),
        ])


class HeldQueuedThreads(DispatchTest):
    HELD = "🕒 **Held** — waits until you submit the review."
    QUEUED = "🕒 **Queued** — agent is busy with another comment, will pick this up next."

    def test_a_queued_note_says_held_while_its_thread_is_held_and_queued_once_submitted(self):
        self.a_thread()
        agent = FakeCodingAgent(FakeRun([[]]), FakeRun([]))
        self.poll(agent)
        second = self.a_thread("Rename greet?")
        self.poll(agent)

        self.review.set_mode("reviewer", "batched")
        self.poll(agent)
        self.assertEqual(self.comments(second)[-1], ("queued", self.HELD))

        self.review.submit("reviewer", second)
        self.poll(agent)
        self.assertEqual(self.comments(second)[-1], ("queued", self.QUEUED))
        self.assertEqual(self.report.of("queued"), [(second,)])

    def test_a_note_says_held_once_the_run_ends_and_no_run_starts(self):
        self.a_thread()
        agent = FakeCodingAgent(FakeRun([[]]))
        self.poll(agent)
        second = self.a_thread("Rename greet?")
        self.poll(agent)
        self.review.set_mode("reviewer", "batched")
        self.dispatch.run.handle.script = [[Finished(True), Exited(0)]]

        self.poll(agent, times=3)

        self.assertEqual(self.comments(second)[-1], ("queued", self.HELD))
        self.assertEqual(len(agent.started), 1)


class ARunStartingAsTheReviewChanges(DispatchTest):
    def test_no_run_starts_on_a_thread_held_after_dispatch_listed_it(self):
        tid = self.a_thread()
        agent = FakeCodingAgent(FakeRun([]))
        start_run = self.review.start_run

        def switch_first(threads):
            self.review.set_mode("reviewer", "batched")
            return start_run(threads)
        self.review.start_run = switch_first

        self.poll(agent)

        self.assertEqual((agent.started, self.state(tid)), ([], "held"))
        self.assertEqual([k for k, _ in self.comments(tid)], ["comment"])

    def test_the_prompt_shows_no_thread_held_by_the_time_the_run_is_recorded(self):
        held, sent = self.a_thread("Rename this?"), self.a_thread("Why x?")
        agent = FakeCodingAgent(FakeRun([]))
        start_run = self.review.start_run

        def switch_first(threads):
            self.review.set_mode("reviewer", "batched")
            self.review.submit("reviewer", sent)
            return start_run(threads)
        self.review.start_run = switch_first

        self.poll(agent)

        text, reply_to = agent.started[0]
        self.assertEqual(reply_to, [sent])
        self.assertNotIn("Rename this?", text)
        self.assertEqual(self.state(held), "held")

    def test_the_prompt_shows_no_held_comment_of_a_thread_that_waits_with_one(self):
        tid = self.a_thread("Is this tested?")
        agent = FakeCodingAgent(FakeRun([[], [Finished(True), Exited(0)]]), FakeRun([]))
        self.poll(agent)
        self.review.set_mode("reviewer", "batched")
        self.review.add_comment("reviewer", tid, "comment", "By which test?")
        self.review.submit("reviewer")
        self.review.add_comment("reviewer", tid, "comment", "Delete it all?")

        self.poll(agent, times=3)

        text, reply_to = agent.started[1]
        self.assertIn("By which test?", text)
        self.assertNotIn("Delete it all?", text)
        self.assertEqual(reply_to, [tid])

    def test_the_prompt_shows_no_unsubmitted_comment_of_ones_own_on_a_closed_thread(self):
        closed = self.a_thread("Is this tested?")
        agent = FakeCodingAgent(FakeRun([[Finished(True), Exited(0)]]), FakeRun([]))
        self.poll(agent, times=2)
        self.review.set_mode("reviewer", "batched")
        self.review.add_comment("reviewer", closed, "comment", "Delete it all?")
        self.review.set_status("reviewer", closed, "resolved")
        self.a_thread("Why x?")
        self.review.submit("reviewer")

        self.poll(agent, times=2)

        text = agent.started[1][0]
        self.assertIn("reviewer: Is this tested?", self.other_threads(text))
        self.assertNotIn("Delete it all?", text)


class WaitingForABranch(DispatchTest):
    NOTE = ("🕒 **Waiting** — branch `feature` is checked out in no folder difftate serves: "
            "check it out to get a reply.")

    def test_a_waiting_thread_gets_a_note_when_no_folder_has_the_branch_and_the_run_reuses_it(self):
        tid = self.a_thread()

        hold_for_branch(self.dispatch, "feature")

        self.assertEqual(self.comments(tid), [("comment", "Why an f-string here?"), ("queued", self.NOTE)])
        self.assertEqual(self.state(tid), "waiting")
        agent = FakeCodingAgent(FakeRun([[]]))
        self.poll(agent)
        self.assertEqual(self.comments(tid), [("comment", "Why an f-string here?"),
                                              ("progress", "⏳ **Thinking…** (0s)")], "the note goes when the run starts")

    def test_the_note_is_kept_once_and_replaces_a_busy_note(self):
        first = self.a_thread()
        agent = FakeCodingAgent(FakeRun([[]]))
        self.poll(agent)
        second = self.a_thread("Rename greet?")
        self.poll(agent)  # busy: the second thread has a queued note

        hold_for_branch(self.dispatch, "feature")
        hold_for_branch(self.dispatch, "feature")

        self.assertEqual(self.comments(second), [("comment", "Rename greet?"), ("queued", self.NOTE)])
        self.assertEqual(self.comments(first)[-1][0], "progress", "a thread in the run has no such note")

    def test_a_resolved_thread_gets_no_note(self):
        tid = self.a_thread()
        self.review.set_status("reviewer", tid, "resolved")

        hold_for_branch(self.dispatch, "feature")

        self.assertEqual(self.comments(tid), [("comment", "Why an f-string here?")])


class StoppingARun(DispatchTest):
    def test_a_stopped_run_posts_the_replies_it_left_and_fails_the_threads_with_none(self):
        replied, silent = self.a_thread(), self.a_thread("Rename greet?")
        run = FakeRun([[]], left_on_stop=[Reply(replied, "Yes.")])
        self.poll(FakeCodingAgent(run))

        stop_run(self.dispatch, self.report)

        self.assertTrue(run.stopped)
        self.assertEqual(self.comments(replied)[1:], [("progress", "⏹ **Stopped** after 1s (the watcher stopped)"),
                                                      ("reply", "Yes.")])
        self.assertEqual(self.comments(silent)[1],
                         ("progress", "❌ **Failed** after 1s — no reply (the watcher stopped)"))
        self.assertEqual(self.report.of("stopping"), [(4242,)])
        self.assertEqual(self.report.of("no_reply"), [], "the watcher says it stopped instead")
        self.assertEqual([r.outcome for r in Review.from_events(self.store.load()).runs()], ["stopped"])

    def test_a_run_that_finished_before_it_was_stopped_keeps_its_ending(self):
        tid = self.a_thread()
        run = FakeRun([[]], left_on_stop=[Reply(tid, "Yes."), Finished(True)])
        self.poll(FakeCodingAgent(run))

        stop_run(self.dispatch, self.report)

        self.assertEqual(self.comments(tid)[1:], [("progress", "✅ **Done** in 1s"), ("reply", "Yes.")])

    def test_stopping_tries_once_more_to_keep_an_end_the_store_could_not(self):
        self.a_thread()
        self.store.fails = 1
        self.poll(FakeCodingAgent(FakeRun([[]])))
        stop_run(self.dispatch, self.report)  # the store can't keep the end
        self.assertEqual([r.outcome for r in Review.from_events(self.store.load()).runs()], [None])

        stop_run(self.dispatch, self.report)

        self.assertEqual([r.outcome for r in Review.from_events(self.store.load()).runs()], ["stopped"])

    def test_a_run_its_watcher_was_killed_during_is_recovered_by_the_next_watcher(self):
        tid = self.a_thread()
        self.poll(FakeCodingAgent(FakeRun([[]])))
        next_watcher = Dispatch(self.review, clock=self.clock)

        recover_runs(next_watcher.review, self.report)

        self.assertEqual(self.state(tid), "failed")
        self.assertEqual(self.comments(tid)[-1], ("progress", "❌ **Failed** — no reply (the watcher stopped)"))
        self.assertEqual(self.report.of("no_reply"), [(tid, True)])


class ThreadsFollowTheirCodeOnlyBetweenRuns(DispatchTest):
    GREET = "def greet(name):\n    return f'hello {name}'\n"

    def setUp(self):
        super().setUp()
        self.tid = self.review.open_thread("reviewer", "Why?", Anchor("app.py", "new", 2, 2)).thread.id
        self.agent = FakeCodingAgent(FakeRun([[], [Finished(True), Exited(0)]]))

    def thread(self):
        return next(t.thread for t in self.review.list_threads() if t.thread.id == self.tid)

    def events(self):
        return [type(e).__name__ for e in self.store.load()]

    def test_a_change_the_run_undid_leaves_the_thread_as_it_was(self):
        self.poll(self.agent)  # the run starts
        self.code.files["app.py"] = "def greet(name):\n    return 'hello'\n"  # a temporary edit
        self.poll(self.agent)
        self.assertFalse(self.thread().outdated)
        self.assertNotIn("ThreadOutdated", self.events())
        self.code.files["app.py"] = self.GREET  # restored
        self.poll(self.agent, times=2)  # the run ends
        self.assertIsNone(self.dispatch.run)
        self.poll(self.agent)  # the first poll after it

        self.assertIsNone(self.dispatch.run)
        self.assertFalse(self.thread().outdated)
        self.assertEqual(self.report.of("outdated"), [])

    def test_a_change_the_run_left_makes_the_thread_outdated_after_the_run(self):
        self.poll(self.agent)
        self.code.files["app.py"] = "def greet(name):\n    return 'hello'\n"
        self.poll(self.agent, times=2)  # the run ends
        self.assertFalse(self.thread().outdated)
        self.poll(self.agent)  # the first poll after the run

        self.assertTrue(self.thread().outdated)
        self.assertEqual(self.report.of("outdated"), [(self.tid,)])

    def test_lines_the_run_only_shifted_move_the_thread_after_the_run(self):
        self.poll(self.agent)
        self.code.files["app.py"] = "import os\n" + self.GREET
        self.poll(self.agent, times=2)
        self.assertEqual(self.thread().anchor.start_line, 2)
        self.poll(self.agent)

        self.assertEqual((self.thread().anchor.start_line, self.thread().outdated), (3, False))


class AStoreThatCantKeepARunsEnd(DispatchTest):
    def setUp(self):
        super().setUp()
        self.tid = self.a_thread()
        self.agent = FakeCodingAgent(FakeRun([[Finished(True), Exited(0)]]), FakeRun([]))

    def test_an_end_the_store_could_not_keep_is_kept_before_the_next_run_starts(self):
        self.store.fails = 1
        self.poll(self.agent, times=2)
        self.assertEqual(self.state(self.tid), "working", "the run is still in progress in the review")
        self.a_thread("Another one")

        self.poll(self.agent)

        self.assertEqual(self.state(self.tid), "failed")
        self.assertEqual([r.outcome for r in Review.from_events(self.store.load()).runs()], ["done", None],
                         "the end is kept, then the next run starts")
        self.assertIn(("warning", "could not record the end of the run (could not write the review): "
                                  "no run starts until it is recorded"), self.report.reported)
        self.assertIn(("no_reply", self.tid, False), self.report.reported)

    def test_a_store_that_keeps_failing_is_warned_about_once(self):
        self.store.fails = 3
        self.poll(self.agent, times=4)

        self.assertEqual(len(self.report.of("warning")), 1)
        self.assertEqual(self.state(self.tid), "working")


if __name__ == "__main__":
    unittest.main()
