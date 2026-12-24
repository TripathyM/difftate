// Draws every file's header, diff (unified or split) and comments (files_changed.js), and the
// popover with what the review path says of a file. What is the same keeps its nodes.

import { pinnedHeight } from "./draw_header.js";
import { drawBox, drawThread } from "./draw_threads.js";
import { merge } from "./highlight.js";
import { el, icon, keptByKey, keptWhileSame, lineCounts, place } from "./dom.js";
import { FILE_HEAD, anyShown, foldTarget, lineShown, popoverPlace, readable, uncoverBy } from "./scroll.js";

const cards = new Map(); // path -> the node shown for it

const comments = ({ threads, drafts }, on) => [...threads.map((t) => drawThread(t, on)), ...drafts.map((d) => drawBox(d, on))];

// A line's number on <side>: pressing it starts a pick, which dragging over others, or Shift-click,
// makes longer
function number(path, side, line, on) {
  if (line === null) return el("td", { class: "number" });
  const spot = { path, side, line };
  return el("td", { class: `number ${side}` }, el("button", {
    type: "button", text: line, "data-focus": `line:${side}:${line}:${path}`,
    title: "Comment on this line. Drag, or Shift-click, to cover more lines",
    "aria-label": `Comment on ${side === "old" ? "old " : ""}line ${line} of ${path}`,
    onmousedown: (e) => { if (e.button === 0) { e.preventDefault(); on.dragStart(spot, e.shiftKey); } },
    // A click without a pointer: the keyboard's
    onclick: (e) => { if (e.detail === 0) { on.dragStart(spot, e.shiftKey); on.dragEnd(); } },
  }),
  );
}

// A line's text in its coloured pieces (highlight.js's tokens), the words changed from its pair's
// (diff_rows.js) marked: a word is one span, round at its two ends, with the pieces inside it
function code(cls, { text, words = [], pieces = [] }) {
  const part = ([start, end, kind]) => (kind ? el("span", { class: `tok-${kind}`, text: text.slice(start, end) }) : text.slice(start, end));
  return el("td", { class: cls }, merge(text.length, pieces, words).flatMap(({ word, parts }) =>
    (word ? [el("span", { class: "word" }, parts.map(part))] : parts.map(part))));
}

// A line's row, unified or split. The pointer over a line number takes a drag there
function lineRow(path, r, layout, on) {
  const pickable = (side) => {
    const cell = number(path, side, r[side], on);
    cell.addEventListener("mouseover", () => { if (r[side] !== null) on.dragOver({ path, side, line: r[side] }); });
    return cell;
  };
  if (layout === "unified") return el("tr", {}, pickable("old"), pickable("new"), code("code", r));
  // One half of a split row: its side's number and text, or two empty cells
  const half = (side, line) => {
    if (!line) return [el("td", { class: `number empty ${side}` }), el("td", { class: `code empty ${side}` })];
    const cell = pickable(side);
    cell.className += ` ${line.type}`;
    return [cell, code(`code ${side} ${line.type}`, line)];
  };
  return el("tr", {}, half("old", r.left), half("new", r.right));
}

const SIDES = ["old", "new"];
// How wide a table is, in cells, and which of them hold line numbers
const CELLS = { unified: ["number", "number", ""], split: ["number", "", "number", ""] };

// What sits under a line: unified in one place, split under each side
function belowRow(layout) {
  const places = (layout === "split" ? SIDES : [null]).map((side) => ({ side, node: el("div", { class: "comments" }) }));
  const colspan = CELLS[layout].length / places.length;
  return { node: el("tr", { class: "below" }, places.map((p) => el("td", { colspan }, p.node))), places };
}

// The rows under lines, kept for what is in them, not for their line numbers, which change when
// lines are added above: a row stays, so a box in it isn't taken off the page. (items, on, taken:
// the rows used in this draw)
function keptBelow(layout) {
  const held = new Map(); // a thread's id or a draft's key -> the row it was in
  return (r, on, taken) => {
    const ids = [...r.threads.map((t) => t.id), ...r.drafts.map((d) => d.key)];
    const had = ids.map((id) => held.get(id)).filter((row) => row && !taken.has(row));
    // Of two rows that became one, keep the one the reviewer is in
    const row = had.find((h) => h.node.contains(document.activeElement)) ?? had[0] ?? belowRow(layout);
    taken.add(row);
    ids.forEach((id) => held.set(id, row));
    for (const { side, node } of row.places) {
      const here = (all) => (side ? all.filter((x) => x.side === side) : all);
      place(node, comments({ threads: here(r.threads), drafts: here(r.drafts) }, on));
    }
    return row.node;
  };
}

