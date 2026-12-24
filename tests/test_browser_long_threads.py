"""The browser view collapses a long thread to its first and last comments (#304): a bar says how many
comments it hides, and opens them. Node runs it, seen in the thread's card (web/threads.js)."""
import json
import shutil
import unittest

from browser import answers, run_js
from test_browser_threads import a_thread

HARNESS = """
const st = await import("{STATE}");
const drafts = await import("{DRAFTS}");
let thread = THREAD;
let s = st.polled(st.initialState(), ANSWERS);
const card = () => m.threadCard(thread, s, { placed: true });
const ids = () => card().comments.map((c) => c.id);
const poll = (changes) => { thread = { ...thread, ...changes }; s = st.polled(s, { ...s.server, threads: [thread] }); };
"""


def comment(id, author="reviewer", **more):
    return dict({"id": id, "author": author, "by": None, "kind": "reply" if author == "agent" else "comment",
                 "body": f"text of {id}", "time": "<time>"}, **more)


def note(id, body="⏳ Read app.py"):
    return comment(id, "difftate", kind="progress", body=body)


def long_thread(*comments, **changes):
    return dict(a_thread(), comments=list(comments), **changes)


# who wrote c1..c6: the reviewer, the agent, and so on
SIX = [comment(f"c{i}", "agent" if i % 2 == 0 else "reviewer") for i in range(1, 7)]


@unittest.skipUnless(shutil.which("node"), "needs node")
class ALongThread(unittest.TestCase):
    def page(self, thread, steps="", show="ids()"):
        body = HARNESS.replace("THREAD", json.dumps(thread)).replace("ANSWERS", json.dumps(answers(threads=[thread])))
        return run_js("threads", f"{body}\n{steps}\nconsole.log(JSON.stringify({show}));")

    def test_with_more_than_three_comments_it_shows_the_first_and_last_and_a_bar_with_how_many_are_hidden(self):
        thread = long_thread(*[comment(f"r{i}") for i in range(1, 6)])

        self.assertEqual(self.page(thread), ["r1", "r5"])
        self.assertEqual(self.page(thread, show="card().more.count"), 3)

    def test_a_thread_of_three_comments_is_not_long_however_many_notes_it_has(self):
        thread = long_thread(SIX[0], note("n1"), SIX[1], note("n2"), note("n3"), SIX[2], note("n4"))

        self.assertEqual(self.page(thread), ["c1", "n1", "c2", "n2", "n3", "c3", "n4"])
        self.assertIsNone(self.page(thread, show="card().more"))

    def test_the_notes_after_the_last_comment_stay_and_those_between_go_with_the_comments_hidden(self):
        thread = long_thread(comment("r1"), note("n1"), comment("r2"), note("n2"), comment("r3"), comment("r4"),
                             note("n3"), note("n4"))

        self.assertEqual(self.page(thread), ["r1", "r4", "n3", "n4"])
        self.assertEqual(self.page(thread, show="card().more.count"), 2)

    def test_the_newest_coding_agent_reply_stays_with_what_the_reviewer_wrote_after_it(self):
        agent = lambda id: comment(id, "agent")
        long = long_thread(comment("r1"), comment("r2"), comment("r3"), agent("a4"), comment("r5"), comment("r6"))
        # a reply with only one comment before it is no reason for a bar: "1 more comment" saves nothing
        short = long_thread(comment("r1"), comment("r2"), agent("a3"), comment("r4"), comment("r5"), comment("r6"))
        early = long_thread(comment("r1"), agent("a2"), comment("r3"), comment("r4"), comment("r5"), comment("r6"))

        self.assertEqual(self.page(long), ["r1", "a4", "r5", "r6"])
        self.assertEqual(self.page(long, show="card().more.count"), 2)
        self.assertEqual(self.page(short), ["r1", "r2", "a3", "r4", "r5", "r6"])
        self.assertEqual(self.page(early), ["r1", "a2", "r3", "r4", "r5", "r6"])
        self.assertIsNone(self.page(short, show="card().more"))

    def test_an_unread_reply_and_the_run_note_after_it_stay_in_sight(self):
        thread = long_thread(*SIX[:4], comment("a5", "agent"), note("done", "✅ Done in 31s"), state="replied")

        self.assertEqual(self.page(thread), ["c1", "a5", "done"])
        self.assertEqual(self.page(thread, show="card().unread"), "a5")

    def test_opening_the_bar_shows_every_comment_and_it_stays_open_through_a_poll(self):
        thread = long_thread(*[comment(f"r{i}") for i in range(1, 6)])
        open_it = 's = st.setOpen(s, card().more.key, true);'
        newer = 'poll({ comments: [...thread.comments, { ...thread.comments[0], id: "r6" }] });'

        self.assertEqual(self.page(thread, open_it), ["r1", "r2", "r3", "r4", "r5"])
        self.assertEqual(self.page(thread, open_it, show="[card().more.open, card().more.key]"), [True, "more:" + thread["id"]])
        self.assertEqual(self.page(thread, open_it + newer), ["r1", "r2", "r3", "r4", "r5", "r6"])
        self.assertEqual(self.page(thread, open_it + "s = st.setOpen(s, card().more.key, false);"), ["r1", "r5"])

    def test_a_thread_opened_stays_apart_from_a_resolved_threads_own_fold(self):
        thread = long_thread(*[comment(f"r{i}") for i in range(1, 6)], status="resolved", state=None)
        steps = 's = st.setOpen(s, thread.id, true);'

        self.assertEqual(self.page(thread, steps, show="[card().folded, ids()]"), [False, ["r1", "r5"]])

    def test_a_reply_being_written_or_the_thread_the_vim_keys_went_to_is_never_collapsed(self):
        thread = long_thread(*[comment(f"r{i}") for i in range(1, 6)])
        typing = 's = drafts.typeIn(s, drafts.replyKey(thread.id), "Half a reply");'
        # cleared to write again: the box stays, as the Needs-you filter's does
        cleared = typing + 's = drafts.typeIn(s, drafts.replyKey(thread.id), "");'
        went_to = 's = st.withVim(s, { focus: thread.id });'

        self.assertEqual(self.page(thread, typing), ["r1", "r2", "r3", "r4", "r5"])
        self.assertEqual(self.page(thread, cleared), ["r1", "r2", "r3", "r4", "r5"])
        self.assertEqual(self.page(thread, went_to), ["r1", "r2", "r3", "r4", "r5"])
        self.assertIsNone(self.page(thread, typing, show="card().more"))
        self.assertEqual(self.page(thread, 's = st.withVim(s, { focus: "another" });'), ["r1", "r5"])


