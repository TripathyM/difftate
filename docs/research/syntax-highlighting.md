# Syntax highlighting for the browser view

Research notes for issue #291 ("Browser view: syntax highlighting in diffs"): which highlighter should layout D use, and how would it plug in. Researched 2026-11-29 against:

- this repo at `1b748c3` (branch `research-syntax-highlighting`): `lib/difftate/adapters/inbound/review_api/` (`server.py`, `json_format.py`, `web/diff.js`, `web/d/*`), `lib/difftate/adapters/outbound/git/code.py`, `docs/viewer-guide.md`, `docs/adr/0010`, `tests/test_browser_d_served.py`
- npm tarballs, downloaded and measured by me on 2026-11-29: `highlight.js` and `@highlightjs/cdn-assets` 11.12.0, `prismjs` 1.30.0 (and `2.0.0-alpha.1`), `shiki` and `@shikijs/*` 4.6.0, `web-tree-sitter` 0.27.2, `tree-sitter-wasms` 0.1.13, official grammar packages (`tree-sitter-python` 0.25.0 and others), `@wooorm/starry-night` 3.11.0, `lowlight` 3.3.0, `@speed-highlight/core` 2.1.0, `@primer/primitives` 11.10.0
- GitHub API data (releases, issues, commits) read 2026-11-29; shiki.style docs; MDN; WCAG 2.2

How to read it. Each claim carries a link (reference list at the end). **(measured)** is a number I produced; the commands and machine are in section 11. **(quoted)** is a figure a project publishes. Anything marked **(synthesis)** is my interpretation. Where GitHub's own pipeline is undocumented I say so.

---

## 0. Cheat sheet (one page)

**The question.** Layout D draws diffs line by line from `diffRows()` ([diff_rows.js L42][dr42]) into `<td class="code">` cells with add/delete colours and a word highlight ([draw_files.js L30][df30]). It is plain ES modules, no build, no npm, offline, CSP `script-src 'self'` ([server.py L215-222][srv215]).

**The finding that shapes everything (synthesis).** The API already gives a git blob id for each side of each file (`versions`, [viewer-guide L123][vg123]). Highlighting the two *whole files* and mapping tokens onto diff lines removes the "a line is a fragment" problem (section 8). It costs one new, additive API route (the API serves blob ids, not their text) and it makes the highlighter's cost depend on file size, not diff size.

