// Which comments of a long thread the browser view hides behind a bar (#304). DOM-free:
// threads.js puts the result in the thread's card, and draw_threads.js draws the bar.

import { replyKey } from "./drafts.js";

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
  const to = held >= 0 && held < agent ? held : newest;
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
