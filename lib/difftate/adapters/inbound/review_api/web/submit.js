// The browser view's review mode (GLOSSARY.md: live or batched) and Submit review.
// DOM-free: draw_header.js draws it.

import { claimWhere } from "./claims.js";
import { summaryKey } from "./drafts.js";
import { boxModel, whereText } from "./threads.js";

/** "1 held thread", "3 held threads": threads with a held comment */
export const heldThreads = (n) => `${n} held thread${n === 1 ? "" : "s"}`;

const MODES = [
  { mode: "live", text: "Live", title: "Each comment goes to the coding agent as you write it. Switching to Live sends held comments to the coding agent, after asking you." },
  { mode: "batched", text: "Batched", title: "Comments are held until you submit the review." },
];

/** The two review modes, the review's current one marked: [{mode, text, current, title}]. */
export const reviewModes = (state) => MODES.map((m) => ({ ...m, current: m.mode === state.server.mode.mode }));

// What of a thread waits for the submit: the comments the API marks held
const heldComments = ({ comments }) => comments.filter((c) => c.held).map((c) => c.body);

// The panel: the held threads and the summary
function panel(state) {
  const { mode, review } = state.server;
  return {
    held: heldNow(state), none: mode.held.length ? "" : "No comment is held.",
    box: {
      ...boxModel(state, summaryKey(review.id), "summary"),
      title: "Summary (optional)", hint: "A summary is posted as a general thread, then all that is held is submitted.",
    },
  };
}

// The threads with a held comment, in GET /api/mode's order (the oldest first), each with what is held
const heldNow = (state) => state.server.mode.held.map((id) => state.server.threads.find((t) => t.id === id)).filter(Boolean)
  .map((t) => ({ id: t.id, where: t.acAnchor ? claimWhere(state, t).text : whereText(t.anchor), comments: heldComments(t) }));

/** What the page asks before a change to live sends what is held, or null: {text, yes, no}. */
export function liveConfirm(state) {
  if (!state.own.askLive) return null;
  // Each thread /api/mode names has at least one comment that waits, read here yet or not
  const read = heldNow(state).reduce((sum, t) => sum + t.comments.length, 0);
  const n = Math.max(read, state.server.mode.held.length);
  return { text: `Send ${n} held comment${n === 1 ? "" : "s"} to the agent now?`, yes: "Send and go live", no: "Cancel" };
}

const LIVE_OFF = "Live: comments go to the coding agent as you write them, so there is nothing to submit.";

/** The Submit review button, which stays in a live review, turned off, so that the header doesn't
 *  move: {text, count (of held threads), off (why it can't be pressed, or ""), panel: null while
 *  it is closed, else {held: [{id, where, comments: [text]}], none (what to say with nothing
 *  held), box: the summary's (boxModel plus {title, hint})}}. */
export function submitReviewControl(state) {
  const { mode, held } = state.server.mode;
  const off = mode === "batched" ? "" : LIVE_OFF;
  return { text: "Submit review", count: held.length, off, panel: !off && state.own.submitOpen ? panel(state) : null };
}
