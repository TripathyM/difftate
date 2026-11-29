// Syntax colour for the browser's diff (#291): which language a file is, and the coloured pieces
// of each of its lines. highlight.js (vendor/highlightjs, see its README) does the finding of
// tokens; this module turns what it answers into data, never HTML, so a line's text stays text:
// the code under review is untrusted. DOM-free: the page draws the pieces.

import hljs from "./vendor/highlightjs/core.min.js";

// A file's language by its extension, as the name of its grammar in vendor/highlightjs/languages
const BY_EXTENSION = {
  py: "python", pyi: "python",
  js: "javascript", mjs: "javascript", cjs: "javascript", jsx: "javascript",
  ts: "typescript", tsx: "typescript", mts: "typescript",
  go: "go", lua: "lua",
  sh: "bash", bash: "bash", zsh: "bash",
  md: "markdown", json: "json", yml: "yaml", yaml: "yaml", css: "css",
  html: "xml", htm: "xml", xml: "xml", svg: "xml",
};
// …and by the program a script's first line names ("#!/usr/bin/env python3")
const BY_PROGRAM = { python: "python", python3: "python", node: "javascript", bash: "bash", sh: "bash", zsh: "bash" };

/** The language of the file at <path>: by its extension, else by the program of its <firstLine>'s
 *  "#!", else null (no colour). Its name is one that load() takes. */
export function languageOf(path, firstLine = "") {
  const name = path.slice(path.lastIndexOf("/") + 1);
  const dot = name.lastIndexOf(".");
  const byName = dot > 0 ? BY_EXTENSION[name.slice(dot + 1).toLowerCase()] : undefined;
  if (byName) return byName;
  const shebang = /^#!\s*(?:\S*\/)?(?:env\s+(?:-\S+\s+)*)?([\w.-]+)/.exec(firstLine);
  return (shebang && BY_PROGRAM[shebang[1]]) || null;
}

/** Make <language> (a name languageOf gives) ready for tokens(). Loads its grammar once, the first
 *  time a file of it is shown. */
export async function load(language) {
  if (!Object.values(BY_EXTENSION).includes(language)) throw new Error(`no grammar for ${language}`);
  if (!hljs.getLanguage(language)) hljs.registerLanguage(language, (await import(`./vendor/highlightjs/languages/${language}.min.js`)).default);
}

const ENTITIES = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#x27;": "'" };

/** The pieces of each line of <text> in <language>: for each line, [[start, end, scope]] over its
 *  text (UTF-16 offsets, like words.js's), only for text that has a scope. The scope is the classes
 *  of the grammar's scopes it is in, outermost first ("hljs-string hljs-subst"). Only for a loaded
 *  language; any other gets lines with no pieces. */
export function tokens(text, language) {
  const lines = text.split("\n");
  const out = lines.map(() => []);
  if (!language || !hljs.getLanguage(language)) return out;
  const html = hljs.highlight(text, { language, ignoreIllegals: true }).value;
  const stack = [];
  let line = 0;
  let at = 0;
  const put = (piece) => {
    const scope = stack.join(" ");
    if (scope && piece) out[line].push([at, at + piece.length, scope]);
    at += piece.length;
  };
  for (const [, open, close, piece] of html.matchAll(/<span class="([^"]*)">|(<\/span>)|([^<]+)/g)) {
    if (open !== undefined) stack.push(open);
    else if (close) stack.pop();
    else {
      const parts = piece.replace(/&(?:amp|lt|gt|quot|#x27);/g, (e) => ENTITIES[e]).split("\n");
      parts.forEach((part, i) => {
        if (i) { line++; at = 0; }
        put(part);
      });
    }
  }
  return out;
}

const alone = new Map(); // language, then a line's text -> its pieces
const KEPT = 20000;

/** The pieces of the one line <text> read alone (tokens()'s first line), remembered: the page asks
 *  again for every line at every draw. [] for no language, or one not loaded yet: that answer isn't
 *  remembered, so the line is coloured once its grammar is. */
export function lineTokens(text, language) {
  if (!language || !hljs.getLanguage(language)) return [];
  const seen = alone.get(language) ?? alone.set(language, new Map()).get(language);
  if (!seen.has(text)) {
    if (seen.size >= KEPT) seen.clear();
    seen.set(text, tokens(text, language)[0]);
  }
  return seen.get(text);
}

/** A line of <length> characters drawn as segments: [[start, end, scope|null, word]] in order,
 *  covering all of it, cut wherever a piece (tokens()'s [start, end, scope]) or a changed word
 *  (words.js's [start, end]) starts or ends. <word> is whether the segment is in a changed word. */
export function merge(length, pieces, words) {
  const cuts = [...new Set([0, length, ...pieces.flatMap(([a, b]) => [a, b]), ...(words ?? []).flatMap(([a, b]) => [a, b])])]
    .filter((c) => c >= 0 && c <= length).sort((a, b) => a - b);
  return cuts.slice(1).map((end, i) => {
    const start = cuts[i];
    const piece = pieces.find(([a, b]) => a <= start && end <= b);
    return [start, end, piece ? piece[2] : null, (words ?? []).some(([a, b]) => a <= start && end <= b)];
  });
}
