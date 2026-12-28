// The browser view's Files changed tab: the file tree and every file's diff. DOM-free: draw_tree.js and
// draw_files.js draw it.

import { fileClaims } from "./claims.js";
import { parseDiff } from "./diff.js";
import { headerLine, orderFiles, stopBlock } from "./review_path.js";
import { diffRows, splitRows, withThreads } from "./diff_rows.js";
import { languageOf, lineTokens } from "./highlight.js";
import { placedThreads } from "./cursor.js";
import { draftsOf } from "./drafts.js";
import { inTreeOrder, outOfDate, overview, pathRun, overviewTotal, readingOrder, sorting, treeRows } from "./file_tree.js";
import { viewedNextTarget } from "./scroll.js";
import { vimOn } from "./settings.js";
import { allFolded, isFolded } from "./state.js";
import { boxModel, heldHint, linesText, threadCard } from "./threads.js";
import { unreadIn } from "./unread.js";
import { viewLabel, viewPicker } from "./views.js";

// The diff's files, one per path: git gives two for a file that changed its type (a file that
// became a link is deleted, then added), and the viewed mark, threads and fold are the path's
function byPath(parsed) {
  const files = new Map();
  for (const part of parsed) {
    const had = files.get(part.path);
    if (!had) {
      files.set(part.path, { ...part, parts: [part] });
      continue;
    }
    had.parts.push(part);
    Object.assign(had, { status: "type changed", additions: had.additions + part.additions, deletions: had.deletions + part.deletions });
  }
  return [...files.values()];
}

// What a file's header says of it besides its path
function note(file) {
  if (file.status === "renamed" || file.status === "copied") return `${file.status} from ${file.oldPath}`;
  return file.status === "modified" ? "" : file.status;
}

// What stopBlock() builds with: a node as data, {tag, class, text, kids}, which draw_files.js draws
const asData = (tag, props = {}, ...kids) => ({ tag, ...props, kids: kids.flat().filter(Boolean) });

// The popover the reviewer opened with all the review path says of a file, while the path and the
// diff have the file
function pathPopover(state, files) {
  const file = state.own.pathPopover?.file;
  const block = files.some((f) => f.path === file) ? stopBlock(state.server.reviewPath, file, asData) : null;
  return block ? { file, block } : null;
}

// What ends <path> in Reading order: {text (its button), label (where it goes)}
function nextModel(files, path) {
  const target = viewedNextTarget(files, path);
  return target ? { text: "Viewed, next", label: `Next: ${target.file}` } : { text: "Viewed", label: "The last file" };
}

const DRAFT_HINT = "⌘/Ctrl+Enter sends. Shift-click another line number to cover more lines.";

// The box of a draft. <away>: it isn't under its lines, so it shows the code it posts to. <path>:
// it is away from its file too, so its title names the file
function draftBox(state, { key, anchor: a }, { away = false, path = false } = {}) {
  return {
    ...boxModel(state, key, "draft"),
    title: `Comment on ${path ? `${a.path}, ` : ""}${linesText(a.side, a.start, a.end)}`,
    was: away ? { text: "The diff doesn't show these lines as you picked them. The comment goes with this code:", code: a.code } : null,
    hint: [heldHint(state), DRAFT_HINT].filter(Boolean).join(" "),
  };
}

// The sides of <row> to mark as picked: those that one of <ranges> ({side, start, end}) covers
const pickedSides = (row, ranges) => ["old", "new"].filter((side) =>
  ranges.some((r) => r.side === side && row[side] >= r.start && row[side] <= r.end));

// A draft the reviewer closed isn't under its lines, until they comment on them again
const withoutClosed = (rows) => rows.flatMap((r) => {
  if (r.kind !== "below") return [r];
  const drafts = r.drafts.filter((d) => !d.closed);
  return r.threads.length || drafts.length ? [{ ...r, drafts }] : [];
});