@unittest.skipUnless(shutil.which("node"), "needs node")
class OnBothTabs(unittest.TestCase):
    def comments_of_cards(self, tab):
        thread = long_thread(*[comment(f"r{i}") for i in range(1, 6)])
        out = run_js("page", f"""
const st = await import("{{STATE}}");
const s = st.polled(st.initialState({json.dumps(tab)}), {json.dumps(answers(threads=[thread]))});
const body = m.pageModel(s).body;
const cards = body.kind === "conversation" ? body.threads
  : body.files.flatMap((f) => [...f.top.threads, ...f.rows.flatMap((r) => r.threads ?? [])]);
console.log(JSON.stringify(cards.map((c) => [c.comments.map((x) => x.id), c.more && c.more.count])));""")
        return out

    def test_a_long_thread_collapses_in_conversation_and_under_its_lines_in_files_changed(self):
        self.assertEqual(self.comments_of_cards("conversation"), [[["r1", "r5"], 3]])
        self.assertEqual(self.comments_of_cards("files"), [[["r1", "r5"], 3]])


@unittest.skipUnless(shutil.which("node"), "needs node")
class ALongThreadAPollAddsTo(unittest.TestCase):
    """What a poll brings hides nothing the reviewer has on the tab (#400): the bar takes it in
    when the tab is opened again."""

    def page(self, thread, steps, show):
        """As ALongThread's, with what the page keeps after every change (main.js)."""
        keep = "const shownNow = () => { s = longs.keepShown(s); };\nshownNow();\n"
        body = HARNESS.replace("THREAD", json.dumps(thread)).replace("ANSWERS", json.dumps(answers(threads=[thread])))
        return run_js("threads", f'const longs = await import("{{LONG}}");\n{body}{keep}'
                                 f"{steps}\nconsole.log(JSON.stringify({show}));")

    def replied_again(self):
        more = SIX + [comment("c7"), comment("c8", "agent")]
        return f"poll({{ comments: {json.dumps(more)} }}); shownNow();"

    def test_a_newer_reply_hides_no_comment_that_was_shown(self):
        got = self.page(long_thread(*SIX), self.replied_again(), "[ids(), card().more.count]")

        self.assertEqual(got, [["c1", "c6", "c7", "c8"], 4])

    def test_a_thread_that_gets_long_gets_no_bar(self):
        got = self.page(long_thread(*SIX[:3]), self.replied_again(), "[ids().length, card().more]")

        self.assertEqual(got, [8, None])

    def test_the_bar_takes_it_in_when_the_tab_is_opened_again(self):
        steps = (self.replied_again()
                 + ' s = st.showTab(s, "conversation"); shownNow(); s = st.showTab(s, "files"); shownNow();')

        got = self.page(long_thread(*SIX), steps, "[ids(), card().more.count]")

        self.assertEqual(got, [["c1", "c8"], 6])

    def test_after_the_reviewer_was_at_work_in_it_the_bar_is_back_and_hides_nothing_newer(self):
        steps = f"""
const key = drafts.replyKey(thread.id);
s = drafts.typeIn(s, key, "Mine"); shownNow();
const writing = [ids().length, card().more];
{self.replied_again()}
s = drafts.dropBox(s, key); shownNow();"""

        got = self.page(long_thread(*SIX), steps, "[writing, ids(), card().more.count]")

        self.assertEqual(got, [[6, None], ["c1", "c6", "c7", "c8"], 4])
