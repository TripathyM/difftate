"""Layout D's unread dot (#292, web/d/unread.js): the threads the coding agent has answered, or
failed on, since the reviewer last looked. Node runs it, seen in the page's model."""
import json
import shutil
import unittest

from browser_d import answers, changed, run_js
from test_browser_d_vim import Keys
from test_browser_d_vim import thread as vim_thread


def said(cid, author, kind=None):
    return {"id": cid, "author": author, "by": None, "kind": kind, "body": f"about {cid}",
            "time": "2026-01-01T10:00:00+00:00"}


# A comment of the reviewer's, then the run's progress note and the coding agent's reply
ASKED = said("c1", "reviewer")
NOTE = said("n1", "difftate", "progress")
REPLY = said("r1", "agent")


def thread(tid="t1", *comments, state="replied", status="open", file=None, line=1):
    anchor = None if file is None else {"file": file, "side": "new", "startLine": line, "endLine": line, "code": "new"}
    return {"id": tid, "anchor": anchor, "outdated": False, "status": status, "statusBy": None,
            "state": state if status == "open" else None, "comments": list(comments) or [ASKED, NOTE, REPLY]}


# The page after a first poll with POLL; polled(threads) is a later one
HARNESS = """
const st = await import("{STATE}");
const first = POLL;
let s = st.polled(st.initialState("conversation"), first);
const polled = (threads) => { s = st.polled(s, { ...s.server, threads }); };
const body = () => m.pageModel(s).body;
const dots = () => Object.fromEntries(body().threads.map((c) => [c.id, c.unread ?? null]));
"""


class Unread(unittest.TestCase):
    def page(self, threads, steps="", show="dots()", **poll):
        """<show> after the JS lines <steps> on a page whose first poll had <threads>."""
        harness = HARNESS.replace("POLL", json.dumps(answers(threads=threads, **poll)))
        return run_js("page", f"{harness}\n{steps}\nconsole.log(JSON.stringify({show}));")


@unittest.skipUnless(shutil.which("node"), "needs node")
class TheDotOnACard(Unread):
    def test_a_thread_has_it_for_a_coding_agents_reply_or_a_failed_run_the_reviewer_has_not_seen(self):
        failed = said("n2", "difftate", "progress")

        got = self.page([thread("replied"), thread("failed", ASKED, failed, state="failed")])

        # each says which comment is the news
        self.assertEqual(got, {"replied": "r1", "failed": "n2"})

    def test_a_thread_without_one_has_none_nor_has_a_resolved_or_dismissed_one(self):
        got = self.page([
            thread("held", ASKED, state="held"),
            thread("working", ASKED, NOTE, state="working"),
            thread("resolved", status="resolved"),
            thread("dismissed", status="dismissed"),
        ])

        self.assertEqual(got, {"held": None, "working": None, "resolved": None, "dismissed": None})

    def test_a_reviewer_who_replied_after_it_has_seen_it_until_the_coding_agent_replies_again(self):
        again = said("c2", "reviewer")
        steps = f"""
const replied = dots();
polled([{json.dumps(thread("t1", ASKED, NOTE, REPLY, again, said("r2", "agent")))}]);"""

        got = self.page([thread("t1", ASKED, NOTE, REPLY, again, state="waiting")], steps, "[replied, dots()]")

        self.assertEqual(got, [{"t1": None}, {"t1": "r2"}])

    def test_resolving_or_dismissing_counts_as_seeing_so_reopening_brings_no_dot_back(self):
        failed = [ASKED, said("n2", "difftate", "progress")]
        for status, comments, state in (("resolved", [ASKED, NOTE, REPLY], "replied"),
                                        ("dismissed", failed, "failed")):
            with self.subTest(status):
                closed = thread("t1", *comments, status=status)
                reopened = thread("t1", *comments, state=state)
                steps = f"""
polled([{json.dumps(closed)}]);
polled([{json.dumps(reopened)}]);"""

                self.assertEqual(self.page([reopened], steps), {"t1": None})

    def test_a_reply_that_arrives_once_the_thread_is_resolved_is_not_seen_with_it(self):
        # resolved while a run worked on it: its reply, or its failure, comes after
        working = thread("t1", ASKED, NOTE, state="working")
        closed = thread("t1", ASKED, NOTE, status="resolved")
        for name, comments, state, news in (("a reply", [ASKED, NOTE, REPLY], "replied", "r1"),
                                            ("a failed run", [ASKED, NOTE], "failed", "n1")):
            with self.subTest(name):
                steps = f"""
polled([{json.dumps(closed)}]);
polled([{json.dumps(thread("t1", *comments, status="resolved"))}]);
polled([{json.dumps(thread("t1", *comments, state=state))}]);"""

                self.assertEqual(self.page([working], steps), {"t1": news})

    def test_a_thread_resolved_again_is_seen_to_its_end_again(self):
        longer = [ASKED, NOTE, REPLY, said("n2", "difftate", "progress"), said("r2", "agent")]
        steps = f"""
polled([{json.dumps(thread("t1", status="resolved"))}]);
polled([{json.dumps(thread("t1"))}]);
polled([{json.dumps(thread("t1", *longer))}]);
polled([{json.dumps(thread("t1", *longer, status="resolved"))}]);
polled([{json.dumps(thread("t1", *longer))}]);"""

        self.assertEqual(self.page([thread("t1")], steps), {"t1": None})


