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

from browser import answers, run_js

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


class TheDiffsLinesCarryTheirPieces(unittest.TestCase):
    """The Files changed tab's model (web/files_changed.js): each line row says its coloured pieces,
    once its file's language is loaded. Each line is read alone: no file's whole text is known to the
    browser (the review API has no route for it), so a line inside a multi-line string is not known
    to be."""

    def model(self, steps, show, layout="unified"):
        return run_js("page", f"""
import * as st from "{{STATE}}";
import * as h from {json.dumps("file://" + MODULE)};
await h.load("python");
let s = st.setLayout(st.polled(st.initialState("files"), {json.dumps(answers())}), {json.dumps(layout)});
const file = (path) => m.pageModel(s).body.files.find((f) => f.path === path);
{steps}
console.log(JSON.stringify({show}));""")

    def test_a_unified_line_has_pieces_over_its_text_and_a_file_of_no_known_language_has_none(self):
        got = self.model("", "[file('app.py').rows.filter((r) => r.kind === 'line').map((r) => [r.text, r.pieces]), "
                             "file('README.md').rows.filter((r) => r.kind === 'line').map((r) => r.pieces)]")

        self.assertEqual(got[0][0], ["def greet(name):", [[0, 3, "hljs-keyword"], [4, 9, "hljs-title function_"], [10, 14, "hljs-params"]]])
        self.assertEqual(got[0][1], ["    return 'hi ' + name", [[4, 10, "hljs-keyword"], [11, 16, "hljs-string"]]])
        self.assertEqual(got[1], [[], []])

    def test_each_half_of_a_split_line_has_its_own_pieces(self):
        got = self.model("", "file('app.py').rows.filter((r) => r.kind === 'line').map((r) => [r.left.pieces, r.right.pieces])",
                         layout="split")

        self.assertEqual(got[0], [[[0, 3, "hljs-keyword"], [4, 9, "hljs-title function_"], [10, 14, "hljs-params"]]] * 2)
        # the deleted line on the left, its added pair on the right: each is "return" and then a string
        self.assertEqual([side[:2] for side in got[1]], [[[4, 10, "hljs-keyword"], [11, 16, "hljs-string"]],
                                                         [[4, 10, "hljs-keyword"], [11, 19, "hljs-string"]]])

    def test_a_folded_file_has_no_language_and_so_no_pieces(self):
        got = self.model("s = st.foldFile(s, 'app.py', true);",
                         "[file('app.py').language, file('README.md').language, file('app.py').rows.flatMap((r) => r.pieces ?? [])]")

        self.assertEqual(got, [None, "markdown", []])


def _rgb(hex_colour):
    h = hex_colour.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def _over(colour, background):
    """<colour> (#rrggbb or #rrggbbaa) over the opaque <background> (r, g, b)."""
    alpha = int(colour[7:9], 16) / 255 if len(colour) == 9 else 1
    return [round(f * alpha + b * (1 - alpha)) for f, b in zip(_rgb(colour[:7]), background)]


def _luminance(rgb):
    lin = [c / 255 / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a, b):
    high, low = sorted([_luminance(a), _luminance(b)], reverse=True)
    return (high + 0.05) / (low + 0.05)


class TheSyntaxColours(unittest.TestCase):
    """WCAG 2.2 SC 1.4.3: text is 4.5:1 against its background. Inside a changed word the background is
    the word's, which in the dark theme is lighter than its line's, so a syntax colour there is a
    lighter (or in light, darker) variant: --syn-<token>-word."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(WEB, "style.css"), encoding="utf-8") as f:
            cls.css = f.read()

    def pair(self, name):
        found = re.search(rf"--{re.escape(name)}: light-dark\((#[0-9a-f]{{6,8}}), (#[0-9a-f]{{6,8}})\)", self.css)
        self.assertTrue(found, name)
        return found.groups()

    def backgrounds(self, theme):
        page = _rgb(self.pair("bgColor-default")[theme])
        out = {"page": page}
        for kind in ("addition", "deletion"):
            line = _over(self.pair(f"diffBlob-{kind}Line-bgColor")[theme], page)
            out[f"{kind} line"] = line
            out[f"{kind} word"] = _over(self.pair(f"diffBlob-{kind}Word-bgColor")[theme], line)
        return out

    def tokens(self):
        names = sorted(set(re.findall(r"--syn-([A-Za-z]+): light-dark", self.css)))
        self.assertGreaterEqual(len(names), 7)
        return names

    def test_every_syntax_colour_reads_on_the_page_and_on_each_changed_line(self):
        for theme, name in enumerate(("light", "dark")):
            for background, rgb in self.backgrounds(theme).items():
                if background.endswith("word"):
                    continue
                for token in self.tokens():
                    self.assertGreaterEqual(_contrast(_rgb(self.pair(f"syn-{token}")[theme]), rgb), 4.5,
                                            f"{token} on {background}, {name}")

    def test_every_syntax_colour_reads_inside_a_changed_word_in_the_variant_made_for_it(self):
        for theme, name in enumerate(("light", "dark")):
            for background, rgb in self.backgrounds(theme).items():
                if not background.endswith("word"):
                    continue
                for token in self.tokens():
                    self.assertGreaterEqual(_contrast(_rgb(self.pair(f"syn-{token}-word")[theme]), rgb), 4.5,
                                            f"{token} on {background}, {name}")


if __name__ == "__main__":
    unittest.main()
