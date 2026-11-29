"""Stepping through the open threads in the browser view's Files changed (#303): the toolbar's count and
place ("Open thread 2 of 5"), its previous and next, and the keys that work without the Vim keys.
Node runs it, with a fake review API and a fake screen (as test_browser_vim.py does)."""
import unittest

from test_browser_vim import Keys, thread


# a.py has lines 1-4 and 10-12 (rows 1, 4 and 5 are lines 1, 3 and 4); b.py's one line is 1
THREADS = [thread("t1", "a.py", 3), thread("t2", "a.py", 11), thread("t3", "b.py", 1)]


class TheCountAndThePlace(Keys):
    def nav(self, steps="", threads=THREADS, **more):
        return self.run_keys(f"{steps}\nout(page().body.threadNav);", threads=threads, **more)

    def test_before_any_is_gone_to_it_counts_the_open_threads(self):
        self.assertEqual(self.nav(), {"count": 3, "position": 0, "text": "3 open threads"})

    def test_after_going_to_one_it_says_which_of_them_it_is(self):
        got = self.nav('await press("]", "r", "]", "r");')

        self.assertEqual(got, {"count": 3, "position": 2, "text": "Open thread 2 of 3"})

    def test_one_open_thread_is_counted_in_the_singular(self):
        self.assertEqual(self.nav(threads=[thread("t1")]), {"count": 1, "position": 0, "text": "1 open thread"})

    def test_a_resolved_thread_and_a_general_one_are_not_counted(self):
        got = self.nav(threads=[thread("t1"), thread("t2", "a.py", 11, status="resolved"), thread("g", None)])

        self.assertEqual(got["count"], 1)

    def test_with_no_open_thread_there_is_no_control(self):
        self.assertIsNone(self.nav(threads=[thread("t1", status="dismissed")]))


VIM_OFF = {"vim": "off"}