@unittest.skipUnless(shutil.which("node"), "needs node")
class TheTreeAndTheTab(Unread):
    def test_the_file_tree_marks_each_file_that_has_an_unread_thread(self):
        diff = changed("a.py") + changed("b.py")
        threads = [thread("seen-to", ASKED, state="waiting", file="a.py"), thread("new", file="b.py")]

        got = self.page(threads, 's = st.showTab(s, "files");',
                        "body().tree.map((r) => [r.path, Boolean(r.unread)])",
                        changeset=dict(answers()["changeset"], diff=diff))

        self.assertEqual(got, [["a.py", False], ["b.py", True]])

    def test_the_conversation_tab_says_how_many_threads_are_unread(self):
        got = self.page([thread("a"), thread("b"), thread("c", ASKED, state="waiting")],
                        show="m.pageModel(s).tabs.map((t) => [t.id, t.unread])")

        self.assertEqual(got, [["conversation", 2], ["files", 0]])


# Fake timers: wait(ms) runs what is due. look(...) says which unread replies are on screen
TIMED = """
let now = 0, next = 0;
const due = new Map(), saw = [];
const wait = (ms) => {
  now += ms;
  for (const [id, t] of [...due]) if (t.at <= now) { due.delete(id); t.does(); }
};
const look = m.seenTimes({ set: (does, ms) => (due.set(++next, { does, at: now + ms }), next), clear: (id) => due.delete(id) },
  (thread, comment) => saw.push([thread, comment]));
const T1 = { thread: "t1", comment: "r1" };
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class OnScreenForAboutASecond(Unread):
    def timed(self, steps):
        return run_js("unread", f"{TIMED}\n{steps}\nconsole.log(JSON.stringify(saw));")

    def test_a_reply_that_stays_on_screen_is_seen_after_a_second(self):
        got = self.timed("look([T1]); wait(900); const early = saw.length; look([T1]); wait(100); saw.unshift(early);")

        # looked at again on the way, it is not timed anew
        self.assertEqual(got, [0, ["t1", "r1"]])

    def test_one_scrolled_past_sooner_is_not_and_starts_again_when_it_is_back(self):
        got = self.timed("look([T1]); wait(900); look([]); wait(900); look([T1]); wait(900);")

        self.assertEqual(got, [])

    def test_a_newer_reply_in_the_same_thread_has_its_own_second(self):
        got = self.timed('look([T1]); wait(900); look([{ thread: "t1", comment: "r2" }]); wait(900);')

        self.assertEqual(got, [])

    def test_once_seen_the_thread_has_no_dot_until_the_coding_agent_replies_again(self):
        again = thread("t1", ASKED, NOTE, REPLY, said("n2", "difftate", "progress"), said("r2", "agent"))
        steps = f"""
