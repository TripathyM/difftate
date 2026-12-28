// The browser view's page state. server: the last good answers of a poll. own: what is the reviewer's,
// which a poll keeps, so that a poll never throws it away. DOM-free: each function gives a new
// state.

import { firstTab } from "./tabs.js";
import { seenClosed, seenKey } from "./unread.js";

// What the Vim keys have under way (vim.js). cursor: the line it is on (cursor.js, a spot; with
// only a file where one shows no line), visual: the line a selection started on, focus: the
// thread last gone to (by the Vim keys, or Next and Previous in Files changed, which work without them), pending: the presses of a longer key, leftBox: the comment box Esc just left,
// said: what a key has to tell, picker: the list to pick from (picker.js), help: all keys show
export const NO_VIM = { cursor: null, visual: null, focus: null, pending: [], leftBox: null, said: "", picker: null, help: false };

// problem: why the last poll failed; refused: why the last change was refused ("" for neither)
// closedError: the reason the reviewer last closed the error toast of, which the polls don't say
// again. refusedOn: the tab shown when the refusal came, the one its toast is on
// address: the tab the page's address names, or null. tab: null until the first answers choose it
// (tabs.js), and why: what the page says of why they did (an info toast, toasts.js)
// kept: the settings the reviewer chose before (settings.js). systemDark: the system's theme
// submitting: the ids of the threads being submitted alone, until the poll after it
// acting: the ids of the threads being resolved, dismissed or reopened, until that is read
// places: where the Conversation tab's cards are (conversation.js's arrange), null off the tab
// bars: how far each long thread's bar reaches on the tab shown (long_threads.js's keepShown)
// seen: for each thread seen, what of it was (unread.js)
export const initialState = (address = null, kept = {}) => ({ server: null, problem: "", closedError: "", refused: "", refusedOn: null, own: { address, tab: null, why: "", notice: "", submitOpen: false, askLive: false, askDiscard: null, result: "", importing: false, hideComments: false, folds: {}, selected: null, pathPopover: null, filter: "", onlyFile: null, sort: "order", boxes: {}, active: null, drag: null, opened: {}, errors: {}, submitting: [], acting: [], places: null, bars: null, dismissed: [], hideTree: false, seen: {}, vim: NO_VIM, settings: { layout: "unified", theme: null, needsYou: "off", vim: "on", vimNotice: null, keys: {}, ...kept }, systemDark: false } });

export const withOwn = (state, changes) => ({ ...state, own: { ...state.own, ...changes } });
export const withVim = (state, changes) => withOwn(state, { vim: { ...state.own.vim, ...changes } });

// A fold the reviewer chose holds until the file's viewed mark changes: then the file follows the
// mark again (folded when viewed), whoever changed it
function foldsAfter(folds, before, now) {
  return Object.fromEntries(Object.entries(folds).filter(([path]) => before.includes(path) === now.includes(path)));
}

// Another view numbers its lines otherwise: a pick under way ends, no draft is the one to make
// longer, and a draft with nothing written goes. A written one stays, with the lines and the view
// it was started on
const otherView = (state) => withOwn(state, {
  drag: null, active: null, pathPopover: null, vim: { ...state.own.vim, cursor: null, visual: null },
  boxes: Object.fromEntries(Object.entries(state.own.boxes).filter(([, box]) => !box.anchor || box.sending || box.text.trim())),
});

// What to tell the reviewer when the answers are of another review than the ones shown: its
// branch and base, and its mode, which may not be the one they were writing in
function otherReviewNotice({ review, mode }, left) {
  const asBefore = mode.mode === left.mode.mode ? ", as the last one was" : "";
  return `Now showing ${review.branch} → ${review.base}, another review. It is ${mode.mode}${asBefore}.`;
}

