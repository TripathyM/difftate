"""The browser view keeps the reviewer's reading place (#400): each tab's when they return to it,
and their line through a change that moves the diff's lines. Node runs web/reading_place.js, which
says where the window goes after a draw, and the fold of all files (web/actions.js)."""
import json
import shutil
import unittest

from browser import answers, run_js


def shown(tab="files", **changes):
    """What a draw shows, as main.js tells it."""
    return dict({"review": "one", "view": "", "tab": tab, "hideComments": False, "layout": "unified"}, **changes)


@unittest.skipUnless(shutil.which("node"), "needs node")
class WhereTheWindowGoes(unittest.TestCase):
    def after(self, *draws):
        """Where the window goes after each of <draws>: (what it shows, the place on screen
        before it)."""
        return run_js("reading_place", f"""
const turn = m.readingPlaces();
console.log(JSON.stringify({json.dumps(draws)}.map(([next, here]) => turn(next, () => here))));""")

    def test_each_tab_gets_its_place_back_and_a_tab_not_seen_yet_starts_at_its_top(self):
        got = self.after((shown("files"), None), (shown("conversation"), "files at 2500"),
                         (shown("files"), "talk at 600"), (shown("conversation"), "files at 2600"))

        self.assertEqual(got, [None, "top", "files at 2500", "talk at 600"])

    def test_a_draw_of_the_same_tab_leaves_the_window_where_it_is(self):
        self.assertEqual(self.after((shown(), None), (shown(), "at 100")), [None, None])

    def test_hiding_the_comments_or_another_layout_keeps_the_place_on_files_changed_only(self):
        files = self.after((shown(), None), (shown(hideComments=True), "line 7"),
                           (shown(hideComments=True, layout="split"), "line 9"))
        talk = self.after((shown("conversation"), None), (shown("conversation", layout="split"), "at 40"))

        self.assertEqual([files, talk], [[None, "line 7", "line 9"], [None, None]])

    def test_another_review_starts_at_the_top_and_so_does_its_other_tab(self):
        got = self.after((shown(), None), (shown("conversation"), "files at 2500"),
                         (shown("conversation", review="two"), "talk at 300"), (shown("files", review="two"), "at 0"))

        self.assertEqual(got, [None, "top", "top", "top"])

    def test_another_view_forgets_the_place_on_files_changed_and_keeps_the_conversations(self):
        got = self.after((shown("conversation"), None), (shown("files"), "talk at 300"),
                         (shown("conversation"), "files at 2500"), (shown("conversation", view="HEAD"), "talk at 400"),
                         (shown("files", view="HEAD"), "talk at 450"), (shown("conversation", view="HEAD"), "files at 9"))

        self.assertEqual(got, [None, "top", "talk at 300", None, "top", "talk at 450"])

    def test_the_desk_check_tab_keeps_a_place_of_its_own_through_the_others_and_another_view(self):
        got = self.after((shown("desk-check"), None), (shown("files"), "desk at 900"),
                         (shown("desk-check"), "files at 2500"), (shown("conversation"), "desk at 1200"),
                         (shown("conversation", view="HEAD"), "talk at 300"),
                         (shown("desk-check", view="HEAD"), "talk at 300"))

        self.assertEqual(got, [None, "top", "desk at 900", "top", None, "desk at 1200"])

    def test_nothing_is_done_while_the_review_is_loading(self):
        self.assertEqual(self.after((None, None), (shown(), None)), [None, None])


@unittest.skipUnless(shutil.which("node"), "needs node")
class FoldingEveryFile(unittest.TestCase):
    def test_collapse_all_and_expand_all_put_the_file_being_read_at_the_top(self):
        did = run_js("actions", f"""
const st = await import("{{STATE}}");
let s = st.polled(st.initialState("files"), {json.dumps(answers())});
const did = [];
const use = {{
  update: (change) => {{ s = change(s); did.push(["folded", st.allFolded(s, ["a.py", "b.py"])]); }},
  screen: {{ fileInView: () => "b.py", toTop: (path) => did.push(["top", path]) }},
}};
m.foldAll(use, ["a.py", "b.py"]);
m.foldAll(use, ["a.py", "b.py"]);
console.log(JSON.stringify(did));""")

        self.assertEqual(did, [["folded", True], ["top", "b.py"], ["folded", False], ["top", "b.py"]])


if __name__ == "__main__":
    unittest.main()