| | highlight.js 11.12.0 | Prism 1.30.0 | Shiki 4.6.0, JS engine | Shiki 4.6.0, Oniguruma WASM | starry-night 3.11.0 | web-tree-sitter 0.27.2 | speed-highlight 2.1.0 |
|---|---|---|---|---|---|---|---|
| Licence | BSD-3-Clause | MIT | MIT, **grammars vary** (MIT mostly; GPL-3.0 ones exist in the full set) | same, plus Oniguruma BSD-2-Clause | MIT; grammars permissive (checked 11) | MIT; grammars MIT | CC0-1.0 |
| 11 grammars, raw / gzip (measured) | 65.7 KB / 20.7 KB | 35.5 KB / 12.8 KB | 974 KB / 152 KB (one bundle, 2 themes) | 1.39 MB / 282 KB (JS + separate `.wasm`) | 1.14 MB / 274 KB (JS + `.wasm`) | 4.62 MB / 652 KB (10 grammars, no Markdown wasm) | 16.5 KB / 5.1 KB |
| Vendor with no build step | **Yes**: official ES-module files on npm | Global `<script>` files, not modules | No: pre-bundle once (bare imports) | No: pre-bundle once, plus WASM, CSP change | No: pre-bundle once, plus WASM, CSP change | Partly: `web-tree-sitter.js` ESM plus wasm files, CSP change | Yes: ES modules |
| 2,000-line file, warm (measured) | 9 ms (py), 21 ms (js) | 4-8 ms tokenize | 41 ms (py), 321 ms (js) | 94 ms (py), 154 ms (js) | 100 ms (py), 133 ms (js) | 13 ms parse, 26-28 ms with queries | 5 ms (py), 10 ms (js) |
| Engine | regex, heuristic modes | regex | TextMate, JS regexes | TextMate, Oniguruma | TextMate (GitHub's grammars) | real parser plus queries | regex |
| State across calls | none public | none | `grammarState` (tested) | `grammarState` | none; whole input only | whole-file tree, query by range | none |
| Output | HTML string (custom emitter possible) | token tree (data) | tokens per line, with offsets | same | hast, one node tree split per line | capture ranges (you map them) | HTML string |
| Light/dark | CSS classes, trivial | CSS classes | `css-variables` theme or dual themes | same | ships `--color-prettylights-syntax-*` CSS | you write the mapping | CSS classes |
| Maintenance (checked 2026-11-29) | release 2026-08-12, active | stable 2025-03-10; v2 alpha 2026-09; active commits | release 2026-11-02, active | same | release 2026-08-30, one maintainer | release 2026-11-07, very active | very new, heavy version churn |

**Recommendation.** highlight.js 11.12.0, vendored as the ES-module files of `@highlightjs/cdn-assets` (core plus one file per language), driven by the whole-blob strategy, with a plain-text first paint and syntax tokens swapped in after. Runner-up: Shiki with the JavaScript regex engine and the `css-variables` theme, pre-bundled once with esbuild. Rejected: starry-night and tree-sitter (WASM, CSP change, size), Prism (stable line stalled, global scripts, shown tokenisation bug), speed-highlight (too young, quality). Reasons and risks in section 9.

---

## 1. What the app is (the constraints, from the code)

- **Rows are data, then DOM.** `diffRows(file)` returns `{kind: "line", type, old, new, text, words}` rows; `splitRows` copies `type`, `text`, `words` into each half ([diff_rows.js L95][dr95]). `draw_files.js` `code()` cuts `text` at the `words` ranges and wraps those in `<span class="word">` ([draw_files.js L30-38][df30]). Every row's text is set as text, never HTML.
- **Precedent for "data, never HTML".** `markdown.js` "gives data, never HTML, so whatever else was written stays text: comments and replies are untrusted", and `draw_markdown.js` draws it ([markdown.js L1-3][md1]). It is hand-written (57 lines); **nothing in the repo is vendored today**, so a highlighter would be the first third-party code (`git grep` for cdn, vendor, node_modules, package.json, npm outside `docs/research` finds only a comment in `bin/setup` about agent skills). **(synthesis)** The seam should be the same: a DOM-free module returns per-line segments, a draw module makes nodes.
- **Word highlight.** `changedWords(before, after)` returns `[start, end)` ranges in each line's text ([words.js L50][w50]). `.word` sets only a background ([style.css L196-211][css196]). Syntax colour is a foreground colour, so the two are different CSS properties.
- **Folded files are not drawn.** `if (f.folded) return; // its rows are drawn when it is open` ([draw_files.js L156][df156]). Rows are kept while their data is the same (`keptWhileSame`, [dom.js L53][dom53]).
- **The server whitelists every static file.** `PAGE_FILES` lists each path ([server.py L200-212][srv200]). A vendored file needs entries. `tests/test_browser_d_served.py` follows static `import ... from "..."` lines from `index.html` and checks each is served with the right type, and 401 without the cookie ([test L47-62][served]).
- **CSP.** `default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:` ([server.py L219-221][srv219]). Consequences: no CDN (also forbidden by the issue), no inline import map, **WebAssembly is blocked unless `script-src` has `'wasm-unsafe-eval'`**: "If a page has a CSP header and `'wasm-unsafe-eval'` isn't specified in the `script-src` directive, WebAssembly is blocked from loading and executing" ([MDN script-src][mdn-script]). A module Worker from `'self'` is allowed: `worker-src` falls back to `child-src`, then `script-src` ([MDN worker-src][mdn-worker]).
- **What the API gives.** `GET /api/changeset` returns `versions: {file: {"old", "new"}}`: "A version is a git blob id in the folder's repository: `git cat-file blob <version>` ... gives that side's whole file ... in every view, new untracked files included" ([viewer-guide L123][vg123]). Either id is null when git could not store it, e.g. the file changed since the diff ([code.py L275-298][code275]). A binary file has an entry too; a pure rename with no content change has none. **There is no HTTP route that returns a blob's text**: `git cat-file` is for viewers that run beside the repository. The browser cannot read it today.
- **ADR 0010.** Bundled viewers "use the same public API as any other viewer and get nothing it can't get. The review API only grows: calls and fields can be added but never renamed or removed", checked against the released transcript ([ADR 0010][adr10]). So a blob route is allowed but is public API (guide, transcript, tests).
- **Size context (measured).** The tracked files of this repo sum to 2,437,417 bytes (`git ls-files | xargs ls -la`). Any vendored build above ~1 MB would outweigh the rest of the repo; users install by cloning ([INSTALL.md][install]).

---

## 2. highlight.js

- **Licence.** BSD-3-Clause ([LICENSE][hl-lic]; npm metadata, `@highlightjs/cdn-assets` 11.12.0). Languages are part of the project, one licence.
- **Size (measured).** `@highlightjs/cdn-assets@11.12.0`: `es/core.min.js` 20,501 B raw / 8,199 B gz. With the 11 grammars (python, javascript, typescript, go, lua, bash, markdown, json, yaml, css, xml) concatenated: **65,730 B raw / 20,732 B gz**. Eight languages without TS/CSS/XML: 42,326 / 15,484. Their prebuilt "common" bundle (36 languages) `es/highlight.min.js`: 129,152 / 43,434. Per language (raw/gz): python 3,655/1,598; javascript 6,599/2,740; typescript 7,868/3,203; go 1,563/797; lua 1,984/1,143; bash 3,182/1,604; markdown 2,206/982; json 689/493; yaml 1,947/916; css 13,544/4,432; xml 1,992/860.
- **No build step.** The npm package `highlight.js` ships CommonJS (`"type": "commonjs"`, `main ./lib/index.js`), but `@highlightjs/cdn-assets` ships **`es/core.min.js` and `es/languages/<name>.min.js` as ES modules** (`export default hljsGrammar`) plus `es/highlight.min.js`. I loaded `core` and `python` as plain ESM in Node and highlighted a docstring: it works with no bundler (measured). So a maintainer can download the tarball and commit ~12 files; this is a download, not a build **(synthesis)**. Language modules load lazily with `import()`.
- **Speed (measured, section 11).** Whole file, warm median: python (1,902 lines) 9.3 ms; javascript (2,000 lines) 21.0 ms; lua (1,261) 2.3 ms; markdown (1,025) 2.8 ms. The maintainers publish no benchmark that I found. A competitor's self-run benchmark puts it at 5,473 ops/min on a 128 KB input vs Prism 2,575 and Shiki JS 841 ([speed-highlight README][sh-readme]; **quoted, partisan**).
- **Quality.** Regex "modes", not a grammar with a parser. Differences I saw in my probes (measured, section 11): Lua long bracket `[==[ a "q" ]] b ]==]` ended at the first `]]` (wrong; Prism, Shiki and starry-night got it right); a shell heredoc's `EOF > out.txt ...` was coloured as one string span; a fenced block in Markdown is one `code` span with no embedded language (Prism, Shiki and starry-night colour the Python inside the fence); nested template literals and Python f-strings with nested quotes were handled. Its JSX/TSX probe was fine (tags coloured via the XML sub-language); the clear gap is embedded languages **(synthesis, from six probes only)**.
- **State.** The public `highlight(code, {language, ignoreIllegals})` has no way to pass a continuation: `HighlightOptions` has two fields ([types/index.d.ts L140-143][hl-types]); the old `continuation` argument exists only on internal `_highlight`, and the result's `_top` is underscore-private ([lib/core.js L1691-1740, L2169][hl-core]). Whole input only.
- **Output shape.** An HTML string (escaped: `&quot;`, `&lt;`, `&amp;` seen). Spans nest and cross newlines (`<span class="hljs-comment">/* a\n b */</span>`: measured). To get data you either parse the string (well-formed, a small scanner) or plug a custom `__emitter` (`Emitter`: `startScope`, `endScope`, `addText`, `toHTML`, `finalize`, `__addSublanguage` is typed in `HLJSOptions`; the double underscore marks it semi-private).
- **Theming.** Classes `hljs-keyword`, `hljs-string`, ... (about 20 scopes in common use). Colour lives in CSS, so one stylesheet using `light-dark()` or Primer variables themes both modes without re-highlighting. The package ships ready CSS themes in `styles/`, including GitHub-like ones (older palette); not needed.
- **Maintenance (checked).** Releases 11.12.0 (2026-08-12), 11.11.2 (2026-06-23), 11.11.1 (2024-12-25), 11.11.0 (2024-12-14); last commit 2026-11-11; 70 open issues, 68 open PRs; 139 commits in the six months to 2026-11-29; top contributors isagalaev 2,278, sourrust 765, joshgoebel 711 ([GitHub API][gh-hl]). Slow release cadence, steady language fixes (the last commit adds Go 1.21 built-ins). Bus factor: a handful of maintainers **(synthesis)**.

## 3. Prism

- **Licence.** MIT (`package.json`, 1.30.0).
- **Size (measured).** `prism-core.min.js` 7,461 B raw / 3,165 gz. With `clike` (needed by javascript and go) and 11 languages (python, javascript, typescript, go, lua, bash, markdown, json, yaml, css, markup): **35,537 B raw / 12,842 B gz** concatenated.
- **No build step, but not modules.** 1.30.0 is a global script: it sets `window.Prism` ([prism-core.js L3, L764][prism-core]). Language files extend that global, with dependency order (`markdown` needs `markup`, `javascript` needs `clike`). Lazy loading means injecting `<script src>` tags (allowed by CSP). `2.0.0-alpha.1` (published 2026-09-08) is ESM (`"type": "module"`, `dist/index.js`) but is an alpha; the `latest` tag is still 1.30.0 ([npm][prism-npm]).
- **Speed (measured).** `Prism.tokenize` python 4.0 ms; javascript 7.9; lua 0.9; markdown 9.0. `Prism.highlight` (HTML) python 7.9; javascript 12.0.
- **Quality.** Regex grammars with a `lookbehind` emulation flag ([prism-core.js L887-894][prism-core]). My probe (measured): the Python 3.12 f-string `f"a {d["k"]} ..."` was cut at the inner quote; Lua long brackets, template literals, heredocs and Markdown fences with embedded Python were fine.
- **State.** `tokenize(text, grammar)` takes no state. **Output** is a token tree of data (`{type, content, alias}`), the best fit for "data not HTML"; tokens cross newlines (`{type:"comment", content:"/* a\n b */"}`: measured), so splitting is needed.
- **Theming.** Classes `token keyword` etc.; same as highlight.js.
- **Maintenance (checked).** Stable releases 1.30.0 (2025-03-10), 1.29.0 (2022-08-23): 2.5 years between them. Commits continue (last 2026-11-19; 74 in six months) on the v2 line. 356 open issues, 113 open PRs. Top contributors Golmote 1,207, RunDevelopment 1,086, LeaVerou 406 ([GitHub API][gh-prism]). **(synthesis)** Choosing it means choosing a stable line that has not shipped in 20 months.

## 4. Shiki (and its lighter options)

- **Licence.** Shiki and its engines are MIT (npm). The grammars are not one licence: Shiki's NOTICE points to `tm-grammars/NOTICE` ([shiki NOTICE][shiki-notice]). I parsed that file (measured): of its grammar files, MIT 194, Apache-2.0 22, **GPL-3.0 5** (`ada`, `gnuplot`, `nginx`, `org`, `racket`), MPL-2.0 3, ISC 1, BSD-3-Clause 1, NOASSERTION 12 ([tm-grammars NOTICE][tm-notice]). The eleven grammars we need (python, javascript, typescript, go, lua, shellscript, markdown, json, css, html) are listed as MIT from VS Code; **`yaml` I could not find in the NOTICE** (open question). The `github-light/-dark` themes are MIT from primer/github-vscode-theme ([tm-themes NOTICE][tm-themes-notice]). Oniguruma, if used, is BSD-2-Clause (two-condition text in `COPYING`; GitHub's detector says NOASSERTION) ([kkos/oniguruma][onig]); `vscode-textmate`, `oniguruma-to-es`, `vscode-oniguruma` are MIT (npm). **Do not vendor the whole `@shikijs/langs`**; vendor the eleven.
- **Pieces (quoted).** `shiki/core` "does not include any themes or languages or the wasm binary"; `shiki/wasm` "contains the wasm binary inlined as base64 string"; the default `shiki` entry bundles all languages and themes as async chunks; stock bundles are `bundle/full` 6.4 MB min / 1.2 MB gz and `bundle/web` 3.8 MB / 695 KB ([Bundles][shiki-bundles]). Two engines: Oniguruma (WASM; "maximum language compatibility") and "JavaScript RegExp" via Oniguruma-To-ES, which "avoids loading the large Oniguruma WebAssembly file" and is "faster for some languages"; "As of Shiki 3.9.1, all built-in languages are supported"; strict by default; recommended for browsers ([Regex engines][shiki-engines]). The generated compatibility report for 4.4.3 lists 237 of 238 languages supported and 0 mismatched ([engine-js-compat.md][shiki-compat]).
- **Size (measured, esbuild 0.28.2 `--bundle --minify --format=esm`, scratch only).**

