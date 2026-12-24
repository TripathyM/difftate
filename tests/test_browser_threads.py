"""What the browser view shows of a thread (#259): its state as a label, who wrote what, progress notes as
one-line events, resolved threads folded, and an outdated thread's own code (web/threads.js).
Node runs it, with threads shaped like the released transcript's."""
import json
import os
import shutil
import sys
import unittest

from browser import ROOT, answers, released, run_js

sys.path.insert(0, os.path.join(ROOT, "lib"))

from difftate.core.dispatch.model import NOT_FINISHED, WATCHER_STOPPED, ProgressNote, no_reply  # noqa: E402


def threads():
    """The released transcript's threads once one has two comments, a progress note, a reply and
    a comment after it (the first), and others are outdated."""
    return released("GET", "/api/threads?status=open", lambda a: a and len(a[0]["comments"]) == 5 and a[0]["state"] == "waiting")


def a_thread(**changes):
    """The released transcript's first thread (two comments, a progress note, a reply, a comment)."""
    return dict(threads()[0], **changes)


def notes_saying(*bodies):
    """Progress notes with <bodies>, as the API gives them."""
    return [{"id": f"n{i}", "author": "difftate", "by": None, "kind": "progress", "body": body, "time": "<time>"}
            for i, body in enumerate(bodies)]


