"""Syntax colour for the browser's diff (#291): which language a file is, and the coloured pieces of
each of its lines. One module (web/highlight.js) that node runs, with highlight.js vendored beside
it (web/vendor/highlightjs); no browser, no watcher, no files written."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "lib", "difftate", "adapters", "inbound", "review_api", "web")
MODULE = os.path.join(WEB, "highlight.js")


@unittest.skipUnless(shutil.which("node"), "needs node")
class JsTest(unittest.TestCase):
    def run_js(self, body):
        script = f"import * as h from {json.dumps('file://' + MODULE)};\n{body}"
        run = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)


class TheLanguageOfAFile(JsTest):
    def language(self, path, first_line=""):
        return self.run_js(f"console.log(JSON.stringify(h.languageOf({json.dumps(path)}, {json.dumps(first_line)})));")

    def test_comes_from_its_extension(self):
        self.assertEqual(
            {p: self.language(p) for p in ("a/b.py", "x.mjs", "x.tsx", "main.go", "init.lua", "run.sh", "README.md",
                                           "d.json", "ci.yml", "s.css", "i.html", "Q.PY")},
            {"a/b.py": "python", "x.mjs": "javascript", "x.tsx": "typescript", "main.go": "go",
             "init.lua": "lua", "run.sh": "bash", "README.md": "markdown", "d.json": "json", "ci.yml": "yaml",
             "s.css": "css", "i.html": "xml", "Q.PY": "python"})

    def test_comes_from_a_shebang_when_the_name_has_no_known_extension(self):
        self.assertEqual(
            [self.language("bin/difftate", "#!/usr/bin/env python3"), self.language("bin/x", "#!/bin/bash"),
             self.language("bin/y", "#!/usr/bin/env node")],
            ["python", "bash", "javascript"])

    def test_is_null_for_a_file_with_neither(self):
        self.assertEqual([self.language("LICENSE"), self.language("a.xyz", "plain text"), self.language("bin/z", "")],
                         [None, None, None])

    def test_goes_by_the_name_first_so_a_script_called_py_with_a_shell_shebang_is_python(self):
        self.assertEqual(self.language("t.py", "#!/bin/sh"), "python")


class TheColouredPiecesOfLines(JsTest):
    def tokens(self, language, text):
        return self.run_js(f"await h.load({json.dumps(language)});\n"
                           f"console.log(JSON.stringify(h.tokens({json.dumps(text)}, {json.dumps(language)})));")

    def test_a_line_has_its_pieces_as_start_end_and_scope_over_its_text(self):
        self.assertEqual(self.tokens("python", "def f(x): return 1  # c"), [[
            [0, 3, "hljs-keyword"], [4, 5, "hljs-title function_"], [6, 7, "hljs-params"],
            [10, 16, "hljs-keyword"], [17, 18, "hljs-number"], [20, 23, "hljs-comment"]]])

    def test_a_scope_that_runs_over_several_lines_is_in_each_of_them(self):
        # "\"\"\"a" is chars 0-4 of line 0; line 1 is all string; line 2 is "b" and the closing quotes
        self.assertEqual(self.tokens("python", '"""a\n  prose with def and return\nb"""\nx = 1'), [
            [[0, 4, "hljs-string"]], [[0, 27, "hljs-string"]], [[0, 4, "hljs-string"]], [[4, 5, "hljs-number"]]])

    def test_offsets_are_in_the_text_of_the_line_not_in_its_escaped_form(self):
        # the quotes and "<" are one character each, though highlight.js writes them as &quot; and &lt;
        self.assertEqual(self.tokens("python", 'x = "a<b" & 1'), [[[4, 9, "hljs-string"], [12, 13, "hljs-number"]]])

    def test_a_piece_inside_a_piece_has_both_scopes_outermost_first(self):
        self.assertEqual(self.tokens("javascript", "`a${b}`"),
                         [[[0, 2, "hljs-string"], [2, 6, "hljs-string hljs-subst"], [6, 7, "hljs-string"]]])

    def test_a_language_that_is_not_loaded_or_none_gives_lines_with_no_pieces(self):
        self.assertEqual(self.run_js('console.log(JSON.stringify([h.tokens("a\\nb", "go"), h.tokens("a", null)]));'),
                         [[[], []], [[]]])

    def test_one_line_alone_is_coloured_as_code_whatever_the_lines_around_it_were(self):
        # the fallback for a file with no version to read: a line of a docstring is not known to be one
        inside = "  prose with def and return"
        self.assertEqual(self.tokens("python", inside), [[[8, 12, "hljs-keyword"], [13, 16, "hljs-keyword"], [17, 20, "hljs-title function_"],
                                                        [21, 27, "hljs-keyword"]]])


class ThePiecesOfALineWithItsChangedWords(JsTest):
    def merged(self, length, pieces, words):
        return self.run_js(f"console.log(JSON.stringify(h.merge({length}, {json.dumps(pieces)}, {json.dumps(words)})));")

    def test_the_whole_line_is_cut_where_either_a_piece_or_a_word_starts_or_ends(self):
        # "return value": a keyword at 0-6, the word "n value" 8-12 starts inside the plain text
        self.assertEqual(self.merged(12, [[0, 6, "hljs-keyword"], [7, 12, "hljs-number"]], [[4, 9]]), [
            [0, 4, "hljs-keyword", False], [4, 6, "hljs-keyword", True], [6, 7, None, True],
            [7, 9, "hljs-number", True], [9, 12, "hljs-number", False]])

    def test_a_line_with_neither_is_one_plain_segment_and_an_empty_line_has_none(self):
        self.assertEqual([self.merged(5, [], []), self.merged(0, [], None)], [[[0, 5, None, False]], []])


class TheVendoredHighlighter(JsTest):
    VENDOR = os.path.join(WEB, "vendor", "highlightjs")

    def test_every_file_is_the_one_its_readme_records(self):
        with open(os.path.join(self.VENDOR, "README.md")) as f:
            recorded = dict((name, digest) for digest, name in re.findall(r"^([0-9a-f]{64})  (\S+)$", f.read(), re.M))
        on_disk = {os.path.relpath(os.path.join(d, n), self.VENDOR) for d, _, names in os.walk(self.VENDOR)
                   for n in names if n.endswith(".min.js")}
        self.assertEqual(set(recorded), on_disk)
        for name, digest in recorded.items():
            with open(os.path.join(self.VENDOR, name), "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), digest, name)

    def test_has_the_licence_it_is_vendored_under(self):
        with open(os.path.join(self.VENDOR, "LICENSE")) as f:
            self.assertIn("BSD 3-Clause License", f.read())

    def test_every_language_of_the_table_loads_and_colours_a_line(self):
        samples = {"python": "def f(): pass", "javascript": "const a = 1;", "typescript": "let a: number = 1;",
                   "go": "func main() {}", "lua": "local a = 1", "bash": "echo $HOME # c", "markdown": "# Title",
                   "json": '{"a": 1}', "yaml": "a: 1", "css": "a { color: red; }", "xml": "<a b='c'></a>"}
        self.assertEqual(self.run_js(
            f"const out = {{}}; for (const [l, t] of Object.entries({json.dumps(samples)})) "
            "{ await h.load(l); out[l] = h.tokens(t, l)[0].length > 0; } console.log(JSON.stringify(out));"),
            {l: True for l in samples})


if __name__ == "__main__":
    unittest.main()