| Build | Raw | gzip |
|---|---|---|
| `shiki/core` + JS engine, no languages or themes | 166,130 | 54,249 |
| JS engine, 11 grammars, github-light + github-dark, one file | 973,844 | 151,619 |
| JS engine, 1 grammar (python), 1 theme | 247,226 | 65,592 |
| the 11 grammar modules minified one by one (lazy-loadable) | 713,394 | 83,782 |
| Oniguruma engine, same 11 grammars, `.wasm` as a separate file | 922,118 | 134,123 |
| `onig.wasm` itself (shiki 4.6.0) | 466,610 | 148,262 |
| Oniguruma engine with the wasm inlined as base64 | 1,133,999 | 293,990 |

  Large because each grammar is a JSON blob in JS (javascript 184,866 B, typescript 190,678 B unminified) and the JS engine drags in a regex transpiler.
- **No build step: no.** The package's `dist/*.mjs` use bare specifiers (`@shikijs/core`, `@shikijs/vscode-textmate`, `hast-util-to-html`, ...). Without a bundler you need an import map, and an inline import map is blocked by `script-src 'self'` (an external one is not supported by browsers) **(synthesis)**. The docs' no-build route is a CDN (`esm.sh`), which we may not use ([Install][shiki-install]). A one-off pre-bundle committed as an artefact is possible (I built and ran one in Node: 7 tokens for a 2-line Python snippet). Whether that counts as "no build step in the app" is a policy call: the app stays buildless, but the committed file is minified output of a build, hard to review and to update **(synthesis)**; the PR must record the exact command and versions.
- **Speed (measured).** Python 1,902 lines: JS engine 41.1 ms, Oniguruma 94.2 ms. The 2,000-line JS file: JS engine **321 ms** (first call 692 ms), Oniguruma 154 ms (first call 308 ms). Lua 6.4 / 14.9 ms; markdown 7.6 / 14.3 ms. Two themes at once (`themes: {light, dark}`) roughly doubles it (python 97.7 vs 41.1 ms). Neither engine wins everywhere, matching the docs' "faster for some languages". A maintainer-side benchmark of a rival puts Shiki JS at ~10x slower than speed-highlight and ~6x slower than highlight.js at 128 KB, with a 169 ms cold start ([speed-highlight README][sh-readme], **quoted, partisan**; my numbers show the same ordering for JS).
- **Quality.** TextMate grammars from VS Code: the best of the regex engines. In my probes: Python 3.12 nested-quote f-strings, Lua long brackets, shell heredoc body, template literals and Markdown fences with embedded Python were all right; TSX parsed JSX tags. Known weakness to expect: TextMate grammars work line by line with a stack, so very long lines are skipped (`tokenizeMaxLineLength`, default 0 = no limit) and a per-line time limit applies (`tokenizeTimeLimit`, default 500 ms) ([types L396-406][shiki-types]).
- **State: yes.** `codeToTokens(code, {grammarState})`, `getLastGrammarState`, `grammarContextCode` ([Grammar state][shiki-state]). The result has `grammarState`. I tested chunking (measured): python tokenised in nine 200-line chunks, each starting from the previous chunk's `grammarState`, gives **identical tokens** to one whole-file call (equal on content and colour), at 3-5 ms per chunk. Tokens come as arrays per line with `offset`, `content`, `color` ([types L321-330][shiki-types]), the easiest shape to map onto lines.
- **Theming.** Three options ([Dual themes][shiki-dual], [Theme colors][shiki-colors]): (1) one theme with inline hex colours; (2) `themes: {light, dark}`: each token carries `--shiki-light` and `--shiki-dark` (measured, in `htmlStyle`), switched by CSS, no re-highlight, but two theme passes; (3) `createCssVariablesTheme()` from `shiki/core`: tokens carry `var(--prefix-token-keyword)` and so on, and "you must define the CSS variables in your app". In my run the python sample used 8 variables: comment, keyword, foreground, punctuation, function, constant, string-expression, parameter (measured). These map onto Primer's `--prettylights-syntax-*` (section 10). The built-in `github-light/dark` themes are the older palette (keyword `#d73a49`/`#f97583`); `github-light-default`/`github-dark-default` are closer to Primer (keyword `#cf222e`/`#ff7b72`, string `#0a3069`/`#a5d6ff`) (measured, read from `@shikijs/themes`).
- **Maintenance (checked).** 4.6.0 (2026-11-02), 4.5.0 (2026-10-01), 4.4.3 (2026-08-10); last commit 2026-11-02; 79 open issues, 38 open PRs; 58 commits in six months; antfu 1,036 and octref 960 commits ([GitHub API][gh-shiki]). One dominant current maintainer **(synthesis)**; the install is split over several packages (`shiki`, `@shikijs/core`, `-engine-javascript`, `-langs`, `-themes`, `-types`, `-vscode-textmate`) that must stay in step.