/** The state with a poll's <answers> (poll.js): <state> itself when they say nothing new. */
export function polled(state, answers) {
  if (!state.problem && JSON.stringify(answers) === JSON.stringify(state.server)) return state;
  // The first answers choose the tab; after them only the reviewer changes it
  const chosen = state.own.tab ? {} : firstTab(state.own.address, answers.threads, answers.claims);
  // A live review has no Submit review panel: it doesn't come back open with batched
  const closed = answers.mode.mode === "batched" ? {} : { submitOpen: false };
  // With nothing held, as in a live review, there is no change to live left to ask about
  const asked = answers.mode.held.length ? {} : { askLive: false };
  const before = state.server?.review.id === answers.review.id ? state.server.threads : [];
  const seen = seenClosed(state.own.seen, answers.review.id, answers.threads, before);
  const polledNow = withOwn({ ...state, server: answers, problem: "", closedError: "" }, { ...chosen, ...closed, ...asked, seen });
  const next = state.server && state.server.changeset.view !== answers.changeset.view ? otherView(polledNow) : polledNow;
  // Another review (a checkout, another base): its files are others, so what was folded, selected
  // or being picked is gone, and the page says it changed. Drafts stay: each names its review
  if (state.server && state.server.review.id !== answers.review.id) {
    return withOwn({ ...next, refused: "", refusedOn: null }, { why: "", notice: otherReviewNotice(answers, state.server), result: "", submitOpen: false, askLive: false, askDiscard: null, folds: {}, selected: null, onlyFile: null, pathPopover: null, active: null, drag: null, vim: NO_VIM });
  }
  return withOwn(next, { folds: foldsAfter(next.own.folds, state.server?.viewed ?? [], answers.viewed) });
}

/** A poll failed: the last good answers stay, with <problem> saying why. */
export const pollFailed = (state, problem) => (problem === state.problem ? state
  : { ...state, problem, closedError: problem === state.closedError ? problem : "" });

// The state with what the API answered a change with, among a poll's answers. It is no poll: why
// the polls fail stays, until one answers
const answered = (state, changes) => ({
  ...polled(state, { ...state.server, ...changes }), problem: state.problem, closedError: state.closedError,
});

/** The state once the API answered a change of <path>'s viewed mark with the viewed <files>. */
export const viewedAnswered = (state, files) => answered(state, { viewed: files });

/** change(state) when the page still shows <review>, else <state>: an answer about a review the
 *  page has left says nothing of the one it shows. */
export const onReview = (state, review, change) => (state.server.review.id === review ? change(state) : state);

// <thread> with the status the API answered a change with. A closed thread has no thread state
// and lists no held comment; a reopened one's state is the next poll's to say
const withStatus = (thread, status, statusBy) => ({
  ...thread, status, statusBy,
  ...(status === "open" ? { state: "open" }
    : { state: null, held: false, comments: thread.comments.map((c) => (c.held ? { ...c, held: false } : c)) }),
});

/** The state once the API answered a change of a thread's status with {id, status, statusBy}. */
export const statusAnswered = (state, { id, status, statusBy }) => answered(state, {
  threads: state.server.threads.map((t) => (t.id === id ? withStatus(t, status, statusBy) : t)),
});

/** The state once the API answered a change of the review mode with {mode, held}. */
export const modeAnswered = (state, { mode, held }) => answered(state, { mode: { mode, held } });

/** The state once the API answered a mark of Done, or its undo, with what GET /api/done gives. */
export const doneAnswered = (state, done) => answered(state, { done });

/** The state once the API answered a choice of coding agent, with what GET /api/agent gives. */
export const agentAnswered = (state, agent) => answered(state, { agent });

/** A change was refused, for <why>. With "", one was taken: the refusal in sight goes. One on the
 *  other tab, which the reviewer may not have read, stays until closed. */
export function refused(state, why) {
  if (!why && state.refusedOn !== state.own.tab) return state;
  const on = why ? state.own.tab : null;
  return why === state.refused && on === state.refusedOn ? state : { ...state, refused: why, refusedOn: on };
}

