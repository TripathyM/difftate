"""The browser view's Needs-you filter (#292): the "N need you" label on the Conversation tab shows only
the threads that need the reviewer, or all. Node runs it, seen in the page's model."""
import json
import shutil
import unittest

from browser import answers, run_js
from test_browser_unread import ASKED, thread

THREADS = [
    thread("replied"),
    thread("failed", state="failed"),
    thread("waiting", ASKED, state="waiting"),
    thread("resolved", status="resolved"),
]

HARNESS = """
const st = await import("{STATE}");
const settings = await import("{SETTINGS}");
const drafts = await import("{DRAFTS}");
const first = POLL;
let s = st.polled(st.initialState("TAB"), first);
const polled = (threads) => { s = st.polled(s, { ...s.server, threads }); };
const press = () => { s = st.pressNeedsYou(s); };
const shown = () => m.pageModel(s).body.threads.map((c) => c.id);
const label = () => { const t = m.pageModel(s).tabs[0]; return [t.needs, t.filtering]; };
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class TheNeedsYouFilter(unittest.TestCase):
    def page(self, steps, show="shown()", threads=THREADS, tab="conversation"):
        harness = HARNESS.replace("POLL", json.dumps(answers(threads=threads))).replace("TAB", tab)
        return run_js("page", f"{harness}\n{steps}\nconsole.log(JSON.stringify({show}));")

    def test_pressed_only_the_replied_and_failed_threads_show_and_pressed_again_all_do(self):
        got = self.page("const all = shown(); press(); const only = [shown(), label()]; press();",
                        "[all, only, shown(), label()]")

        every = ["replied", "failed", "waiting", "resolved"]
        self.assertEqual(got, [every, [["replied", "failed"], ["2 need you", True]], every, ["2 need you", False]])

    def test_the_tab_says_that_threads_are_hidden_and_how_many(self):
        got = self.page("const off = m.pageModel(s).body.filterNote; press();",
                        "[off, m.pageModel(s).body.filterNote, m.pageModel(s).body.empty]")

        self.assertEqual(got, ["", "Showing only the threads that need you: 2 are hidden.", ""])

    def test_with_none_left_that_needs_you_the_label_stays_to_turn_it_off_and_the_tab_says_so(self):
        got = self.page(f"press(); polled([{json.dumps(THREADS[2])}]);",
                        "[label(), shown(), m.pageModel(s).body.empty, m.pageModel(s).body.filterNote]")

        self.assertEqual(got, [["0 need you", True], [], "No thread needs you.",
                               "Showing only the threads that need you: 1 is hidden."])

    def test_with_none_that_needs_you_and_the_filter_off_there_is_no_label(self):
        self.assertEqual(self.page("", "label()", threads=[THREADS[2]]), ["", False])

    def test_pressed_on_files_changed_it_shows_the_conversation_tab_filtered_and_never_unfiltered(self):
        got = self.page("press(); const once = [s.own.tab, label()[1]]; s = st.showTab(s, 'files'); press();",
                        "[once, s.own.tab, label()[1]]", tab="files")

        self.assertEqual(got, [["conversation", True], "conversation", True])

    def test_it_is_still_on_after_a_reload(self):
        got = self.page("""
const stored = new Map();
const storage = { getItem: (k) => stored.get(k) ?? null, setItem: (k, v) => stored.set(k, v), removeItem: (k) => stored.delete(k) };
const keep = (next) => { settings.keepSettings(storage, s.own.settings, next.own.settings); s = next; };
const reload = () => { s = st.polled(st.initialState("conversation", settings.readSettings(storage)), first); };
keep(st.pressNeedsYou(s));
reload();
const on = [shown(), label()[1]];
keep(st.pressNeedsYou(s));
reload();""", "[on, shown().length, label()[1]]")

        self.assertEqual(got, [[["replied", "failed"], True], 4, False])

    def test_a_thread_with_a_reply_not_yet_sent_stays_in_sight_so_the_text_does_not_go(self):
        got = self.page("""
press();
s = drafts.typeIn(s, drafts.replyKey("replied"), "Half a reply");
polled(first.threads.map((t) => (t.id === "replied" ? { ...t, state: "working" } : t)));""")

        self.assertEqual(got, ["replied", "failed"])

    def test_a_reply_box_cleared_to_write_again_keeps_its_card_in_sight(self):
        got = self.page("""
press();
s = drafts.typeIn(s, drafts.replyKey("replied"), "Half a reply");
s = drafts.typeIn(s, drafts.replyKey("replied"), "");
polled(first.threads.map((t) => (t.id === "replied" ? { ...t, state: "working" } : t)));""")

        self.assertEqual(got, ["replied", "failed"])

    def test_pressed_it_leaves_no_thread_the_vim_keys_went_to_before(self):
        got = self.page('s = st.withVim(s, { focus: "waiting" }); press();')

        self.assertEqual(got, ["replied", "failed"])

    def test_the_thread_the_vim_keys_went_to_is_in_sight_though_the_filter_would_hide_it(self):
        got = self.page("""
press();
const { withVim } = st;
s = withVim(s, { focus: "waiting" });
const gone = shown();
s = settings.setVim(s, false);""", "[gone, shown()]")

        self.assertEqual(got, [["replied", "failed", "waiting"], ["replied", "failed"]])


if __name__ == "__main__":
    unittest.main()