s = st.sawComment(s, "t1", "r1");
const after = [dots().t1, m.pageModel(s).tabs[0].unread];
polled([{json.dumps(again)}]);"""

        got = self.page([thread()], steps, "[...after, dots().t1]")

        self.assertEqual(got, [None, 0, "r2"])

    def test_nothing_is_read_under_a_dialog_or_the_submit_review_panel(self):
        got = self.page([thread()], """
const shown = [st.pageCovered(s), st.pageCovered(st.openSubmit(s, true)), st.pageCovered(st.askLive(s))];""", "shown",
                        mode={"mode": "batched", "held": []})

        self.assertEqual(got, [False, True, True])

    def test_a_reply_is_on_screen_whole_or_filling_half_the_room_below_the_headers(self):
        # a window 800 high under a pinned header of 100: in a file, whose header covers 44 more,
        # the room is 656
        boxes = {"whole": (200, 300), "cut by the foot": (750, 850), "under the headers": (120, 220),
                 "tall, filling half": (400, 2000), "tall, a strip of it": (700, 2000), "hidden": (0, 0)}

        got = run_js("scroll", f"""
console.log(JSON.stringify(Object.fromEntries(Object.entries({json.dumps(boxes)}).map(([name, [top, bottom]]) =>
  [name, m.readable({{ top, bottom, height: bottom - top }}, {{ pinned: 100, height: 800 }})]))));""")

        self.assertEqual(got, {"whole": True, "cut by the foot": False, "under the headers": False,
                               "tall, filling half": True, "tall, a strip of it": False, "hidden": False})


# A browser's storage, as localStorage is. change() keeps what changed, as main.js does, and
# reload() is a new page of the folder <at> in the same browser, with <threads> of <review>
STORED = """
const unread = await import("{UNREAD}");
const stored = new Map();
const storage = {
  get length() { return stored.size; },
  key: (i) => [...stored.keys()][i] ?? null,
  getItem: (key) => stored.get(key) ?? null,
  setItem: (key, text) => { stored.set(key, text); },
  removeItem: (key) => { stored.delete(key); },
};
let folder = "/repo";
const change = (next) => { unread.keepSeen(storage, folder, s.own.seen, next.own.seen); s = next; };
const reload = (at = folder, review = first.review, from = storage, threads = first.threads) => {
  folder = at;
  const page = st.initialState("conversation");
  s = st.polled(st.withOwn(page, { seen: unread.restoreSeen(from, at) }), { ...first, review, threads });
};
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class KeptInTheBrowser(Unread):
    def reloading(self, steps, show="dots()"):
        return self.page([thread()], STORED + steps, show)

    def test_what_was_seen_is_still_seen_after_a_reload(self):
        got = self.reloading('change(st.sawComment(s, "t1", "r1")); reload();')

        self.assertEqual(got, {"t1": None})

    def test_it_is_kept_for_each_review_of_each_folder(self):
        # a review's id is made of its branch and base alone, so two repos can share one
        got = self.reloading("""
change(st.sawComment(s, "t1", "r1"));
reload("/other");
const elsewhere = dots().t1;
reload("/repo", { ...first.review, id: "other-12345678" });
const otherReview = dots().t1;
reload("/repo");""", show="[elsewhere, otherReview, dots().t1]")

        self.assertEqual(got, ["r1", "r1", None])

    def test_a_reply_that_arrived_once_resolved_is_still_unread_after_a_reload(self):
        got = self.reloading("""
const t = first.threads[0];
const working = { ...t, state: "working", comments: t.comments.slice(0, 2) };
reload(folder, first.review, storage, [working]);
change(st.polled(s, { ...s.server, threads: [{ ...working, status: "resolved", state: null }] }));
reload(folder, first.review, storage, [{ ...t, status: "resolved", state: null }]);
change(s);
reload();""")

        self.assertEqual(got, {"t1": "r1"})

    def test_what_resolving_saw_is_kept_too(self):
        got = self.reloading("""
change(st.polled(s, { ...s.server, threads: [{ ...first.threads[0], status: "resolved", state: null }] }));
reload();""")

        self.assertEqual(got, {"t1": None})

    def test_a_thread_seen_in_another_tab_is_seen_in_this_one(self):
        got = self.reloading("""
const there = st.sawComment(s, "t1", "r1");
unread.keepSeen(storage, folder, s.own.seen, there.own.seen);
const [[key, newValue]] = stored;
const other = unread.followSeen(s.own.seen, "/other", { key, newValue });
s = st.withOwn(s, { seen: unread.followSeen(s.own.seen, folder, { key, newValue }) });""",
                             show="[Object.keys(other).length, dots().t1]")

        self.assertEqual(got, [0, None])

    def test_a_browser_that_refuses_its_storage_still_has_the_page(self):
        got = self.reloading("""
const refuses = new Proxy({}, { get() { throw new Error("blocked"); } });
unread.keepSeen(refuses, folder, s.own.seen, st.sawComment(s, "t1", "r1").own.seen);
reload("/repo", first.review, refuses);""")

        self.assertEqual(got, {"t1": "r1"})