// A node stopBlock() built, as data ({tag, kids, ...props}, files_changed.js)
const fromData = ({ tag, kids, ...props }) => el(tag, props, kids.map(fromData));

// What a file's header says of the review path: pressing it shows the whole of it
const pathLine = (path, { badge, key, text, more }, on) => el("button", {
  type: "button", class: "path-line", "data-focus": `path:${path}`, title: "All the review path says of this file",
  "aria-haspopup": "dialog", "aria-expanded": "false", onclick: () => on.togglePathPopover(path),
},
el("span", { class: "path-badge", text: badge }),
key ? el("span", { class: "key-stop", text: "★" }) : null,
el("span", { class: "path-text", text }),
more ? el("span", { class: "muted", text: more }) : null);

// What ends a file in Reading order
const nextBar = (path, { text, label }, on) => el("div", { class: "viewed-next" },
  el("span", { class: "muted next-label", text: label }),
  el("button", { type: "button", class: "btn primary", "data-focus": `next:${path}`, onclick: () => on.viewedNext(path) }, text));

// A file's card. Its header is drawn anew when what it says changes; its rows and comments change
// in place. on: draw_threads.js's, and {fold(path, folded), viewed(path, viewed): a promise of
// whether it was taken, viewedNext(path), onlyFile(path), togglePathPopover(path), dragStart(spot, extend), dragOver(spot), dragEnd()}
function makeCard(path, on) {
  const top = el("div", { class: "comments file-top" });
  const tbody = el("tbody");
  const columns = Object.fromEntries(Object.entries(CELLS).map(([layout, cells]) =>
    [layout, el("colgroup", {}, cells.map((c) => el("col", { class: c || false })))]));
  const table = el("table", {}, tbody);
  const endSlot = el("div");
  const body = el("div", {}, top, table, endSlot);
  const node = el("section", {}, body);
  const heads = keptWhileSame();
  const ends = keptWhileSame();
  const lines = keptWhileSame();
  const below = { unified: keptBelow("unified"), split: keptBelow("split") };

  function row(r, i, layout, taken) {
    if (r.kind === "below") return below[layout](r, on, taken);
    if (r.kind !== "line") return lines(`${layout}:${r.kind}:${i}`, r, () => el("tr", { class: r.kind }, el("td", { colspan: CELLS[layout].length, text: r.text })));
    const { picked, cursor, ...line } = r;
    const tr = lines(`${layout}:${r.type}:${r.old}:${r.new}`, line, () => lineRow(path, line, layout, on));
    // A class, so a drag, or the line cursor's move, redraws no row
    tr.className = ["code-line", r.type, ...picked.map((side) => `picked-${side}`), cursor && `cursor-${cursor}`].filter(Boolean).join(" ");
    return tr;
  }

  function header(f) {
    const box = el("input", {
      type: "checkbox", checked: f.viewed, "data-focus": `viewed:${path}`,
      onchange: async () => { if (!(await on.viewed(path, box.checked))) box.checked = f.viewed; },
    });
    return el("div", { class: "file-head" },
      el("button", { type: "button", class: "fold", "data-focus": `fold:${path}`, "aria-expanded": String(!f.folded), "aria-label": `${f.folded ? "Open" : "Fold"} ${path}`, onclick: () => on.fold(path, !f.folded) },
        icon(f.folded ? "folded" : "open")),
      el("span", { class: "path", text: path }),
      el("span", { class: "muted note", text: f.note }),
      f.pathLine ? el("span", { class: "path-slot" }, pathLine(path, f.pathLine, on)) : null,
      f.threadCount ? el("button", {
        type: "button", class: "file-threads", "data-focus": `threads:${path}`, title: `Show only the threads of ${path} on the Conversation tab`,
        text: `${f.threadCount} ${f.threadCount === 1 ? "thread" : "threads"}`, onclick: () => on.onlyFile(path),
      }) : null,
      lineCounts(f),
      el("label", { class: "viewed-box", title: "Stays checked until the file's diff changes" }, box, "Viewed"));
  }

  return {
    node,
    update({ layout, ...f }) {
      node.className = `file${f.folded ? " folded" : ""}`;
      // The header is the card's own child: sticky, it stays while any of the file is on screen
      place(node, [heads("head", [f.note, f.additions, f.deletions, f.viewed, f.folded, f.pathLine, f.threadCount], () => header(f)), body]);
      body.hidden = f.folded;
      if (f.folded) return; // its rows are drawn when it is open
      place(endSlot, f.next ? [ends("next", f.next, () => nextBar(path, f.next, on))] : []);
      place(top, comments(f.top, on));
      top.hidden = !f.top.threads.length && !f.top.drafts.length;
      table.className = `diff ${layout}`;
      place(table, [columns[layout], tbody]);
      const taken = new Set();
      place(tbody, f.rows.map((r, i) => row(r, i, layout, taken)));
    },
  };
}

