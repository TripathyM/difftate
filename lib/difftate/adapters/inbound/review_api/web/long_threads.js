// Which comments of a long thread the browser view hides behind a bar (#304). DOM-free:
// threads.js puts the result in the thread's card, and draw_threads.js draws the bar.

import { replyKey } from "./drafts.js";
import { withOwn } from "./state.js";

// A thread with more comments than this is long. A note of difftate's (a run's progress) is no comment
const LONG = 3;
// A bar that hides fewer comments than this saves no room worth its line
const WORTH_A_BAR = 2;

/** The comments of <thread> (as the API gives it) that a bar hides: {from, to, count}, the comments
 *  from..to (to not included), of which count are comments (the reviewer's) or replies (the coding
 *  agent's), not notes; or null
 *  for a thread that is not long. What stays is the first comment and everything from the
 *  coding agent's newest reply on (the last comment, if it is later), notes included, or from the
 *  first held comment on, if that reply comes after it: what needs the reviewer, and what
 *  unread.js marks, is there. */
export function hiddenRun(thread) {
  const written = thread.comments.flatMap((c, i) => (c.author === "difftate" ? [] : [i]));
  if (written.length <= LONG) return null;
  const from = written[0] + 1;
  const agent = thread.comments.findLastIndex((c) => c.author === "agent");
  const newest = agent < 0 ? written.at(-1) : agent; // the newest reply is never after the last comment
  // A held comment the reply stands under isn't answered by it: the bar never hides that one
  const held = thread.comments.findIndex((c) => c.held);
  return runTo(thread, from, held >= 0 && held < agent ? held : newest);
}

// The run from..to of <thread>'s comments, or null when a bar over it isn't worth its line
function runTo({ comments }, from, to) {
  const written = comments.flatMap((c, i) => (c.author === "difftate" ? [] : [i]));
  const count = written.filter((i) => i >= from && i < to).length;
  return count < WORTH_A_BAR ? null : { from, to, count };
}

/** What names, among the page's opened folds (state.js), that the reviewer opened the bar of the
 *  thread <id>: not the thread's own id, which is a resolved thread's "Show". */
export const moreKey = (id) => `more:${id}`;

/** Whether the reviewer is at work in <thread> of the page <state>, and what they work on mustn't
 *  go from under them: they wrote in its reply box (even emptied, to write again), or they went
 *  to it, with the Vim keys or with Next and Previous in Files changed (which work without them). */
export const heldByReviewer = (state, thread) => Object.hasOwn(state.own.boxes, replyKey(thread.id))
  || state.own.vim.focus === thread.id;

// What the bars are recorded for: the review and the tab
const barsKey = (state) => JSON.stringify([state.server.review.id, state.own.tab]);

/** hiddenRun() of <thread> as the page <state> shows it: none while the reviewer is at work in
 *  the thread, and it reaches no further than it did since the tab was opened (keepShown). */
export function barOf(state, thread) {
  if (heldByReviewer(state, thread)) return null;
  const run = hiddenRun(thread);
  const bars = state.own.bars;
  if (!run || bars?.key !== barsKey(state) || !Object.hasOwn(bars.ends, thread.id)) return run;
  const end = bars.ends[thread.id];
  if (end === null) return null;
  const at = thread.comments.findIndex((c) => c.id === end);
  return at < 0 || at >= run.to ? run : runTo(thread, run.from, at);
}

/** The page <state> with how far each thread's bar reaches recorded, as it is drawn now
 *  (main.js does so after every change). While the tab is up no bar reaches further, so that a
 *  newer reply hides nothing the reviewer was shown; the tab opened again starts anew. While they
 *  are at work in a thread it has no bar, and what was recorded for it stays, for when they leave. */
export function keepShown(state) {
  if (!state.server) return state;
  const key = barsKey(state);
  const had = state.own.bars?.key === key ? state.own.bars.ends : null;
  const ends = Object.fromEntries(state.server.threads.flatMap((t) => {
    if (heldByReviewer(state, t)) return had && Object.hasOwn(had, t.id) ? [[t.id, had[t.id]]] : [];
    const run = barOf(state, t);
    return [[t.id, run ? t.comments[run.to].id : null]];
  }));
  const same = had && Object.keys(had).length === Object.keys(ends).length
    && Object.entries(ends).every(([id, end]) => had[id] === end);
  return same ? state : withOwn(state, { bars: { key, ends } });
}