class SteppingThroughThem(Keys):
    def step(self, steps, threads=THREADS, **more):
        """<steps> in the page, with next(by) to press Next or Previous; out() what to give back."""
        return self.run_keys(f"const next = (by) => m.stepOpenThread(use, by);\n{steps}", threads=threads, **more)

    def test_next_and_previous_go_to_the_threads_in_the_order_of_the_files_and_scroll_to_each(self):
        got = self.step("""
const seen = [];
for (const by of [1, 1, 1, -1]) { await next(by); seen.push(did.at(-1)[2]); }
out(seen);""", kept=VIM_OFF)

        self.assertEqual(got, ["t1", "t2", "t3", "t2"])

    def test_the_thread_gone_to_is_marked_and_so_is_its_place_with_the_Vim_keys_off(self):
        got = self.step("""
await next(1);
out([page().body.threadNav.text, files().flatMap((f) => f.rows.flatMap((r) => r.threads ?? [])).map((t) => [t.id, Boolean(t.focused)])]);""", kept=VIM_OFF)

        self.assertEqual(got, ["Open thread 1 of 3", [["t1", True], ["t2", False], ["t3", False]]])

    def test_past_the_last_it_wraps_to_the_first_and_says_so(self):
        got = self.step("""
await next(1); await next(1); await next(1);
const quiet = state.own.notice;
await next(1);
out([did.at(-1)[2], quiet, state.own.notice]);""", kept=VIM_OFF)

        self.assertEqual(got, ["t1", "", "Wrapped to the first open thread"])

    def test_before_the_first_it_wraps_to_the_last(self):
        got = self.step("await next(1); await next(-1); out([did.at(-1)[2], state.own.notice]);", kept=VIM_OFF)

        self.assertEqual(got, ["t3", "Wrapped to the last open thread"])

    def test_with_the_Vim_keys_on_the_wrap_is_said_at_the_bottom_as_r_does(self):
        got = self.step("await next(1); await next(-1); out([vim().line, state.own.notice]);")

        self.assertEqual(got, ["Wrapped to the last open thread", ""])

    def test_the_first_next_goes_to_the_first_thread_even_one_above_the_first_line_on_screen(self):
        # an outdated thread is at the top of its file, over the file's first line
        got = self.step("""
await next(1);
out([did.at(-1)[2], page().body.threadNav.text]);""", threads=[thread("old", "a.py", 3, outdated=True), thread("t1", "a.py", 3)], kept=VIM_OFF)

        self.assertEqual(got, ["old", "Open thread 1 of 2"])

    def test_the_first_previous_goes_to_the_last_thread(self):
        got = self.step("await next(-1); out(did.at(-1)[2]);", kept=VIM_OFF)

        self.assertEqual(got, "t3")

    def test_with_the_cursor_put_somewhere_it_goes_on_from_there(self):
        got = self.step("""
FIRST = { file: "a.py", row: 9 }; // line 11, under which t2 is
await press("j");
await next(1);
out(did.at(-1)[2]);""", kept={})

        self.assertEqual(got, "t3")

    def test_a_general_thread_is_not_one_of_them(self):
        got = self.step("""
await next(1); await next(1);
out([page().tab, did.at(-1)[2]]);""", threads=[thread("g", None), thread("t1")], kept=VIM_OFF)

        self.assertEqual(got, ["files", "t1"])

    def test_a_folded_file_opens_for_its_thread(self):
        got = self.step("""
await next(1); await next(1); await next(1);
out(files().map((f) => f.folded));""", viewed=["b.py"], kept=VIM_OFF)

        self.assertEqual(got, [False, False])

    def test_after_a_resolve_the_count_drops_it_and_next_goes_to_the_following_thread(self):
        got = self.step("""
await next(1);
state = { ...state, server: { ...state.server, threads: state.server.threads.map((t) => (t.id === "t1" ? { ...t, status: "resolved" } : t)) } };
const left = page().body.threadNav.text;
await next(1);
out([left, did.at(-1)[2], page().body.threadNav.text]);""", kept=VIM_OFF)

        self.assertEqual(got, ["2 open threads", "t2", "Open thread 1 of 2"])

    def test_after_a_resolve_previous_goes_to_the_one_before_it(self):
        got = self.step("""
await next(1); await next(1);
state = { ...state, server: { ...state.server, threads: state.server.threads.map((t) => (t.id === "t2" ? { ...t, status: "dismissed" } : t)) } };
await next(-1);
out(did.at(-1)[2]);""", kept=VIM_OFF)

        self.assertEqual(got, "t1")

    def test_after_a_resolve_a_thread_on_the_same_line_is_not_skipped(self):
        got = self.step("""
await next(1);
state = { ...state, server: { ...state.server, threads: state.server.threads.map((t) => (t.id === "t1" ? { ...t, status: "resolved" } : t)) } };
await next(1);
out(did.at(-1)[2]);""", threads=[thread("t1"), thread("t1b"), thread("t2", "a.py", 11)], kept=VIM_OFF)

        self.assertEqual(got, "t1b")

    def test_after_a_resolve_previous_goes_to_the_one_before_even_on_the_same_line(self):
        got = self.step("""
await next(1); await next(1);
state = { ...state, server: { ...state.server, threads: state.server.threads.map((t) => (t.id === "t1b" ? { ...t, status: "dismissed" } : t)) } };
await next(-1);
out(did.at(-1)[2]);""", threads=[thread("t1"), thread("t1b"), thread("t2", "a.py", 11)], kept=VIM_OFF)

        self.assertEqual(got, "t1")

    def test_after_a_resolve_of_an_outdated_thread_next_goes_to_the_one_after_it_not_the_first(self):
        got = self.step("""
await next(1); await next(1);
state = { ...state, server: { ...state.server, threads: state.server.threads.map((t) => (t.id === "old" ? { ...t, status: "resolved" } : t)) } };
await next(1);
out(did.at(-1)[2]);""", threads=[thread("t0", "a.py", 1), thread("old", "a.py", 3, outdated=True), thread("t1", "a.py", 3)], kept=VIM_OFF)

        self.assertEqual(got, "t1")

    def test_a_long_thread_stepped_to_shows_all_its_comments_with_the_Vim_keys_off(self):
        # #304 folds a long thread's middle comments behind a bar, unless the reviewer is at work in it
        comments = [{"id": f"c{i}", "author": "reviewer", "by": None, "kind": "comment", "body": f"text {i}",
                     "time": "2026-01-01T00:00:00Z"} for i in range(1, 6)]
        long = thread("long", comments=comments)
        got = self.step("""
const shown = () => files().flatMap((f) => f.rows.flatMap((r) => r.threads ?? [])).filter((t) => t.id === "long")
  .map((t) => [t.comments.map((c) => c.id), t.more]);
const before = shown();
await next(1);
out([before, shown()]);""", threads=[long], kept=VIM_OFF)

        self.assertEqual(got[0], [[["c1", "c5"], {"at": 1, "count": 3, "open": False, "key": "more:long"}]])
        self.assertEqual(got[1], [[["c1", "c2", "c3", "c4", "c5"], None]])

    def test_with_no_open_thread_it_says_so(self):
        got = self.step("await next(1); out([did, state.own.notice]);", threads=[], kept=VIM_OFF)

        self.assertEqual(got, [[], "No open threads"])


if __name__ == "__main__":
    unittest.main()