const card = keptByKey(makeCard);

const blocks = keptWhileSame();
let openedFor = null; // the file the popover was last opened for

/** The review path's popover as <shown> says (files_changed.js's popover), or none. It is opened only for
 *  another file than the last: closed by the browser (Escape, a click elsewhere), it stays closed
 *  while the state catches up (main.js), even if that click draws the page. */
export function drawPathPopover(shown) {
  const popover = document.getElementById("path-popover");
  const file = shown?.file ?? null;
  for (const path of cards.keys()) lineOf(path)?.setAttribute("aria-expanded", String(path === file));
  if (!shown) {
    openedFor = null;
    if (popover.matches(":popover-open")) popover.hidePopover();
    return;
  }
  place(popover, [blocks("block", [file, shown.block], () => fromData(shown.block))]);
  placePathPopover(file);
  if (openedFor === file) return;
  openedFor = file;
  if (!popover.matches(":popover-open")) popover.showPopover();
  popover.scrollTop = 0;
}

const lineOf = (file) => cards.get(file)?.querySelector(".path-line");

/** Put the popover by <file>'s line, where that is now. */
export function placePathPopover(file) {
  const line = lineOf(file);
  if (!line) return;
  const { left, width, top, bottom, maxHeight } = popoverPlace(line.getBoundingClientRect(), { width: document.documentElement.clientWidth, height: window.innerHeight });
  const px = (value) => (value === null ? "auto" : `${value}px`);
  Object.assign(document.getElementById("path-popover").style, { left: px(left), width: px(width), top: px(top), bottom: px(bottom), maxHeight: px(maxHeight) });
}

/** Whether any of <file>'s review path line is in the window, below the pinned header. */
export function isLineInSight(file) {
  const line = lineOf(file);
  return Boolean(line) && anyShown(line.getBoundingClientRect(), { ...viewport(), fileHead: false });
}

// How <card> is on screen (scroll.js)
function onScreen(card) {
  if (!card) return null;
  const { top, bottom } = card.getBoundingClientRect();
  return { folded: card.classList.contains("folded"), top, bottom };
}

/** The progress, every file, and the drafts without one, of the Files changed tab's model. */
export function drawFiles({ layout, files, loose, progress, empty }, on) {
  document.getElementById("progress").replaceChildren(progress.text, el("progress", { max: progress.total || 1, value: progress.viewed }));
  document.getElementById("empty").textContent = empty;
  document.getElementById("empty").hidden = !empty;
  const was = new Map(files.map((f) => [f.path, onScreen(cards.get(f.path))])); // before the nodes change
  const nodes = files.map((f) => card(f.path, { ...f, layout }, on));
  cards.clear();
  files.forEach((f, i) => cards.set(f.path, nodes[i]));
  place(document.getElementById("files"), nodes);
  const away = document.getElementById("loose");
  place(away, loose.map((d) => drawBox(d, on)));
  away.hidden = !loose.length;
  const target = foldTarget(files, (path) => was.get(path), pinnedHeight());
  if (target !== null) scrollToFile(target);
}

/** Put the top of <path>'s diff at the top of the window. */
export const scrollToFile = (path) => cards.get(path)?.scrollIntoView({ block: "start" });

/** Bring a thread link's <target> (scroll.js) to the top of the window, for the thread <id>.
 *  Without one, the thread's card is brought there (the Conversation tab's). */
export function scrollToTarget(target, id) {
  const line = !target || target.row === null ? null : rowNode(target);
  (line ?? document.getElementById(`thread-${id}`))?.scrollIntoView({ block: "start" });
}

// A target's row on the page
const rowNode = ({ file, row }) => cards.get(file)?.querySelector("tbody").children[row];

// The window, as scroll.js asks what is on screen in it
const viewport = () => ({ pinned: pinnedHeight(), height: window.innerHeight });
const anyOnScreen = (node, fileHead) => Boolean(node) && anyShown(node.getBoundingClientRect(), { ...viewport(), fileHead });
const lineOnScreen = (node) => lineShown(node.getBoundingClientRect(), viewport());

// What sticks or floats over the page, so that no scroll of the window moves it from under a
// header. A folded file's header is all of its card: it can't stick, and isn't one of these
const STAYS_PUT = "#pinned, .file:not(.folded) > .file-head, [popover], dialog, #toasts";