export const showTab = (state, tab) => (tab === state.own.tab ? state : withOwn(state, { tab, why: "", notice: "", pathPopover: null }));
/** The reviewer closed the toast <id> (toasts.js), or its time was up. */
export function closeToast(state, id) {
  if (id !== "refused" && id !== "problem") return withOwn(state, { [id]: "" });
  // An error is closed by its reason (state.refused, state.problem): a refusal and why the polls
  // fail may be one, said in one toast. Another refusal's close says nothing of the polls'
  const why = state[id];
  const cleared = state.refused === why ? { refused: "", refusedOn: null } : {};
  const closedError = state.problem && state.problem !== why ? state.closedError : why;
  return { ...state, ...cleared, closedError };
}
/** What to tell the reviewer their last change did ("" for nothing). */
export const noted = (state, notice) => (notice === state.own.notice ? state : withOwn(state, { notice }));
/** What Share or Import did ("" for nothing): it stays until closed, as it is to be read. */
export const tellResult = (state, result) => (result === state.own.result ? state : withOwn(state, { result }));
/** A shared file is being imported: another one waits. */
export const importStarted = (state) => withOwn(state, { importing: true });
export const importEnded = (state) => withOwn(state, { importing: false });
/** Ask the reviewer whether a change to live may send what is held. */
export const askLive = (state) => withOwn(state, { askLive: true });
/** Ask it no longer: the reviewer answered, as with Cancel, or there is nothing left to ask. */
export const closeAskLive = (state) => (state.own.askLive ? withOwn(state, { askLive: false }) : state);
/** Ask the reviewer whether to throw away what the draft <key> holds. */
export const askDiscard = (state, key) => withOwn(state, { askDiscard: key });
/** Ask it no longer: the reviewer answered. */
export const closeAskDiscard = (state) => (state.own.askDiscard ? withOwn(state, { askDiscard: null }) : state);
/** A dialog is over the page, which takes its own keys: no key of the page's or the Vim keys'
 *  acts behind it. */
export const dialogOpen = ({ own }) => Boolean(own.vim.picker || own.vim.help || own.askLive || own.askDiscard);
/** Something of the page's is over it, a dialog or the Submit review panel: what is under it
 *  isn't being read. */
export const pageCovered = (state) => dialogOpen(state) || state.own.submitOpen;
/** Open the Submit review panel, or close it. */
export const openSubmit = (state, submitOpen) => (submitOpen === state.own.submitOpen ? state : withOwn(state, { submitOpen }));
export const setSetting = (state, name, value) => (value === state.own.settings[name]
  ? state : withOwn(state, { settings: { ...state.own.settings, [name]: value } }));
export const needsYouOn = ({ own }) => own.settings.needsYou === "on";
/** The reviewer pressed the Conversation tab's "needs you" label: on that tab the Needs-you filter
 *  goes on, or off; from the other one it brings the tab, filtered. The thread the Vim keys went
 *  to before is left behind, so the filter starts with only what it takes. */
export function pressNeedsYou(state) {
  const on = state.own.tab !== "conversation" || !needsYouOn(state);
  return setSetting(showTab(withVim(state, { focus: null }), "conversation"), "needsYou", on ? "on" : "off");
}
/** The reviewer chose the threads of <path>: the Conversation tab shows, with only that file's threads. */
export const onlyFile = (state, path) => showTab(withOwn(state, { onlyFile: path }), "conversation");
/** The reviewer cleared that choice: every thread shows again. */
export const clearOnlyFile = (state) => (state.own.onlyFile === null ? state : withOwn(state, { onlyFile: null }));
/** Show the diff as <layout>: "unified" or "split". */
export const setLayout = (state, layout) => setSetting(state, "layout", layout);
/** The system's theme is dark, or not. */
export const systemTheme = (state, systemDark) => (systemDark === state.own.systemDark ? state : withOwn(state, { systemDark }));
/** The reviewer has seen the thread <id> of the review shown as far as its comment <comment>. */
export const sawComment = (state, id, comment) => withOwn(state, { seen: { ...state.own.seen, [seenKey(state.server.review.id, id)]: { comment } } });
/** The reviewer dismissed the warning <id>: it doesn't come back while this page is open. */
export const dismissWarning = (state, id) => withOwn(state, { dismissed: [...state.own.dismissed, id] });
/** Hide the comments in the diff, or show them again. Only Files changed has a diff. */
export const toggleComments = (state) => (state.own.tab !== "files" ? state : withOwn(state, { hideComments: !state.own.hideComments }));
/** Show the comments in the diff, if the reviewer hid them. */
export const showComments = (state) => (state.own.hideComments ? withOwn(state, { hideComments: false }) : state);
/** Hide the file tree beside the diff, or show it again. */
export const toggleTree = (state) => withOwn(state, { hideTree: !state.own.hideTree });
export const filterFiles = (state, filter) => withOwn(state, { filter });
/** Sort the files by <sort>: "order" (Reading order) or "folder". Without a review path there is
 *  nothing to choose, so a path written later is followed. */
