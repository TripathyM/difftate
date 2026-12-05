// What the reviewer writes in the browser view and hasn't sent: the comment boxes of the page state
// (own.boxes): a draft, a thread's reply box, the box for a general thread, or the summary of
// Submit review. A draft is a box
// for a new thread on lines, kept per anchor (GLOSSARY.md: the file, the
// side, the line range and the code on those lines) in its review, so each is posted on its own
// lines. Here too: picking those lines, by
// dragging over line numbers or with Shift-click; what Cancel asks first; and keeping every box
// with text in the browser, where "drafts" means them all. DOM-free: each function gives a new
// state, or is given the browser's storage.

import { parseDiff } from "./diff.js";
import { codeOn, diffRows, linesShown } from "./diff_rows.js";
import { askDiscard, closeAskDiscard, openSubmit, showComments, withOwn, without } from "./state.js";

const EMPTY = { text: "", tab: "write", sending: false, error: "" };

/** The key of the reply box of the thread <id>. */
export const replyKey = (id) => `reply:${id}`;
export const repliesTo = (key) => key.slice("reply:".length);
/** The key of the box for a general thread of <review>: one for each review, so that what was
 *  typed for one branch is never posted on another's. */
export const generalKey = (review) => `general:${review}`;
/** The review whose general thread the box <key> is for, or null when it is another box. */
export const generalReview = (key) => (key.startsWith("general:") ? key.slice("general:".length) : null);

/** The key of the box for a question on a claim or a proof (claims.js): one for each review and
 *  each claim title and proof, as the claim anchor names them. */
export const askKey = (review, claimAnchor) => `ask:${review}:${JSON.stringify([claimAnchor.title, claimAnchor.proof?.text ?? null])}`;

/** The reviewer pressed Ask (or Answer) <ask> ({key, anchor: the claim anchor}): its box opens,
 *  keeping what was written in it before. <mark> ({path, box}): they drew a box on the picture at
 *  <path> first, so the question goes with it (a marked picture, GLOSSARY.md). On a video, <mark>
 *  has the frame ({start, end}: frames.js's pickFrame) and the box may be left out; <at> is the
 *  time of the frame the box was drawn on (none: the frame's start), the frame that goes as the
 *  picture. Without a mark, one made before stays. */
export function openAsk(state, { key, anchor }, mark = null) {
  const review = state.server.review.id;
  const was = boxOf(state, key).ask;
  const before = was?.claimAnchor;
  const made = mark ?? (before?.box || before?.frame ? { path: before.media.path, box: before.box, frame: before.frame, at: was.at } : null);
  const drawn = !made ? {} : made.frame
    ? { media: { path: made.path }, box: made.box ?? null, frame: made.frame }
    : { media: { path: made.path }, box: made.box };
  const at = made?.frame ? { at: made.at ?? made.frame.start } : {};
  return withOwn(withBox(state, key, { ask: { review, claimAnchor: { ...anchor, ...drawn }, ...at }, closed: false }), { active: key });
}

/** The key of the Submit review panel's summary box for <review>. */
export const summaryKey = (review) => `summary:${review}`;
/** Whether the box <key> is a summary's. */
export const isSummary = (key) => key.startsWith("summary:");

export const boxOf = (state, key) => (Object.hasOwn(state.own.boxes, key) ? state.own.boxes[key] : EMPTY);
const withBox = (state, key, changes) => withOwn(state, { boxes: { ...state.own.boxes, [key]: { ...boxOf(state, key), ...changes } } });
export const dropBox = (state, key) => withOwn(state, { boxes: without(state.own.boxes, key) });
/** The reviewer cancelled the draft <key>. One being sent stays: its call may fail, or has gone. */
export const cancelDraft = (state, key) => (boxOf(state, key).sending ? state : dropBox(state, key));
/** The reviewer pressed Cancel on the draft <key>. With something written, the page asks first
 *  (discardConfirm). */
export function pressCancel(state, key) {
  return boxOf(state, key).text.trim() ? askDiscard(state, key) : cancelDraft(state, key);
}