## 5. starry-night (GitHub's grammars, by wooorm)

- **What it is.** "An open source version of GitHub's closed-source `PrettyLights`", TextMate grammars (600+), output as `pl-*` classes with CSS it ships ([README][sn-readme]; third party, so GitHub claims in it are secondary).
- **Licence.** MIT. Its `notice` file lists each grammar with an SPDX id; the set is "permissive" (mit 332, apache-2.0 76, bsd-3 24, isc 20, unlicense 14, mpl-2.0 8, ...: counted by me, none GPL). The 11 grammars I bundled are mit, bsd-3-clause (go), isc (json) as stated in each file's header. Oniguruma WASM from `vscode-oniguruma` (MIT, with Oniguruma BSD-2-Clause inside).
- **Size.** README: "`starry-night` and the WASM binary are 185 kB" gz, `common` (~35 languages) adds 250 kB gz, `all` is 1.6 MB (**quoted**). Measured: my esbuild bundle of `createStarryNight` + 11 grammars is 663,350 B raw / 123,392 gz, plus `onig.wasm` 473,151 / 150,942.
- **No build step: no, and a CDN trap.** The browser loader defaults to `https://esm.sh/vscode-oniguruma@2/release/onig.wasm` unless you pass `getOnigurumaUrlFetch` ([lib/get-oniguruma.default.js][sn-onig]). It needs the CSP `'wasm-unsafe-eval'`.
- **Speed (measured).** Init with `common` 42.5 ms; python 100.0 ms; javascript 132.6; lua 15.0; markdown 33.6.
- **Quality.** The reference for "looks like GitHub" for the TextMate half of GitHub's pipeline. **State:** none across calls, but output is per-line by construction: "TextMate grammars work per line, so all line endings are in the root directly" ([README][sn-readme]); I checked that a multi-line comment becomes one span per line (measured). `flagToScope('x.py')` maps a name or extension to a grammar; unknown gives `undefined` (measured).
- **Theming.** `style/both.css` defines `--color-prettylights-syntax-*` for light and dark (measured, file read). Exactly the variable family Primer uses (section 10).
- **Maintenance (checked).** 3.11.0 (2026-08-30), 3.10.0 (2026-06-08), 3.9.0 (2026-01-19); 3 open issues; one maintainer (wooorm 169 commits; the next contributors have 1 each) ([GitHub API][gh-sn]). `lowlight` (the highlight.js wrapper by the same author) has had no commit since 2024-12-14.

## 6. tree-sitter in the browser

- **Licence.** `web-tree-sitter` MIT; official grammar packages MIT (npm). `tree-sitter-wasms` (prebuilt wasm collection by a third party) is Unlicense and was built with `tree-sitter-cli ^0.20.8` and old grammar versions (python `^0.21.0`), last published 2025-10-07 ([package.json][tsw]). Use the official grammar packages instead: since 0.23-0.25 they ship `tree-sitter-<lang>.wasm` and `queries/highlights.scm` (measured: `tree-sitter-python` 0.25.0 and `tree-sitter-go` 0.25.0 contain both). **`@tree-sitter-grammars/tree-sitter-markdown` 0.3.2 ships queries but no wasm**, so Markdown has no ready wasm on npm (measured).
- **Size (measured).** Runtime: `web-tree-sitter.js` 151.8 KB plus `web-tree-sitter.wasm` 205.8 KB = 366,093 B raw / 114,875 gz. Grammars (official npm files): python 457,883; javascript 411,770; typescript 1,413,849 (tsx another 1,445,638); go 217,182; lua 49,488; bash 1,358,224; json 5,596; yaml 189,255; css 128,668; html 18,385 = **4,250,300 B raw / 537,009 gz** for ten grammars (no Markdown). Highlight queries add ~15 KB. Total about **4.6 MB / 652 KB gz**.
- **No build step: partly.** `web-tree-sitter.js` is an ES module; the wasm files are fetched. Needs `'wasm-unsafe-eval'` in the CSP (see section 1). The runtime contains `eval()` in its dynamic-linking path (`addEmAsm`, `addEmJs`; [web-tree-sitter.js L2365, L2388][wts-eval]), only reached for grammars that export `__em_js__` or `__start_em_asm`; I did not check whether the official grammars do (open question).
- **No highlighter library in JS.** The docs describe the Rust `tree-sitter-highlight`, "which is now used on GitHub.com for highlighting code written in several languages" ([syntax-highlighting doc][ts-hl]). The JS package exposes `Parser`, `Query`, `Query.captures(node, {startPosition, endPosition, ...})` ([d.ts L896-957][wts-dts]) and no highlight API (grep: none). You write: capture name to scope table, overlapping-capture precedence, `injections.scm` handling (a second parse with `includedRanges`) and `locals.scm`. **(synthesis)** That is the real cost: a few hundred lines of app code, without a ready test corpus.
- **Speed (measured).** Parse alone: python 13.3 ms, javascript 12.3, lua 4.6. Parse plus `captures` for the whole tree: 26.2, 28.3, 10.5 ms (13,253 captures for python). A range query for only the visible lines is possible; the parse is still whole-file. Language load 1-2.4 ms each (after fetch).
- **Quality.** Best available: a real syntax tree, so nesting, f-strings, template strings and JSX are structural, not regex luck. I did not compare its colouring (needs the mapping above).
- **State.** The whole-file tree *is* the state; query by range. For fragments there is `parser.parse` on the fragment with errors, no continuation.
- **Theming.** Whatever the mapping emits: classes then CSS.
- **Maintenance (checked).** tree-sitter 0.27.2 (2026-11-07), 0.27.1 (2026-10-08), 0.27.0 (2026-08-30); last commit 2026-11-27; 410 commits in six months; 112 open issues, 5 open PRs; maxbrunsfeld 3,327, amaanq 772, WillLillis 505 ([GitHub API][gh-ts]). Healthiest project here. Official grammars update on their own cadence (python 0.25.0 2025-09, json 0.24.8 2024-11, html 0.23.2 2024-11).

## 7. How GitHub itself highlights (primary sources only; gaps stated)

