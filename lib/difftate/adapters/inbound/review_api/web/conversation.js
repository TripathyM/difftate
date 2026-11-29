// The browser view's Conversation tab: the timeline of threads. DOM-free: draw_conversation.js draws it.

import { generalKey, replyKey } from "./drafts.js";
import { threadTarget } from "./scroll.js";
import { vimOn } from "./settings.js";
import { needsYouOn } from "./state.js";
import { needsYou } from "./tabs.js";
import { boxModel, heldHint, threadCard, whereText } from "./threads.js";

const opened = (t) => t.comments[0]?.time ?? "";

// What a card on the timeline says of where its thread is, and where its link goes
function where(thread, files) {
  return { text: whereText(thread.anchor), target: thread.anchor ? threadTarget(files, thread) : null };
}

// A thread whose lines the diff shows needs no copy of their code: its link goes to them
function card(thread, state, files) {
  const at = where(thread, files);
  const linesInDiff = at.target !== null && at.target.row !== null;
  return threadCard(thread, state, { placed: linesInDiff, where: at });
}

// Whether the Needs-you filter leaves <thread> in sight: it needs the reviewer; or they wrote in
// its reply box, which mustn't go from under them, even emptied to write again; or the Vim keys
// went to it, and act on it
const staysUnderFilter = (state, thread) => needsYou(thread) || Object.hasOwn(state.own.boxes, replyKey(thread.id))
  || (vimOn(state) && state.own.vim.focus === thread.id);

// What the tab says of the filter while it is on, with how many threads it hides
function filterNoteFor(hidden) {
  const count = hidden ? `: ${hidden} ${hidden === 1 ? "is" : "are"} hidden` : "";
  return `Showing only the threads that need you${count}.`;
}

/** The tab's model from the page <state>, which has a poll's answers, and the <files> of the
 *  Files changed tab (files_changed.js): {kind: "conversation", threads (the cards, threads.js,
 *  of every thread, or of those the Needs-you filter leaves, the one opened first at the top;
 *  where: {text, target (scroll.js) | null}), filterNote (what to say while the filter is on, else
 *  ""), empty (what to say without a card), general (the box for a general thread: boxModel plus
 *  {title, hint})}. */
export function conversation(state, files) {
  const all = state.server.threads;
  const filtering = needsYouOn(state);
  const shown = filtering ? all.filter((t) => staysUnderFilter(state, t)) : all;
  const threads = [...shown].sort((a, b) => opened(a).localeCompare(opened(b)))
    .map((t) => card(t, state, files));
  const general = {
    ...boxModel(state, generalKey(state.server.review.id), "general"),
    title: "Comment on the whole changeset", hint: heldHint(state),
  };
  const empty = threads.length ? "" : filtering && all.length ? "No thread needs you." : "No threads yet.";
  return { kind: "conversation", threads, filterNote: filtering ? filterNoteFor(all.length - threads.length) : "", empty, general };
}