/** What the page asks before it throws the text of a draft away, or null: {text, yes, no}. */
export const discardConfirm = ({ own }) => (own.askDiscard
  ? { text: "Discard what you wrote in this comment?", yes: "Discard", no: "Keep writing" } : null);

/** The reviewer said yes to that question: the draft goes. */
export const discard = (state) => cancelDraft(closeAskDiscard(state), state.own.askDiscard);
/** They said no, as with Escape: the draft stays. */
export const keepWriting = (state) => closeAskDiscard(state);

/** The reviewer closed the draft <key>, keeping its text: it is out of sight until they comment
 *  on its lines again. One with nothing written goes. */
export function closeDraft(state, key) {
  return boxOf(state, key).text.trim() ? withBox(state, key, { closed: true }) : cancelDraft(state, key);
}

/** The reviewer pressed Escape in the box <key>: in the summary, the Submit review panel closes;
 *  else a draft with nothing written goes. Escape never throws text away. */
export function escapeBox(state, key) {
  if (isSummary(key)) return openSubmit(state, false);
  const box = boxOf(state, key);
  return (box.anchor || box.ask) && !box.text.trim() ? cancelDraft(state, key) : state;
}

/** The drafts of the review shown, each with its key: {key, text, tab, sending, error, anchor:
 *  {review, path, side, start, end, from (the line the pick started on), code, version, view},
 *  closed (once the reviewer closed it)}.
 *  Another review's stay, for when its branch is checked out again. */
export const draftsOf = (state) => Object.entries(state.own.boxes)
  .filter(([, box]) => box.anchor && box.anchor.review === state.server.review.id)
  .map(([key, box]) => ({ key, ...box }));

// ---------- kept in the browser, so that a reload loses nothing ----------

// One item for each box, its name saying the folder and the box. The folder, as a review's id is
// made of its branch and base alone: two repos can have the same, at the same address
const keyPrefix = (folder) => `difftate.draft:${JSON.stringify(folder)}:`;

// What is kept of a box, as text: nothing without something written. Whether it is being sent,
// why that failed and which of its tabs shows are this page's
const keptOf = (box) => (box?.text.trim() && !box.taken
  ? JSON.stringify({ text: box.text, anchor: box.anchor, ask: box.ask, closed: box.closed || undefined }) : null);

// The box a kept <text> says, or null when it says none
function keptBox(text) {
  try {
    const { text: written, anchor, ask, closed } = JSON.parse(text);
    return typeof written === "string" ? { ...EMPTY, text: written, anchor, ask, closed } : null;
  } catch { return null; }
}

/** Keep in <storage> what changed from the boxes <before> to <after> (own.boxes) of the page
 *  about <folder>: only that, so a tab doesn't undo what was written in another. */
export function keepDrafts(storage, folder, before, after) {
  if (before === after) return;
  for (const key of new Set([...Object.keys(before), ...Object.keys(after)])) {
    if (before[key] === after[key]) continue;
    const had = keptOf(before[key]);
    const text = keptOf(after[key]);
    if (text === had) continue;
    // A browser may refuse its storage (blocked, or full): what is written then lasts as long
    // as the page
    try {
      if (text === null) storage.removeItem(keyPrefix(folder) + key);
      else storage.setItem(keyPrefix(folder) + key, text);
    } catch { /* not kept */ }
  }
}

/** Another tab changed what the browser keeps (the storage event's {key, oldValue, newValue}).
 *  A box that is here as it was kept does as the other tab's did: sent or thrown away there, it
 *  must not be sent again from here. One written in here since stays as it is. */
export function followOtherTab(state, folder, { key: name, oldValue, newValue }) {
  const prefix = keyPrefix(folder);
  if (!name?.startsWith(prefix)) return state;
  const key = name.slice(prefix.length);
  const here = boxOf(state, key);
  if (here.sending || keptOf(here) !== oldValue) return state;
  if (newValue === null) return dropBox(state, key);
  const box = keptBox(newValue);
  return box ? withBox(state, key, { text: box.text, anchor: box.anchor, ask: box.ask, closed: box.closed }) : state;
}

