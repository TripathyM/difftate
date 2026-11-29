"""Collapse all / Expand all in the browser view's Files changed (#290): one control folds or
unfolds every file, on the files' own folds (web/state.js, files_changed.js, the Vim key in
web/vim.js). Node runs it, with API answers shaped like the released transcript's."""
import json
import shutil
import unittest

from browser import answers, run_js


@unittest.skipUnless(shutil.which("node"), "needs node")
class FoldingAllFiles(unittest.TestCase):
    def run_page(self, steps, show, poll=None):
        return run_js("page", f"""
import * as st from "{{STATE}}";
let s = st.polled(st.initialState("files"), {json.dumps(poll or answers())});
const paths = () => m.pageModel(s).body.files.map((f) => f.path);
const control = () => m.pageModel(s).body.foldAll;
const folded = () => m.pageModel(s).body.files.map((f) => f.folded);
const press = () => {{ s = st.toggleFoldAll(s, paths()); }};
{steps}
console.log(JSON.stringify({show}));""")

    def test_with_a_file_open_it_collapses_all_and_with_every_file_folded_it_expands_all(self):
        # long.py is viewed, so it starts folded; app.py and README.md are open
        got = self.run_page("""
const start = [control(), folded()];
press();
const collapsed = [control(), folded()];
press();""", show="[start, collapsed, [control(), folded()]]", poll=answers(viewed=["long.py"]))

        self.assertEqual(got, [
            [{"text": "Collapse all"}, [False, True, False]],
            [{"text": "Expand all"}, [True, True, True]],
            [{"text": "Collapse all"}, [False, False, False]],
        ])

    def test_with_no_file_in_the_view_there_is_nothing_to_fold_and_no_control(self):
        empty = dict(answers()["changeset"], diff="")

        got = self.run_page("", show="control()", poll=answers(changeset=empty))

        self.assertIsNone(got)


import test_browser_vim as vim  # noqa: E402  (its harness: the page, a fake screen and API)


@unittest.skipUnless(shutil.which("node"), "needs node")
class TheVimKey(vim.Keys):
    def test_Space_r_z_collapses_all_then_expands_all_and_says_which(self):
        got = self.run_keys("""
const seen = [];
for (let i = 0; i < 2; i++) { await leader("z"); seen.push([files().map((f) => f.folded), vim().line]); }
out(seen);""")

        self.assertEqual(got, [[[True, True], "Every file is folded"], [[False, False], "Every file is open"]])

    def test_on_the_conversation_tab_there_are_no_files_to_fold(self):
        got = self.run_keys("""
await leader("z");
out([vim().line, state.own.folds]);""", tab="conversation")

        self.assertEqual(got, ["No file on screen", {}])