/** Scroll <node>, where the keyboard went, out from under the headers, unless it stays put. */
export function uncover(node) {
  if (node.closest(STAYS_PUT) || (node.closest(".sidebar") && getComputedStyle(node.closest(".sidebar")).position === "sticky")) return;
  // Only in an open file, below its header, is there a file's header over a node
  const fileHead = Boolean(node.closest(".file:not(.folded) > :not(.file-head)"));
  const by = uncoverBy(node.getBoundingClientRect(), { ...viewport(), fileHead });
  if (by) window.scrollBy(0, by);
}

/** The first line of the diff on screen, as a target (scroll.js), or null. */
export function firstLineShown() {
  for (const [file, card] of cards) {
    const line = [...card.querySelectorAll("tbody > tr.code-line")].find(lineOnScreen);
    if (line) return { file, row: [...line.parentElement.children].indexOf(line) };
  }
  return null;
}

/** Whether <target> is on screen: its line, or with no row any of its file. */
export function isOnScreen({ file, row }) {
  if (row !== null) {
    const line = rowNode({ file, row });
    return Boolean(line) && lineOnScreen(line);
  }
  return anyOnScreen(cards.get(file));
}

/** Whether any of the thread <id>'s card is on screen: not on the other tab, nor hidden. */
export function isThreadOnScreen(id) {
  const card = document.getElementById(`thread-${id}`);
  // Only in a file is there a file's header over a card: a folded one on the Conversation tab,
  // right under the pinned header, is all in the room a file's header would take
  return anyOnScreen(card, Boolean(card?.closest(".file")));
}

/** The unread comments on screen now, enough of each to be read (scroll.js): [{thread, comment}],
 *  their ids. On either tab: a card on the hidden one takes no room. */
export const unreadShown = () => [...document.querySelectorAll("[data-unread]")].flatMap((card) => {
  const { thread, unread: comment } = card.dataset;
  const node = card.querySelector(`[data-comment="${CSS.escape(comment)}"]`);
  // Only in a file is there a file's header over a comment
  const shown = node && readable(node.getBoundingClientRect(), { ...viewport(), fileHead: Boolean(card.closest(".file")) });
  return shown ? [{ thread, comment }] : [];
});

/** The path of the file at the top of the window, or null. A folded file's header doesn't stick,
 *  so it is all of its card, and only the pinned header can cover it. */
export const fileAtTop = () => [...cards].find(([, card]) => anyOnScreen(card, !card.classList.contains("folded")))?.[0] ?? null;

// Put the window at <y>, with room added under the files where the page is too short for that
function scrollWithRoom(y) {
  const tab = document.getElementById("files-tab");
  tab.style.minHeight = `${Math.max(0, y + window.innerHeight - tab.getBoundingClientRect().top - window.scrollY)}px`;
  window.scrollTo(0, y);
}

/** Put <path>'s file at the top of the window, also the last one, or one of a few folded ones. */
export function fileToTop(path) {
  const card = cards.get(path);
  if (card) scrollWithRoom(card.getBoundingClientRect().top + window.scrollY - pinnedHeight());
}

/** Where the reviewer is on Files changed, for filesBack: {y (the window's), line (what names the
 *  first line of the diff below the headers, the same in both layouts; null with none, or at the
 *  top of the page, where what comes in above is to be seen), top (that line's)}. */
export function filesPlace() {
  const y = window.scrollY;
  const covered = pinnedHeight() + FILE_HEAD;
  const row = y ? [...document.querySelectorAll("#files .file:not(.folded) tbody > tr.code-line")]
    .find((r) => r.getBoundingClientRect().top >= covered) : null;
  // A context line, or a split row, has two numbers: the new side's, the later one, names it
  const line = row ? [...row.querySelectorAll('button[data-focus^="line:"]')].at(-1)?.dataset.focus : null;
  return { y, line: line ?? null, top: row?.getBoundingClientRect().top };
}

/** Put the window back at a filesPlace(): its line at the height it had, or just below the headers
 *  when it was under the window; without the line, at the same y. */
export function filesBack({ y, line, top }) {
  const row = line ? document.querySelector(`#files [data-focus="${CSS.escape(line)}"]`)?.closest("tr") : null;
  const box = row?.getBoundingClientRect();
  const height = top < window.innerHeight ? top : pinnedHeight() + FILE_HEAD;
  scrollWithRoom(box?.height ? box.top + window.scrollY - height : y);
}

/** Bring <target>'s line into sight, scrolling no further than that; with no row, its file's top. */
export function reveal(target) {
  if (target.row === null) scrollToFile(target.file);
  else rowNode(target)?.scrollIntoView({ block: "nearest" });
}