export const sortTree = (state, sort) => (sort === state.own.sort || !state.server?.reviewPath ? state : withOwn(state, { sort }));
/** Open the popover with what the review path says of <file>, or close it when it is the one
 *  open. <fileAtTop>: the file at the top of the screen as it opens. */
export const togglePathPopover = (state, file, fileAtTop) => withOwn(state, { pathPopover: state.own.pathPopover?.file === file ? null : { file, fileAtTop } });
export const closePathPopover = (state) => (state.own.pathPopover ? withOwn(state, { pathPopover: null }) : state);
/** The window scrolled: <fileAtTop> is the file at its top now, and <lineShown> whether the line
 *  of the open popover's file is still in it. The popover closes with that line out of sight, or
 *  with another file at the top than its own and the one there as it opened. */
export function scrolledTo(state, fileAtTop, lineShown) {
  const open = state.own.pathPopover;
  if (!open || (lineShown && (fileAtTop === open.fileAtTop || fileAtTop === open.file))) return state;
  return closePathPopover(state);
}

export const foldFile = (state, path, folded) => withOwn(state, { folds: { ...state.own.folds, [path]: folded } });

/** Whether every one of <paths> is folded. */
export const allFolded = (state, paths) => paths.every((path) => isFolded(state, path));

/** Collapse all, or with every one of <paths> folded already, Expand all: each file's fold is the
 *  reviewer's then, so a viewed file stays open after Expand all until its mark changes. */
export const toggleFoldAll = (state, paths) => {
  const folded = !allFolded(state, paths);
  return withOwn(state, { folds: { ...state.own.folds, ...Object.fromEntries(paths.map((path) => [path, folded])) } });
};

/** The reviewer picked <path> in the file tree: it is selected, and open to read. */
export const selectFile = (state, path) => withOwn(foldFile(state, path, false), { selected: path });

/** The reviewer followed the link of the thread <id> to <path>: Files changed shows, with the
 *  file open and the thread unfolded. */
export function followThread(state, id, path) {
  const shown = showComments(selectFile(showTab(state, "files"), path));
  const closed = state.server.threads.some((t) => t.id === id && t.status !== "open");
  return closed ? setOpen(shown, id, true) : shown;
}

/** The reviewer followed a claim's code to <path>: Files changed shows, with the file open and its
 *  comments shown, as the claim's target (scroll.js's codeTarget) counts the rows. */
export const followCode = (state, path) => showComments(selectFile(showTab(state, "files"), path));

export const isFolded = (state, path) => (Object.hasOwn(state.own.folds, path) // a file may be named "constructor"
  ? state.own.folds[path] : state.server?.viewed.includes(path) ?? false);

export const without = (all, key) => Object.fromEntries(Object.entries(all).filter(([k]) => k !== key));

/** Unfold, or fold again, what <id> names: a resolved or dismissed thread, or a note's details. */
export const setOpen = (state, id, open) => withOwn(state, { opened: open ? { ...state.own.opened, [id]: true } : without(state.own.opened, id) });
export const isOpen = (state, id) => Object.hasOwn(state.own.opened, id);

/** The API refused a change of the thread <id>'s status. */
export const threadRefused = (state, id, why) => withOwn(state, { errors: { ...state.own.errors, [id]: why } });
// <ids> with <id> among them (<among>), or not
const having = (ids, id, among) => [...ids.filter((other) => other !== id), ...(among ? [id] : [])];
/** The thread <id> is being submitted alone (<sending>), or that is over. */
export const threadSubmitting = (state, id, sending) => withOwn(state, { submitting: having(state.own.submitting, id, sending) });
/** The reviewer is changing the thread <id>'s status (<on>), or that is over. */
export const threadActing = (state, id, on) => withOwn(state, { acting: having(state.own.acting, id, on) });
/** It took one: the thread folds, or not, as its new status says. */
export const threadTaken = (state, id) => setOpen(withOwn(state, { errors: without(state.own.errors, id) }), id, false);