- **Which grammars.** Linguist's `vendor/README.md` is "a list of grammars that Linguist selects to provide syntax highlighting on GitHub". For our languages it lists: Python, Go, JavaScript, TypeScript (and CSS, HTML, ...) as **tree-sitter grammar repositories**, each marked with a snail ("not updated when Linguist is, so upstream fixes may take longer"); Lua (`LuaLS/lua.tmbundle`), Shell (`atom/language-shellscript`), YAML (`atom/language-yaml`), JSON (`Nixinova/NovaGrammars`), Markdown (`wooorm/markdown-tm-language`) as TextMate-format grammars ([vendor/README.md][ling-vendor]; read 2026-11-29; Linguist v9.7.0 is 2026-08-26).
- **The engines.** A GitHub staff maintainer wrote on 2022-03-30: GitHub is "moving away from the old Prettylights syntax highlighter" to "a new syntax highlighter called Treelights", and that licensing of some of Prettylights' code "prevents us from open sourcing" it ([linguist #5844][ling-5844]). Tree-sitter's own docs say its highlight library "is now used on GitHub.com for highlighting code written in several languages" ([tree-sitter docs][ts-hl]). The GitHub blog says "we already use Tree-sitter in many places across GitHub" ([stack graphs post][gh-sg], 2021-12-09, updated 2024-07-23). The names PrettyLights/TreeLights and the language lists come from starry-night's README, a third party. **GitHub has not published either engine; I found no GitHub engineering post describing them.**
- **Code navigation is a different thing.** Stack graphs (precise code navigation) use tree-sitter but do not colour code ([stack graphs post][gh-sg]); the repository `github/stack-graphs` is archived (GitHub API: `archived: true`, last push 2025-09-09). Irrelevant to the choice.
- **Diffs.** GitHub documents only this: "Pull Requests will now load more quickly thanks to deferred syntax highlighting. When you first land on a Pull Request's Conversation or Files tab we will show plain text diffs, and then swap in the syntax highlighted versions as soon as they are ready" ([changelog 2022-06-23][gh-deferred]). **Whether GitHub highlights whole files or hunks for a diff is not documented.** The deferred, plain-first pattern is a precedent for what section 10 proposes.
- **Primer tokens.** `@primer/primitives` 11.10.0, the package `style.css` already cites, defines `--prettylights-syntax-*` in every theme (144 matches in `dark.css`; names: `comment`, `constant`, `constantOtherReferenceLink`, `entity`, `entityTag`, `keyword`, `string`, `stringRegexp`, `variable`, `markup-*`, `metaDiffRange`, ...) (measured, file read). Light/dark values: keyword `#cf222e`/`#ff7b72`, string `#0a3069`/`#a5d6ff`, comment `#59636e`/`#9198a1`, constant `#0550ae`/`#79c0ff`, entity `#6639ba`/`#d2a8ff`, variable `#953800`/`#ffa657`. Whether github.com itself serves these is secondary knowledge (starry-night's CSS header says "based on what GitHub uses").

## 8. Whole file vs single diff lines (the fragment problem)

**The problem (measured).** Shiki on one line from inside a Python docstring, `    some prose inside a docstring with def and return`, highlighted alone: `with def`, `and`, `return` come out as keywords. With the docstring opener as context (`grammarContextCode`), the whole line is one string. Every library gives the first answer if you feed it a line alone; inside a multi-line string, comment, heredoc or template literal it is wrong, silently.

**Strategies compared.**

| | A. Whole old and new blobs, map by line number | B. Hunk text per side, state reset per hunk | C. Each line alone |
|---|---|---|---|
| Correct inside multi-line strings and comments | Yes (the file's real state) | Only if the hunk starts outside one | No |
| Needs blobs and a new API route | Yes | No | No |
| Cost grows with | file size | diff size | diff size |
| Context lines | tokens of the new blob (or old) | from the side rebuilt | per line |
| Works for added, deleted, and unsaved changes | Added: new only. Deleted: old only. Null version: fall back to B | Always | Always |

(A, B, C are my labels, **synthesis**.) Plus a hybrid for B: a hunk header gives only a function name, no state, so B cannot know it began inside a docstring. Shiki's `grammarContextCode`/`grammarState` can seed B if the state were known from a prior pass over earlier lines, which is A.

**A, in detail (synthesis).** For a unified row: delete lines take tokens from the **old blob** at `row.old`; add and context lines from the **new blob** at `row.new`. For a split row: the left half from old, the right half from new (the `half()` of a context line already carries both numbers, [diff_rows.js L95-111][dr95]). Why context from new in unified: the reader reads the file as it is now; a context line can colour differently in old and new only when an edit earlier in the file changed the state (an added `"""`), and then the new colouring is the true one for the new file. Each line is checked: if the blob's line text at that number differs from the row's `text` (CRLF, encoding, a changed file), draw that line plain. Verified cheap.

**Fallback ladder (synthesis).** (1) both blobs present: A. (2) one side null (new file, deleted file, file changed since the diff, git failed, working-tree miss): A for the present side; the other side from B. (3) neither blob, or blob too large: B for that file. (4) binary (NUL byte in the blob, or `isBinary`), unknown language, or over a size cap: plain, as today.

**Mapping each library's output to lines.**

| Library | Output | Per-line mapping |
|---|---|---|
| Shiki | `tokens[line][i] = {content, offset, color}` | direct: `tokens[row.new - 1]` |
| starry-night | hast, spans split per line, `\n` as root text nodes | walk root children, split at `\n` text nodes |
| highlight.js | HTML string, spans nest and cross lines | scan the string: track a class stack, close and reopen at each `\n`; or a custom emitter |
| Prism | nested token tree, tokens cross lines | walk the tree, split content at `\n` |
| tree-sitter | flat capture ranges `{startIndex, endIndex, name}` | bucket by line, resolve overlaps |

**Composition with the word highlight (synthesis).** Both are `[start, end)` ranges over the same line text (`words.js` for words; tokens by their cumulative offsets). Merge the boundaries of both lists, emit one segment per interval carrying `{scope?, word?}`, and keep `.word` as the background and the scope as a foreground class on the same `<span>`. `draw_files.js` `code()` then draws segments instead of the two-way cut. Nothing in `words.js` or `diff_rows.js`'s pairing changes, as it works on plain text.

**Contrast check (measured, `contrast.py`; WCAG 2.2 SC 1.4.3: 4.5:1 for text, 3:1 for large text, [WCAG][wcag]).** Primer's `prettylights` colours against the app's backgrounds:

| Foreground (light) | plain | add line | add word | delete line | delete word |
|---|---|---|---|---|---|
| comment `#59636e` | 6.11 | 5.49 | 4.57 | 5.33 | 4.35 |
| keyword `#cf222e` | 5.36 | 4.81 | 4.00 | 4.67 | **3.81** |
| string `#0a3069` | 12.81 | 11.51 | 9.58 | 11.17 | 9.11 |

| Foreground (dark, bg `#0d1117`; word over its line) | plain | add line | add word | delete line | delete word |
|---|---|---|---|---|---|
| comment `#9198a1` | 6.50 | 5.45 | **2.94** | 5.88 | **3.19** |
| keyword `#ff7b72` | 7.51 | 6.30 | **3.39** | 6.79 | **3.69** |
| constant `#79c0ff` | 9.73 | 8.17 | **4.40** | 8.81 | 4.78 |
| string `#a5d6ff` | 12.31 | 10.34 | 5.57 | 11.14 | 6.05 |

Line backgrounds are fine everywhere. **Inside a word highlight, in dark, comments and keywords fall below 4.5:1, to 2.9:1.** The issue's "word highlight and line colours still read clearly" is therefore a real design point, not a given: options are a softer syntax colour inside `.word`, or a more transparent word background in dark **(synthesis)**. Dark composites are `#2ea04366` over the line background (`#12261e`) and `#f8514966` over `#25181c`.

## 9. Recommendation

**Use highlight.js 11.12.0**, vendored from `@highlightjs/cdn-assets` as ES modules, with whole-blob highlighting, plain-first paint, and a thin DOM-free `syntax.js` that returns per-line segments.

Why (synthesis, with the evidence above):

- It is the only candidate that meets "no build, vendored, offline" without a bundling step or a CSP change: official ES-module files exist, a download and a commit.
- It is small: 66 KB raw / 21 KB gz for 11 grammars, and ~3-8 KB per language loaded lazily. The PR note is short and honest.
- It is fast enough that no Worker is needed: 9-21 ms for a 2,000-line file. That leaves the DOM (thousands of extra `<span>`s) as the real cost.
- Whole-blob highlighting covers its two weaknesses (no state API, regex-grade modes) for the cross-line cases that matter most (docstrings, block comments, template literals).
- It is the most actively maintained of the light options with an official ESM build.

Trade-offs and risks:

1. **Accuracy.** It is the least accurate of the three engines I probed: Lua long brackets of level ≥ 1 end early, no language inside Markdown fences, shell heredoc coarse. For reviewing code this mostly costs polish, not correctness. If the reviewer (user) finds it poor, the seam (segments per line) lets us swap in Shiki later.
2. **HTML-string output.** Needs a ~30-line scanner or a custom emitter to get data; both are unit-testable in node like the other DOM-free modules **(synthesis)**. Never `innerHTML` it: the app sets code as text.
3. **New API route.** Blob text is not served. Needs an additive `GET /api/blob?version=<id>` (name open), documented in the viewer guide and the released transcript (ADR 0010), restricted to ids the changeset or the review's snapshots named, with a size cap and a NUL check **(synthesis)**. Hexagonal: a core use case and a code-reader port method, not just a handler ([adapters/outbound/git/code.py][code1]).
4. **Contrast in dark word highlights** (section 8): needs a CSS decision either way, whichever library is picked.
5. **Vendor hygiene.** Commit the LICENSE and a short README with version, source URL and sha256 of each file; record 65.7 KB raw / 20.7 KB gz and BSD-3-Clause in the PR.

**Ranked runner-up: Shiki with the JavaScript engine and the `css-variables` theme.** Pick it if highlight.js quality is not good enough, or if embedded languages in Markdown and TSX matter. Cost: one pre-bundled, minified file (~1 MB raw / ~150 KB gz for 11 grammars; ~84 KB gz if loaded per language on top of 54 KB core), a policy decision about committing build output, 40-320 ms per 2,000-line file (chunkable with `grammarState`, verified; Worker allowed by CSP), and licence care (vendor only the grammars you ship). Its output (tokens per line with offsets) is the easiest to map.

**Rejected.**

| Candidate | Why not |
|---|---|
| starry-night | Closest to GitHub, but 1.14 MB raw / 274 KB gz, WASM so the CSP changes, defaults to an esm.sh URL for the WASM, one maintainer. Revisit only if exact GitHub colours become a goal. |
| web-tree-sitter | Best parser, but 4.6 MB raw / 652 KB gz for 10 grammars, no Markdown wasm on npm, CSP change, and you write the highlighter (queries, injections, overlap). Over-sized for a diff viewer. |
| Prism 1.30.0 | Smallest data-shaped output and fastest tokenizer, but global scripts (no modules), a stable line without a release since 2025-03-10, and a measured f-string mis-tokenisation. Third place. |
| Shiki, Oniguruma engine | Same pieces as the JS engine plus a 467 KB wasm and a CSP change; not faster overall (python 94 vs 41 ms; JS 154 vs 321 ms). |
| speed-highlight | 5 KB gz, CC0, fastest, but regex-light grammars and a very young, fast-changing package (2.0.0 in 2026-08, 2.2.0-2.2.3 within two days in 2026-11) **(synthesis)**. Worth a look only if size becomes the top concern. |
| Per-line highlighting without blobs | Silently wrong inside multi-line constructs (section 8). Keep only as the last fallback. |

## 10. How it would plug in (a sketch; no code written)

**Vendored files.** `lib/difftate/adapters/inbound/review_api/web/d/vendor/highlightjs/`: `core.min.js`, `languages/<lang>.min.js` (11 files), `LICENSE`, `README.md` (version 11.12.0, tarball `@highlightjs/cdn-assets-11.12.0.tgz` integrity `sha512-KvOKXODa...`, per-file sha256, size). Add each path to `PAGE_FILES` (they are `text/javascript`). Keep `import` lines in the repo's own modules in the form `^import ... from "..."` so `test_browser_d_served.py` follows them; dynamic `import()` of languages is not followed by that test, so add a test that every vendored file is served and signed-in only.

**Model and draw split (synthesis, as markdown.js does).**
- `web/d/syntax.js` (DOM-free, node-testable): `languageOf(path, firstLine)`; `lines(text, language)` returns, for each line, segments `[[start, end, scope]]`; `merge(segments, words)` returns `[[start, end, scope?, word?]]`. A name other than "highlight" avoids a clash with `highlight()` in `diff_rows.js` and the word highlight.
- Rows gain a `syntax` field next to `words` (`diffRows` and `half()` copy it), so `keptWhileSame` redraws only rows whose tokens arrived.
- `draw_files.js` `code()` draws `merge(...)` segments as spans with a scope class and, where set, `word`.

**Language choice.** By file extension from a small table (`.py .pyi` python; `.js .mjs .cjs .jsx` javascript; `.ts .tsx .mts` typescript; `.go`; `.lua`; `.sh .bash .zsh` bash; `.md` markdown; `.json`; `.yml .yaml`; `.css`; `.html .htm .xml .svg` xml), plus a shebang check on the blob's first line (`#!/usr/bin/env python3`, `bash`, `sh`, `node`). A file with neither stays plain. highlight.js has aliases (`py`, `js`, `sh`, `yml`) but no extension table, so the table is ours. No auto-detection (`highlightAuto` is slow and wrong on short files) **(synthesis)**.

**Lazy loading.** `import("/d/vendor/highlightjs/languages/python.min.js")` on the first file of that language, `hljs.registerLanguage`. Core loads on the first file with a known language. All cached by the module system.

**Which blob, which side.** As in section 8: unified delete rows from the old blob; add and context rows from the new blob; split left from old, right from new. Per-line text check before using a token list; mismatch means plain for that line.

**Blob fetch and cache.** After the changeset poll, for each shown, unfolded file with a language: fetch `versions[path].old` and `.new` once. Blob ids are content hashes, so **cache keyed by blob id** (`id + language` to `segments[]`) is valid forever and survives polls; evict by total lines. A changed file has a new id, so stale entries cannot be hit. Never fetch for folded files (their rows are not drawn: [draw_files.js L156][df156]).

**Keeping 2,000+ line diffs fast.**
- Paint plain first, swap in colour after (the GitHub changelog pattern in section 7), so first paint is as fast as today.
- Highlight file by file in idle time (`requestIdleCallback` or `scheduler.postTask`, fallback `setTimeout`), visible files first (an `IntersectionObserver` on cards).
- Whole-file cost is 9-21 ms per 2,000 lines (measured), so one file per idle slice is fine; a Worker is not needed for highlight.js. A cap (for instance 5,000 lines or 500 KB per blob) leaves bigger files plain.
- The DOM is the real cost: ~3-6 spans per line is thousands of nodes per file; patch rows in place (the existing `keptWhileSame` pattern) and leave unchanged rows alone.
- If Shiki is chosen later: 40-320 ms per file would need chunking by `grammarState` or a module Worker.

**Themes onto Primer tokens.** Add a block to `style.css` beside the existing token copies (it says "colours ... from Primer's tokens (@primer/primitives 11.10.0)"): `--prettylights-syntax-comment`, `-constant`, `-entity`, `-keyword`, `-string`, `-variable`, `-entityTag`, `-stringRegexp`, `-markup-heading` as `light-dark(<light>, <dark>)`, values from section 7. Then `.hljs-keyword { color: var(--prettylights-syntax-keyword) }` and so on for the ~15 scopes in use (`hljs-comment`, `-string`, `-number`, `-literal`, `-built_in`, `-title.function_`, `-title.class_`, `-attr`, `-variable`, `-params`, `-meta`, `-tag`, `-name`, `-section`, `-type`) (mapping is ours, **synthesis**). The page's `data-theme` and `light-dark()` already switch both modes, so no re-highlighting. Add the dark-in-`.word` rule from section 8 once someone looks at it in a browser. For Shiki the same variables would be assigned to the `css-variables` theme's `--prefix-token-*` names.

**Tests (synthesis).** `syntax.js` is DOM-free, so `run_js` tests in node cover: language by path and shebang; line splitting of multi-line spans; segment merge with word ranges; mismatch fallback. A served-files test covers the vendor paths.

## 11. How I measured (reproducible)

Machine and runtime: Apple M4 Pro (12 cores), macOS (Darwin 25.6.0), Node v24.19.0, npm 11.17.0. Scratch under `$TMPDIR/hl`; downloaded tarballs unpacked into their own directories, never executed; my scripts in a separate `scripts/` directory; npm installs used `--ignore-scripts`.

- **Tarballs and sizes.** `npm pack <pkg>@<ver>` per package; `wc -c` for raw and `gzip -9c | wc -c` for gzip. Concatenated sets: `cat core + languages | gzip -9 | wc -c`.
- **Bundles.** `esbuild --bundle --minify --format=esm` (esbuild 0.28.2) on small entry files importing `shiki/core`, `shiki/engine/javascript`, `@shikijs/langs/<lang>`, `@shikijs/themes/<theme>` (and `shiki/wasm` or `fetch('/onig.wasm')` for Oniguruma), and `@wooorm/starry-night` with its grammar modules. This is a measuring step for the research, not a proposed app step.
- **Speed.** Four inputs copied from this repo: `tests/test_watcher.py` (1,902 lines, 96 KB), the first 2,000 lines of all `web/d/*.js` concatenated (103 KB), `lua/difftate/review.lua` (1,261 lines, 46 KB), `docs/research/hexagonal-architecture.md` (1,025 lines, 81 KB). One warm-up call, then the median of 7 timed calls (5 for Shiki and starry-night), `performance.now()`, whole file in one call. Tokens or HTML only; **no DOM building**, which the browser will add. Node timings are a ranking, not a promise for a browser or a slower machine.

| Library (version) | python | javascript | lua | markdown |
|---|---|---|---|---|
| highlight.js 11.12.0 `highlight()` | 9.3 | 21.0 | 2.3 | 2.8 |
| Prism 1.30.0 `tokenize` | 4.0 | 7.9 | 0.9 | 9.0 |
| Prism 1.30.0 `highlight` (HTML) | 7.9 | 12.0 | 2.1 | 10.0 |
| Shiki 4.6.0 JS engine, `codeToTokens`, 1 theme | 41.1 | 321.3 | 6.4 | 7.6 |
| Shiki 4.6.0 Oniguruma, 1 theme | 94.2 | 154.1 | 14.9 | 14.3 |
| starry-night 3.11.0 (`common`) | 100.0 | 132.6 | 15.0 | 33.6 |
| web-tree-sitter 0.27.2 parse | 13.3 | 12.3 | 4.6 | n/a |
| web-tree-sitter parse + `captures` | 26.2 | 28.3 | 10.5 | n/a |
| lowlight 3.3.0 | 8.6 | 17.5 | n/a | n/a |
| speed-highlight 2.1.0 (HTML) | 4.9 | 9.9 | 2.2 | 1.1 |

  Also measured: Shiki JS, javascript, 8 consecutive calls: 692 (cold), 341, 320, 315, 333, 333, 323, 326 ms; first 1,000 lines 144-154 ms (linear). Shiki python line by line (1,902 calls) 46.3 ms, no faster than the whole file. Chunked with `grammarState`: 3.4-5.2 ms per 200 lines, identical output.
- **Probes** (`quality.mjs`): six short snippets (shell heredoc, Markdown fence with Python, TS generics with nested template literals, Python 3.12 f-string, Lua long string, TSX) through highlight.js, Prism, Shiki JS engine and starry-night; I read the token output by eye. Small, so a pointer, not a benchmark.
- **Contrast** (`contrast.py`): WCAG relative luminance; Primer values read from `@primer/primitives@11.10.0` `dist/css/functional/themes/{light,dark}.css`, diff backgrounds from `style.css` L32-37.
- **Sandbox.** GitHub API calls needed `api.github.com` allowed for those commands; no command needed the sandbox disabled.

## 12. Open questions / things I could not verify

- **Whole file or hunks on GitHub.** Not documented. I only found the deferred-highlighting changelog.
- **GitHub's own pipeline.** PrettyLights and TreeLights have no GitHub-authored description; the 2022 maintainer comment predates the current Linguist vendor list. The list of tree-sitter languages in starry-night's README is secondary.
- **`yaml` in Shiki's NOTICE.** `yaml.json` is in `tm-grammars/raw` but my parse of the NOTICE found no entry for it; its licence needs checking before Shiki is vendored.
- **Eval in official tree-sitter grammars.** I did not check whether any ships `__em_js__`/`__start_em_asm` exports (the only `eval` path in `web-tree-sitter.js`).
- **Browser numbers.** All timings are Node 24 on an M4 Pro. Not run in Chrome, Firefox or Safari, and not with real DOM building; Shiki's JS engine prefers the RegExp `v` flag (ES2024) and falls back to `u` with "a few less grammars" ([Regex engines][shiki-engines]); I did not test which browsers the app targets.
- **`versions` keys for renames with edits.** Not checked which path keys a renamed-and-edited file (old blob on the old path, new blob on the new?). Needed before the blob mapping handles renames.
- **Blob route security.** Whether to restrict ids to the changeset's `versions` (my suggestion), sha256-format repositories, and the exact size cap are design questions for the issue.
- **highlight.js emitter.** I read the types but did not build a custom `__emitter`; the scanner route is the lower-risk assumption.
- **Primer in the app.** `style.css` copies a subset of tokens by hand; whether the maintainers want the 15 `prettylights` values copied the same way, or a generated block, is not decided.
- **Not compared.** CodeMirror/Lezer (`@lezer/highlight` 1.2.5, `@codemirror/language` 6.13.1), sugar-high (JS/JSX only), microlight (language-agnostic, 0.0.7, last modified 2022): not relevant enough to measure.

---

## Sources

Repository (this checkout):

[dr42]: ../../lib/difftate/adapters/inbound/review_api/web/d/diff_rows.js "diffRows, L42"
[dr95]: ../../lib/difftate/adapters/inbound/review_api/web/d/diff_rows.js "half and splitRows, L95-120"
[df30]: ../../lib/difftate/adapters/inbound/review_api/web/d/draw_files.js "code(), L30-38"
[df156]: ../../lib/difftate/adapters/inbound/review_api/web/d/draw_files.js "folded files return before drawing rows, L156"
[w50]: ../../lib/difftate/adapters/inbound/review_api/web/d/words.js "changedWords, L50"
[md1]: ../../lib/difftate/adapters/inbound/review_api/web/d/markdown.js "header comment, L1-3"
[dom53]: ../../lib/difftate/adapters/inbound/review_api/web/d/dom.js "keptWhileSame, L53"
[css196]: ../../lib/difftate/adapters/inbound/review_api/web/d/style.css "diff and word colours, L196-211"
[srv200]: ../../lib/difftate/adapters/inbound/review_api/server.py "PAGE_FILES, L200-212"
[srv215]: ../../lib/difftate/adapters/inbound/review_api/server.py "PAGE_HEADERS, L215-222"
[srv219]: ../../lib/difftate/adapters/inbound/review_api/server.py "Content-Security-Policy, L219-221"
[code1]: ../../lib/difftate/adapters/outbound/git/code.py "the git code reader"
[code275]: ../../lib/difftate/adapters/outbound/git/code.py "_stored_versions, L275-298"
[vg123]: ../viewer-guide.md "GET /api/changeset, L123"
[adr10]: ../adr/0010-viewers-are-built-by-your-agent.md "ADR 0010"
[served]: ../../tests/test_browser_d_served.py "the served-files test, L47-62"
[install]: ../../INSTALL.md "INSTALL.md"

highlight.js:

[hl-lic]: https://github.com/highlightjs/highlight.js/blob/main/LICENSE "highlight.js LICENSE (BSD-3-Clause)"
[hl-types]: https://www.npmjs.com/package/highlight.js/v/11.12.0 "highlight.js 11.12.0 tarball: types/index.d.ts L140-154 (read from `npm pack highlight.js@11.12.0`)"
[hl-core]: https://www.npmjs.com/package/highlight.js/v/11.12.0 "highlight.js 11.12.0 tarball: lib/core.js (highlight L1691, _highlight L1741, _top L2169)"
[gh-hl]: https://github.com/highlightjs/highlight.js/releases "highlight.js releases; repo data via `gh api repos/highlightjs/highlight.js`, 2026-11-29"
[cdn-assets]: https://www.npmjs.com/package/@highlightjs/cdn-assets "@highlightjs/cdn-assets 11.12.0 (es/core.min.js, es/languages/*.min.js)"

Prism:

[prism-core]: https://www.npmjs.com/package/prismjs/v/1.30.0 "prismjs 1.30.0 tarball: components/prism-core.js L3, L764, L887-894"
[prism-npm]: https://www.npmjs.com/package/prismjs?activeTab=versions "prismjs dist-tags: latest 1.30.0, alpha 2.0.0-alpha.1 (2026-09-08)"
[gh-prism]: https://github.com/PrismJS/prism/releases "Prism releases; repo data via `gh api`, 2026-11-29"

Shiki:

[shiki-bundles]: https://shiki.style/guide/bundles "Shiki: Bundles"
[shiki-engines]: https://shiki.style/guide/regex-engines "Shiki: RegExp Engines"
[shiki-state]: https://shiki.style/guide/grammar-state "Shiki: Grammar State"
[shiki-dual]: https://shiki.style/guide/dual-themes "Shiki: Dual Themes"
[shiki-colors]: https://shiki.style/guide/theme-colors "Shiki: Theme Colors (css-variables theme)"
[shiki-install]: https://shiki.style/guide/install "Shiki: Installation (CDN note)"
[shiki-compat]: https://github.com/shikijs/shiki/blob/main/docs/references/engine-js-compat.md "JS engine compatibility report, 4.4.3"
[shiki-notice]: https://github.com/shikijs/shiki/blob/main/packages/shiki/NOTICE "Shiki NOTICE"
[tm-notice]: https://github.com/shikijs/textmate-grammars-themes/blob/main/packages/tm-grammars/NOTICE "tm-grammars NOTICE (parsed by me)"
[tm-themes-notice]: https://github.com/shikijs/textmate-grammars-themes/blob/main/packages/tm-themes/NOTICE "tm-themes NOTICE"
[shiki-types]: https://www.npmjs.com/package/@shikijs/types/v/4.6.0 "@shikijs/types 4.6.0 index.d.mts L321-330, L380-419"
[gh-shiki]: https://github.com/shikijs/shiki/releases "Shiki releases; repo data via `gh api`, 2026-11-29"
[onig]: https://github.com/kkos/oniguruma/blob/master/COPYING "Oniguruma COPYING (BSD, two conditions)"

starry-night:

[sn-readme]: https://github.com/wooorm/starry-night/blob/main/readme.md "starry-night README (3.11.0)"
[sn-onig]: https://www.npmjs.com/package/@wooorm/starry-night/v/3.11.0 "starry-night 3.11.0 tarball: lib/get-oniguruma.default.js"
[gh-sn]: https://github.com/wooorm/starry-night/releases "starry-night releases; repo data via `gh api`, 2026-11-29"

tree-sitter:

[ts-hl]: https://github.com/tree-sitter/tree-sitter/blob/master/docs/src/3-syntax-highlighting.md "tree-sitter docs: Syntax Highlighting"
[wts-dts]: https://www.npmjs.com/package/web-tree-sitter/v/0.27.2 "web-tree-sitter 0.27.2 tarball: web-tree-sitter.d.ts L743-790, L896-957"
[wts-eval]: https://www.npmjs.com/package/web-tree-sitter/v/0.27.2 "web-tree-sitter 0.27.2 tarball: web-tree-sitter.js L2353-2392"
[tsw]: https://www.npmjs.com/package/tree-sitter-wasms/v/0.1.13 "tree-sitter-wasms 0.1.13 package.json"
[gh-ts]: https://github.com/tree-sitter/tree-sitter/releases "tree-sitter releases; repo data via `gh api`, 2026-11-29"

GitHub:

[ling-vendor]: https://github.com/github-linguist/linguist/blob/main/vendor/README.md "Linguist: grammars selected for syntax highlighting"
[ling-5844]: https://github.com/github-linguist/linguist/issues/5844 "Linguist #5844, 2022-03-30, a GitHub team member on Prettylights and Treelights"
[gh-sg]: https://github.blog/open-source/introducing-stack-graphs/ "Introducing stack graphs (2021-12-09, updated 2024-07-23)"
[gh-deferred]: https://github.blog/changelog/2022-06-23-deferred-syntax-highlighting/ "Deferred syntax highlighting (2022-06-23)"

Other:

[sh-readme]: https://github.com/speed-highlight/core#benchmark "speed-highlight README benchmark (a competitor's own run; partisan)"
[mdn-script]: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/script-src "MDN: script-src ('wasm-unsafe-eval')"
[mdn-worker]: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/worker-src "MDN: worker-src fallback"
[wcag]: https://www.w3.org/TR/WCAG22/#contrast-minimum "WCAG 2.2 SC 1.4.3 Contrast (Minimum)"