// A line row with the coloured pieces of its text, or of each half's when it is split (diff_rows.js).
// Each line is read alone: the browser has no file's whole text (#299)
function coloured(row, language) {
  const one = (line) => line && { ...line, pieces: lineTokens(line.text, language) };
  return "left" in row ? { ...row, left: one(row.left), right: one(row.right) } : one(row);
}

const between = (side, a, b) => ({ side, start: Math.min(a, b), end: Math.max(a, b) });

// The file's rows with its comments, as cards and boxes: {top: {threads, drafts}, rows}, unified
// or split as the reviewer chose. A line row says which of its sides are picked: by the drag under
// way, by the Vim keys' selection, and by the drafts under their lines, and the one the line
// cursor is on says its side. What sits under a line says its side
function commented(state, path, rows, drafts, language) {
  const found = withThreads(rows, { path, threads: state.server.threads, drafts });
  const placed = { ...found, rows: withoutClosed(found.rows) };
  const { drag } = state.own;
  const { cursor, visual } = vimOn(state) ? state.own.vim : {};
  const here = cursor?.file === path ? cursor : null;
  const ranges = placed.rows.flatMap((r) => (r.kind === "below" ? r.drafts.map((d) => d.anchor) : []));
  if (drag?.path === path) ranges.push(between(drag.side, drag.from, drag.to));
  if (visual?.file === path && here) ranges.push(between(visual.side, visual.line, here.line));
  const onCursor = (r) => (here?.side && r[here.side] === here.line ? { cursor: here.side } : null);
  const onSide = (model, { anchor }) => ({ ...model, side: anchor.side });
  const laidOut = state.own.settings.layout === "split" ? splitRows(placed.rows) : placed.rows;
  return {
    top: { threads: placed.top.threads.map((t) => threadCard(t, state, { placed: false })), drafts: placed.top.drafts.map((d) => draftBox(state, d, { away: true })) },
    rows: laidOut.map((r) => {
      if (r.kind === "below") {
        return {
          ...r,
          threads: r.threads.map((t) => onSide(threadCard(t, state, { placed: true }), t)),
          drafts: r.drafts.map((d) => onSide(draftBox(state, d), d)),
        };
      }
      return r.kind === "line" ? { ...coloured(r, language), picked: pickedSides(r, ranges), ...onCursor(r) } : r;
    }),
  };
}

// A file without its threads: what the reviewer is writing stays under its lines
function threadless(file) {
  const rows = file.rows.flatMap((r) => {
    if (r.kind !== "below") return [r];
    return r.drafts.length ? [{ ...r, threads: [] }] : [];
  });
  return { ...file, top: { ...file.top, threads: [] }, rows };
}

// The toolbar's open threads: {count, position (the focused one's place among them, 0 when none
// is), text}, or null without one
function threadNav(files, state) {
  const open = placedThreads(files, state.server.threads);
  if (!open.length) return null;
  const position = open.findIndex((t) => t.id === state.own.vim.focus) + 1;
  const text = position ? `Open thread ${position} of ${open.length}` : `${open.length} open thread${open.length === 1 ? "" : "s"}`;
  return { count: open.length, position, text };
}

/** The tab <model> (filesChanged) as the reviewer sees it: without the threads in the diff while
 *  they hide them. The Conversation tab's links are found in the whole model. */
export const asShown = (model, state) => (state.own.hideComments ? { ...model, files: model.files.map(threadless) } : model);

