// The browser view's Conversation tab: the timeline of threads. DOM-free: draw_conversation.js draws it.

import { claimWhere } from "./claims.js";
import { generalKey } from "./drafts.js";
import { heldByReviewer } from "./long_threads.js";
import { threadTarget } from "./scroll.js";
import { needsYouOn } from "./state.js";
import { needsYou } from "./tabs.js";
import { boxModel, heldHint, threadCard, whereText } from "./threads.js";

const STATUSES = [["open", "Open"], ["resolved", "Resolved"], ["dismissed", "Dismissed"]];

const opened = (t) => t.comments[0]?.time ?? "";

// What a card on the timeline says of where its thread is, and where its link goes: a claim
// thread's to its claim in the Desk check tab
function where(state, thread, files) {
  if (thread.acAnchor) return claimWhere(state, thread);
  return { text: whereText(thread.anchor), target: thread.anchor ? threadTarget(files, thread) : null };
}

// A thread whose lines the diff shows needs no copy of their code: its link goes to them
function card(thread, state, files) {
  const at = where(state, thread, files);
  const linesInDiff = Boolean(thread.anchor) && at.target !== null && at.target.row !== null;
  return threadCard(thread, state, { placed: linesInDiff, where: at });
}

// Whether the Needs-you filter leaves <thread> in sight: it needs the reviewer; or they wrote in
// its reply box, which mustn't go from under them, even emptied to write again; or the Vim keys
// went to it, and act on it
const staysUnderFilter = (state, thread) => needsYou(thread) || heldByReviewer(state, thread);

// What the tab says of the filter while it is on, with how many threads it hides
function filterNoteFor(hidden) {
  const count = hidden ? `: ${hidden} ${hidden === 1 ? "is" : "are"} hidden` : "";
  return `Showing only the threads that need you${count}.`;
}

// <threads> under a heading for each thread status that has one, with its count, as cards
function grouped(threads, toCard) {
  return STATUSES.map(([status, name]) => ({ status, name, members: threads.filter((t) => t.status === status) }))
    .filter((g) => g.members.length)
    .map((g) => ({ status: g.status, label: `${g.name} (${g.members.length})`, threads: g.members.map(toCard) }));
}

/** The tab's model from the page <state>, which has a poll's answers, and the <files> of the
 *  Files changed tab (files_changed.js): {kind: "conversation", groups ([{status, label ("Open (3)"),
 *  threads}], by thread status: open, resolved, dismissed; one with no thread left out), onlyFile
 *  ({path, text} while the tab shows one file's threads, else null), threads (the groups' cards, flat, in
 *  the groups' order; each card, threads.js's, is of a thread the Needs-you filter and the one file leave, the one opened first at the top of its group;
 *  where: {text, target (scroll.js) | null}), filterNote (what to say while the filter is on, else
 *  ""), empty (what to say without a card), general (the box for a general thread: boxModel plus
 *  {title, hint})}. */
export function conversation(state, files) {
  const all = state.server.threads;
  const filtering = needsYouOn(state);
  const file = state.own.onlyFile;
  const ofFile = file === null ? all : all.filter((t) => t.anchor?.file === file);
  const shown = filtering ? ofFile.filter((t) => staysUnderFilter(state, t)) : ofFile;
  const groups = grouped([...shown].sort((a, b) => opened(a).localeCompare(opened(b))), (t) => card(t, state, files));
  const threads = groups.flatMap((g) => g.threads);
  const general = {
    ...boxModel(state, generalKey(state.server.review.id), "general"),
    title: "Comment on the whole changeset", hint: heldHint(state),
  };
  const empty = threads.length ? "" : filtering && ofFile.length ? "No thread needs you."
    : file !== null ? `No threads in ${file}.` : "No threads yet.";
  return {
    kind: "conversation", groups, threads, onlyFile: file === null ? null : { path: file, text: `only ${file}` },
    filterNote: filtering ? filterNoteFor(ofFile.length - threads.length) : "", empty, general,
  };
}