@unittest.skipUnless(shutil.which("node"), "needs node")
class AThread(unittest.TestCase):
    def card(self, thread, placed=True, steps="", show="m.threadCard(thread, s, { placed })"):
        return run_js("threads", f"""
import * as st from "{{STATE}}";
import * as drafts from "{{DRAFTS}}";
const thread = {json.dumps(thread)}, placed = {json.dumps(placed)};
let s = st.polled(st.initialState(), {json.dumps(answers())});
{steps}
console.log(JSON.stringify({show}));""")

    def labels(self, **changes):
        return [label["text"] for label in self.card(a_thread(**changes))["labels"]]

    def test_an_open_threads_state_is_its_label_and_held_reads_pending(self):
        self.assertEqual([self.labels(state=state) for state in
                          ("held", "waiting", "queued", "working", "replied", "failed", "paused")],
                         [["Pending"], ["Waiting"], ["Queued"], ["Working"], ["Replied"], ["Failed"], ["paused"]])

    def test_a_reply_by_an_agent_session_says_where_it_is_from_in_a_live_and_a_batched_review(self):
        reply = {"id": "r", "author": "agent", "by": None, "kind": "reply", "body": "Done.", "time": "<time>"}
        replies = [dict(reply, via="session"), dict(reply, id="s", by="opus", via="session"),
                   dict(reply, id="t", via="run"), dict(reply, id="u", via=None)]
        for mode in ("live", "batched"):
            shown = [self.card(a_thread(comments=[r]), steps=f's.server.mode.mode = "{mode}";')["comments"][0]
                     for r in replies]

            self.assertEqual([(c["who"], c.get("from")) for c in shown], [
                ("Coding agent", "from your agent session"), ("agent opus", "from your agent session"),
                ("Coding agent", None), ("Coding agent", None)], mode)

    def test_a_failed_thread_says_a_comment_sends_it_again_and_where_the_log_is(self):
        self.assertEqual(self.card(a_thread(state="failed"))["nextStep"], (
            "No reply came. To try again, write a comment below and press Comment: it goes to the coding agent "
            "in a new run. What happened is in the watcher’s log: the file “log” in the difftate folder "
            "(usually ~/.difftate/log)."))
        self.assertEqual([self.card(a_thread(state="replied"))["nextStep"],
                          self.card(a_thread(status="resolved", state=None))["nextStep"]], ["", ""])

    def test_in_a_batched_review_a_failed_threads_next_step_ends_with_submitting(self):
        batched = answers()["mode"] | {"mode": "batched"}

        step = self.card(a_thread(state="failed"), steps=f"s = st.polled(s, {{ ...s.server, mode: {json.dumps(batched)} }});")["nextStep"]

        self.assertEqual(step, (
            "No reply came. To try again, write a comment below and press Add review comment, then Submit review: "
            "that sends it to the coding agent in a new run. What happened is in the watcher’s log: the file “log” "
            "in the difftate folder (usually ~/.difftate/log)."))

    def test_a_closed_threads_label_is_its_status_with_who_closed_it(self):
        self.assertEqual(self.labels(status="resolved", state=None, statusBy="security-bot"), ["Resolved by security-bot"])
        self.assertEqual(self.labels(status="dismissed", state=None, statusBy=None), ["Dismissed"])

    def test_the_coding_agents_comments_are_marked_and_a_progress_note_is_a_one_line_event(self):
        card = self.card(a_thread())

        self.assertEqual([(c["kind"], c.get("who"), c.get("agent")) for c in card["comments"]], [
            ("comment", "reviewer Test", False), ("comment", "reviewer Test", False), ("note", None, None),
            ("comment", "Coding agent", True), ("comment", "reviewer Test", False)])
        self.assertEqual(card["comments"][2]["line"], [{"text": "⏳ Read app.py"}])
        self.assertEqual(card["comments"][2]["more"], [])
        self.assertEqual(card["comments"][3]["body"], [{"kind": "paragraph", "spans": [{"text": "It reads better."}]}])

    def test_under_a_failed_label_the_progress_note_doesnt_say_failed_again(self):
        # The final lines as core writes them, so a change of its wording shows here
        notes = notes_saying(no_reply(1, WATCHER_STOPPED), no_reply(None),
                             ProgressNote("failed", ["Read app.py"], "The agent stopped.").render(3) + "\n\nNo reply.")

        card = self.card(a_thread(state="failed", comments=notes))

        self.assertEqual([c["line"] for c in card["comments"]], [
            [{"text": "Run ended after 1s — no reply (the watcher stopped)"}], [{"text": "Run ended — no reply"}],
            [{"text": "Run ended after 3s"}]])
        self.assertEqual([b["kind"] for b in card["comments"][2]["more"]], ["list", "paragraph", "paragraph"])

    def test_a_failed_threads_details_dont_send_the_reviewer_to_a_terminal(self):
        notes = notes_saying(ProgressNote("failed", error=NOT_FINISHED).render(1) + "\n\nNo reply.")

        card = self.card(a_thread(state="failed", comments=notes))

        self.assertEqual(card["comments"][0]["more"][0]["spans"], [{"text": "Agent exited without finishing."}])

    def test_without_a_failed_label_an_earlier_runs_note_still_says_it_failed(self):
        note = {"id": "n1", "author": "difftate", "by": None, "kind": "progress",
                "body": "❌ **Failed** after 3s — no reply", "time": "<time>"}

        lines = [self.card(a_thread(comments=[note], **changes))["comments"][0]["line"][1]
                 for changes in ({"state": "replied"}, {"status": "resolved", "state": None})]

        self.assertEqual(lines, [{"strong": "Failed"}, {"strong": "Failed"}])

    def test_a_name_always_comes_after_its_role_and_no_name_shows_the_role_as_before(self):
        # A name alone could pose as the other role (#326)
        first = a_thread()["comments"][0]
        reply = dict(first, author="agent", kind="reply")
        named = [first, dict(reply, id="c2", by="security-pass", via="session"),
                 dict(first, id="c3", by="Ann (imported)")]
        unnamed = [dict(first, by=None), dict(reply, id="c2", by=None)]

        shown = [[(c["who"], c["agent"]) for c in self.card(a_thread(comments=comments))["comments"]]
                 for comments in (named, unnamed)]

        self.assertEqual(shown, [[("reviewer Test", False), ("agent security-pass", True),
                                  ("reviewer Ann (imported)", False)],
                                 [("Reviewer", False), ("Coding agent", True)]])

    def test_a_note_of_many_lines_shows_its_first_and_unfolds_the_rest(self):
        note = {"id": "n1", "author": "difftate", "by": None, "kind": "progress",
                "body": "❌ **Failed** after 3s\n- ✅ `Read app.py`\n\nThe agent stopped.", "time": "<time>"}

        folded, unfolded = self.card(a_thread(comments=[note]), show="""[m.threadCard(thread, s, { placed }).comments[0],
  m.threadCard(thread, st.setOpen(s, "n1", true), { placed }).comments[0]]""")

        self.assertEqual(folded["line"], [{"text": "❌ "}, {"strong": "Failed"}, {"text": " after 3s"}])
        self.assertEqual([b["kind"] for b in folded["more"]], ["list", "paragraph"])
        self.assertEqual((folded["open"], unfolded["open"]), (False, True))

    def test_an_open_thread_takes_a_reply_and_can_be_resolved_or_dismissed(self):
        card = self.card(a_thread(), steps="""s = drafts.typeIn(s, drafts.replyKey(thread.id), "And **why**?");
s = drafts.showBoxTab(s, drafts.replyKey(thread.id), "preview");""")

        self.assertEqual((card["folds"], card["folded"]), (False, False))
        self.assertEqual([(a["text"], a["status"]) for a in card["actions"]], [("Resolve", "resolved"), ("Dismiss", "dismissed")])
        self.assertEqual(card["copy"], "Copy for agent", "every thread can be copied for an agent session, whatever its status")
        reply = card["reply"]
        self.assertEqual((reply["text"], reply["tab"], reply["send"]), ("And **why**?", "preview", "Comment"))
        self.assertEqual(reply["preview"][0]["spans"][1], {"strong": "why"})

    def test_only_a_thread_with_a_held_comment_offers_to_be_submitted_alone(self):
        held = {state: self.card(a_thread(state=state, held=True))["submit"] for state in ("held", "working")}
        others = {state: self.card(a_thread(state=state))["submit"]
                  for state in ("waiting", "queued", "working", "replied", "failed")}
        resolved = self.card(a_thread(status="resolved", state=None))["submit"]

        self.assertEqual(held, dict.fromkeys(("held", "working"), {"text": "Submit this thread", "off": False}))
        self.assertEqual((set(others.values()), resolved), ({None}, None))

    def test_a_resolved_thread_is_folded_to_its_first_words_until_it_is_unfolded_and_can_be_reopened(self):
        thread = a_thread(status="resolved", state=None)

        folded, unfolded = self.card(thread, show="""[m.threadCard(thread, s, { placed }),
  m.threadCard(thread, st.setOpen(s, thread.id, true), { placed })]""")

        self.assertEqual((folded["folds"], folded["folded"], folded["gist"], unfolded["folded"]),
                         (True, True, "Why an f-string?", False))
        self.assertEqual((unfolded["reply"], [a["text"] for a in unfolded["actions"]]), (None, ["Reopen"]))
        self.assertEqual(unfolded["copy"], "Copy for agent")

    def test_a_thread_resolved_through_the_page_folds_even_one_that_was_unfolded_before(self):
        folded = self.card(a_thread(status="resolved", state=None), steps="""s = st.setOpen(s, thread.id, true);
s = st.threadTaken(s, thread.id);""", show="m.threadCard(thread, s, { placed }).folded")

        self.assertTrue(folded)

    def test_an_outdated_thread_is_labelled_so_and_shows_the_code_it_was_written_on(self):
        outdated = next(t for t in threads() if t["outdated"])

        card = self.card(outdated, placed=False)

        self.assertEqual([label["text"] for label in card["labels"]], ["Waiting", "Outdated"])
        self.assertEqual(card["written"], {"text": "Written on line 1:", "code": "def greet(nam):"})

    def test_a_thread_away_from_its_line_says_why_and_shows_its_code_and_one_under_it_shows_neither(self):
        anchor = dict(a_thread()["anchor"], side="old", startLine=2, endLine=3, code="a\nb")

        away = self.card(a_thread(anchor=anchor, inView=False), placed=False)

        self.assertEqual([label["text"] for label in away["labels"]], ["Waiting", "Not in this view"])
        self.assertEqual(away["written"], {"text": "Its code isn't in this view. Written on lines 2–3 (old side):",
                                           "code": "a\nb"})
        self.assertEqual(self.card(a_thread(anchor=anchor), placed=False)["written"]["text"],
                         "Not among the lines shown. Written on lines 2–3 (old side):")
        self.assertIsNone(self.card(a_thread())["written"])

    def test_an_outdated_thread_on_a_blank_line_still_says_where_it_was_written(self):
        anchor = dict(a_thread()["anchor"], startLine=3, endLine=3, code="")

        card = self.card(a_thread(anchor=anchor, outdated=True), placed=False)

        self.assertEqual(card["written"], {"text": "Written on line 3:", "code": ""})


if __name__ == "__main__":
    unittest.main()
