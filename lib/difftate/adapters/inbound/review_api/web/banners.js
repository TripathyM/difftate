// The browser view's banners under the header. DOM-free: draw_header.js draws them.

/** What the banner says while the review waits for a run, or "": another branch is checked out,
 *  and a run holds the watcher on this review. */
export function waitingText({ waitingForRun, checkedOut }) {
  if (!waitingForRun) return "";
  // A commit checked out with no branch of its own to review is named by its full id
  const name = checkedOut?.replace(/^([0-9a-f]{7})[0-9a-f]{33,}$/, "$1");
  return `${name ? `${name} is` : "Another branch is"} checked out: you can go on reading, but this review takes no new thread, viewed mark or Done, and its threads aren't placed in that branch's code. The watcher moves to that branch's review once the run in progress ends.`;
}

/** What the banner says while a run works on a batched review, or "": what it has was sent, live
 *  or by a submit, and the page can't tell which, so it names neither. */
export const sentBeforeText = (mode, { runsInFlight }) => (mode === "batched" && runsInFlight
  ? "The coding agent is working on what was sent before. New comments are held until you submit." : "");

/** The review's warnings to show, [{id, text}]: each id once, but those the reviewer
 *  <dismissed>. */
export function warningsShown({ warnings = [] }, dismissed) {
  const byId = new Map(warnings.map(({ id, text }) => [id, { id, text }]));
  return [...byId.values()].filter((w) => !dismissed.includes(w.id));
}