def answered(tid, **more):
    """A thread of the Vim tests', which the coding agent answered."""
    asked = {"id": f"c-{tid}", "author": "reviewer", "body": f"about {tid}", "time": "2026-01-01T00:00:00Z"}
    return vim_thread(tid, comments=[asked, said(f"r-{tid}", "agent")], **more)


# Where ]n went: the thread it focused, on which tab, and what it said; see() is the second on screen
JUMP = """
const { sawComment } = await import("{STATE}");
const went = async () => { await press("]", "n"); return [state.own.vim.focus, state.own.tab, vim().line]; };
const see = () => { state = sawComment(state, state.own.vim.focus, `r-${state.own.vim.focus}`); };
const got = [];
"""


class TheKeyToTheNextUnreadThread(Keys):
    def test_it_is_listed_with_all_the_keys(self):
        got = self.run_keys("""
await press("?");
out(vim().help.groups.flatMap((g) => g.rows).filter((r) => r.name === "next_unread").map((r) => [r.key, r.text, r.note]));""")

        self.assertEqual(got, [["]n", "Next unread thread", ""]])

    def test_it_visits_the_unread_threads_only_in_review_order_each_after_the_last(self):
        threads = [answered("in-b", file="b.py", line=1), answered("in-a", line=3),
                   answered("general", file=None), vim_thread("read", line=1)]

        got = self.run_keys(JUMP + """
for (let i = 0; i < 3; i++) { got.push(await went()); see(); }
got.push(await went());
out(got);""", threads=threads, tab="conversation")

        self.assertEqual(got, [["general", "conversation", ""], ["in-a", "files", ""], ["in-b", "files", ""],
                               ["in-b", "files", "No unread threads"]])

    def test_after_the_last_one_it_goes_round_to_the_first_and_says_so(self):
        got = self.run_keys(JUMP + """
for (let i = 0; i < 3; i++) got.push(await went());
out(got);""", threads=[answered("one", line=1), answered("two", line=3)], tab="conversation")

        self.assertEqual(got, [["one", "files", ""], ["two", "files", ""],
                               ["one", "files", "Wrapped to the first unread thread"]])

    def test_like_the_next_open_thread_key_it_counts_from_the_cursors_line(self):
        got = self.run_keys(JUMP + """
FIRST = { file: "a.py", row: 1 };
got.push(await went());
out(got);""", threads=[answered("above", file=None), answered("below", line=3)])

        self.assertEqual(got, [["below", "files", ""]])

    def test_a_thread_files_changed_has_no_place_for_is_reached_on_the_conversation_tab(self):
        got = self.run_keys(JUMP + "got.push(await went()); out([got, did.at(-1)]);",
                            threads=[answered("gone", file="gone.py")])

        self.assertEqual(got, [[["gone", "conversation", ""]], ["showThread", None, "gone"]])


if __name__ == "__main__":
    unittest.main()