/** The new page <state> with the boxes kept in <storage> for <folder>. */
export function restoreDrafts(state, storage, folder) {
  const prefix = keyPrefix(folder);
  const boxes = {};
  try {
    for (let i = 0; i < storage.length; i++) {
      const name = storage.key(i);
      const box = name.startsWith(prefix) ? keptBox(storage.getItem(name)) : null;
      if (box) boxes[name.slice(prefix.length)] = box;
    }
  } catch { /* none to restore */ }
  return withOwn(state, { boxes });
}

// The rows the diff shows of <path>: a file that changed its type has two parts
const rowsOf = (state, path) => parseDiff(state.server.changeset.diff).filter((f) => f.path === path).flatMap(diffRows);

// The line nearest <to> that a range from <from> can end on: the diff shows every line between
function reach(rows, side, from, to) {
  const shown = linesShown(rows, side);
  const step = to < from ? -1 : 1;
  let end = from;
  while (end !== to && shown.has(end + step)) end += step;
  return end;
}

/** The reviewer pressed on the line number <spot> ({path, side, line}). <extend> (Shift): the
 *  draft picked last now runs from where its pick started to here, if the diff shows every line
 *  between; else a new pick starts here. */
export function dragStart(state, spot, { extend = false } = {}) {
  const last = draftsOf(state).find((d) => d.key === state.own.active);
  const { path, side, line } = spot;
  if (extend && last && !last.sending && last.anchor.path === path && last.anchor.side === side
    && reach(rowsOf(state, path), side, last.anchor.from, line) === line) {
    return withOwn(state, { drag: { path, side, from: last.anchor.from, to: line, resize: last.key } });
  }
  return withOwn(state, { drag: { path, side, from: line, to: line } });
}

/** The reviewer dragged on to the line number <spot>: the pick ends there, or as near as the
 *  lines of its side go without a gap. A line of another file or side changes nothing. */
export function dragOver(state, spot) {
  const { drag } = state.own;
  if (!drag || drag.path !== spot.path || drag.side !== spot.side || drag.to === spot.line) return state;
  const to = reach(rowsOf(state, drag.path), drag.side, drag.from, spot.line);
  return to === drag.to ? state : withOwn(state, { drag: { ...drag, to } });
}

/** The reviewer let go: the lines picked get their draft, or the one they had. Drafts with no
 *  text elsewhere are dropped. */
export function dragEnd(state) {
  const { drag } = state.own;
  if (!drag) return state;
  const done = withOwn(state, { drag: null });
  const { path, side, from, resize } = drag;
  const [start, end] = [Math.min(from, drag.to), Math.max(from, drag.to)];
  const code = codeOn(rowsOf(state, path), side, start, end);
  if (code === null) return done; // the diff changed under the pick
  const { id: review } = state.server.review;
  const { view = "", versions } = state.server.changeset;
  const key = JSON.stringify([review, path, side, start, end, code]);
  const anchor = { review, path, side, start, end, from, code, version: versions?.[path]?.[side] ?? null, view };
  // A range made longer or shorter takes its text along, unless the new range has its own draft
  const moved = resize && !Object.hasOwn(done.own.boxes, key);
  const text = boxOf(done, moved ? resize : key).text;
  let next = moved ? dropBox(done, resize) : done;
  for (const d of draftsOf(next)) if (d.key !== key && !d.text.trim()) next = cancelDraft(next, d.key);
  // Comments hidden in the diff come back: sent, this one would go out of sight
  return showComments(withOwn(withBox(next, key, { anchor, text, tab: "write", closed: false }), { active: key }));
}

/** The reviewer typed in the box <key>: a draft's, a thread's reply box (replyKey), or the
 *  general thread's (generalKey). */
export const typeIn = (state, key, text) => withBox(state, key, { text, error: "" });
export const showBoxTab = (state, key, tab) => withBox(state, key, { tab });
export const boxSending = (state, key) => withBox(state, key, { sending: true, error: "" });
/** The API took what the box <key> holds. The box stays until a poll has the comment, but it is
 *  not kept any more: a reload before that must not bring it back, to be sent twice. */
export const boxTaken = (state, key) => withBox(state, key, { taken: true });
export const boxFailed = (state, key, error) => withBox(state, key, { sending: false, error });