/** The tab's model from the page <state>, which has a poll's answers: {kind: "files", layout
 *  ("unified" or "split"), sidebar (the file tree shows), commentsHidden (the reviewer hid the threads in the diff: asShown
 *  takes them out), picker (the view picker, views.js), sorts (the sort control, file_tree.js), overview (the review path's intro as markdown blocks, [] for none), overviewTotal (its minutes, "" for none), pathRun (where the run that writes the review path stands, file_tree.js, null for none), outOfDate (that the review
 *  path is, or ""), tree (rows,
 *  file_tree.js, the filtered ones, the selected file marked), filtered (what to say when the
 *  filter leaves none), files (in the sort's order, all of them: {path, note, additions,
 *  deletions, viewed, folded, threadCount (its threads of any status; the header links them to the Conversation tab),
 *  claims (what its header says of the claims about it, claims.js's fileClaims; "" for none),
 *  pathLine (what its header says of the review path, review_path.js's
 *  headerLine), next (Viewed, next in Reading order: {text, label}, else null), top, rows (diff_rows.js, of that layout, with its threads as cards,
 *  threads.js, and its drafts as boxes: boxModel plus {title, was: {text, code} | null, hint};
 *  under a line each also has side; a line row has picked, its sides to mark, and the line
 *  cursor's has cursor, its side)}), popover (the review path's, while one is open: {file, block: {tag, class, text,
 *  kids}}, or null), loose (the boxes of the drafts of files that aren't in the diff),
 *  foldAll (the toolbar's button: {text}, Collapse all or Expand all, as state.js's toggleFoldAll does; null without a file),
 *  threadNav (the toolbar's open threads: {count, position (the focused one's place among them, 0 for none), text}; null without one),
 *  progress: {viewed, total, text}, empty (what to say without a file)}. */
export function filesChanged(state) {
  const { changeset, threads, viewed, reviewPath } = state.server;
  const changed = byPath(parseDiff(changeset.diff));
  const drafts = draftsOf(state);
  const { sort, sorts } = sorting(state.own.sort, reviewPath);
  const listed = sort === "order" ? readingOrder(reviewPath, changed) : null;
  const inOrder = listed ? orderFiles(changed, listed) : inTreeOrder(changed);
  const files = inOrder.map((file) => {
    const rows = file.parts.flatMap(diffRows);
    const folded = isFolded(state, file.path);
    // Of an open file only: a folded one's rows aren't drawn. Its first line, if shown, may say
    // what a file with no known extension is
    const language = folded ? null : languageOf(file.path, rows.find((r) => r.new === 1)?.text);
    return {
      language, path: file.path, note: note(file), additions: file.additions, deletions: file.deletions,
      viewed: viewed.includes(file.path), folded,
      threadCount: threads.filter((t) => t.anchor?.file === file.path).length,
      pathLine: reviewPath ? headerLine(reviewPath, file.path) : null,
      claims: fileClaims(state.server.claims, file.path),
      next: listed ? nextModel(inOrder, file.path) : null,
      ...commented(state, file.path, rows, drafts, language),
    };
  });
  // The drafts of a file that isn't in the diff: shown above the files, so that what was typed in
  // them doesn't go out of sight. Its threads are on the Conversation tab
  const gone = (path) => !changed.some((f) => f.path === path);
  const loose = drafts.filter((d) => gone(d.anchor.path)).map((d) => draftBox(state, d, { away: true, path: true }));
  const tree = treeRows({ files: changed, threads, viewed, filter: state.own.filter, listed, isUnread: unreadIn(state) })
    .map((r) => (r.kind === "file" ? { ...r, selected: r.path === state.own.selected } : r));
  const marked = files.filter((f) => f.viewed).length;
  return {
    kind: "files", layout: state.own.settings.layout, sidebar: !state.own.hideTree, commentsHidden: state.own.hideComments, picker: viewPicker(state), sorts, pathRun: pathRun(state.server.reviewPathRun), outOfDate: outOfDate(reviewPath), overview: overview(reviewPath), overviewTotal: overviewTotal(reviewPath), tree, files, loose,
    popover: pathPopover(state, files),
    filtered: files.length && !tree.length ? `No file's path has “${state.own.filter}”.` : "",
    foldAll: files.length ? { text: allFolded(state, files.map((f) => f.path)) ? "Expand all" : "Collapse all" } : null,
    threadNav: threadNav(files, state),
    progress: { viewed: marked, total: files.length, text: `${marked} of ${files.length} files viewed` },
    empty: files.length ? "" : `No changes in ${viewLabel(changeset.view)}.`,
  };
}
