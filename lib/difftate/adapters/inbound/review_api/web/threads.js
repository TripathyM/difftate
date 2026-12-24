// What the browser view shows of a thread, and of a comment box. DOM-free: draw_threads.js draws them.

import { boxOf, replyKey } from "./drafts.js";
import { frameText } from "./frames.js";
import { barOf, moreKey } from "./long_threads.js";
import { markdown, spans } from "./markdown.js";
import { isOpen } from "./state.js";
import { needsYou } from "./tabs.js";
import { unreadIn } from "./unread.js";
import { viewLabel } from "./views.js";

// An open thread's state (GLOSSARY.md, Thread state); a state this page doesn't know shows as it
// is. "open" is the page's own, for a thread just reopened until a poll says its state
const STATE = { open: "Open", held: "Pending", waiting: "Waiting", queued: "Queued", working: "Working", replied: "Replied", failed: "Failed" };
const STATUS = { resolved: "Resolved", dismissed: "Dismissed" };
const AUTHOR = { reviewer: "Reviewer", agent: "Coding agent", difftate: "difftate" };
// Two things difftate writes in a run's final note (core/dispatch), which the page rewords under
// a Failed label; any other text shows as it is. The label says "Failed" already, and the
// reviewer may have no terminal: the next step says where to look
const SAYS_FAILED = /^❌ \*\*Failed\*\*/;
const SEE_TERMINAL = " — check the watcher terminal.";

/** Whether <thread> has a comment that waits for the reviewer to submit it: a held thread, or
 *  one a run works on. */
export const isHeld = (thread) => thread.status === "open" && Boolean(thread.held);

/** What a box for a new thread says under it. */
export const heldHint = (state) => (state.server.mode.mode === "batched" ? "Held until you submit the review." : "");

/** "line 2", "lines 5–7", with "(old side)" for lines of the old version. */
export const linesText = (side, start, end) => `${start === end ? `line ${start}` : `lines ${start}–${end}`}${side === "old" ? " (old side)" : ""}`;

/** What a thread on <anchor> says of where it is. */
export const whereText = (anchor) => (anchor
  ? `${anchor.file}, ${linesText(anchor.side, anchor.startLine, anchor.endLine)}` : "On the whole changeset");

/** The box <key> of the page <state> (drafts.js): {key, kind: "draft"|"reply"|"general"|"summary", text,
 *  tab: "write"|"preview", preview (the Markdown's blocks on that tab, else null), sending, error,
 *  send (what its button reads, which ⌘/Ctrl+Enter presses), start (what its second button reads,
 *  which switches the review to batched and holds the comment, or null), cancels (it has a Cancel
 *  button)}. */
export function boxModel(state, key, kind) {
  const { text, tab, sending, error } = boxOf(state, key);
  const sends = kind === "summary" ? { send: "Submit review", start: null } : buttons(state);
  return { key, kind, text, tab, preview: tab === "preview" ? markdown(text) : null, sending, error, ...sends, cancels: kind === "draft" };
}

// A batched review holds every comment, so it has no way to send one now
const buttons = (state) => (state.server.mode.mode === "batched"
  ? { send: "Add review comment", start: null } : { send: "Comment", start: "Start a review" });

/** A thread's labels, [{text, tone}]: where it stands in the loop while open, else its status
 *  and who closed it, then whether its lines are elsewhere. */
export function labels(t) {
  const standing = t.status === "open"
    ? { text: STATE[t.state ?? "waiting"] ?? t.state, tone: t.state ?? "waiting" }
    : { text: `${STATUS[t.status] ?? t.status}${t.statusBy ? ` by ${t.statusBy}` : ""}`, tone: t.status };
  // A held thread says so where it stands; one a run works on says both
  return [standing,
    ...(isHeld(t) && t.state !== "held" ? [{ text: STATE.held, tone: "held" }] : []),
    ...(t.outdated ? [{ text: "Outdated", tone: "outdated" }] : []),
    ...(!t.outdated && t.inView === false ? [{ text: "Not in this view", tone: "elsewhere" }] : [])];
}

// A comment or a reply, or a note of difftate's: a quiet event, its first line shown
function comment(state, c, failed) {
  if (c.author === "difftate") {
    let [first, ...rest] = c.body.trim().split("\n");
    let more = rest.join("\n");
    if (failed) [first, more] = [first.replace(SAYS_FAILED, "Run ended"), more.replace(SEE_TERMINAL, ".")];
    return { id: c.id, kind: "note", time: c.time, line: spans(first), more: markdown(more), open: isOpen(state, c.id) };
  }
  // A name always comes after its role: a name alone could pose as the other role
  return {
    id: c.id, kind: "comment", time: c.time, agent: c.author === "agent",
    who: c.by ? `${c.author} ${c.by}` : AUTHOR[c.author] ?? c.author, body: markdown(c.body),
    // A reply from outside a run (ADR 0006): nothing else says why it is there, in a batched review above all
    ...(c.via === "session" && { from: "from your agent session" }),
    ...(c.held && { held: STATE.held }),
  };
}

// What a Failed thread says to do. A new comment sends it again (the viewer guide, 3.1); a
// browser may be all the reviewer has, so the run log is named as a file
function nextStep(state) {
  const { send } = buttons(state);
  const sent = state.server.mode.mode === "batched"
    ? ", then Submit review: that sends it to the coding agent in a new run."
    : ": it goes to the coding agent in a new run.";
  return `No reply came. To try again, write a comment below and press ${send}${sent} `
    + "What happened is in the watcher’s log: the file “log” in the difftate folder (usually ~/.difftate/log).";
}

// What an Outdated claim thread shows: the copy of the claim and proof as the reviewer saw them
function claimSeen({ commit, title, source, result, proof }) {
  return { text: "Asked about, as it was then:", code: [`Title: ${title}`, ...(source ? [`Source: ${source}`] : []),
    `Result: ${result}; verified at ${commit}`, ...(proof ? [`Proof: ${proof.verdict}: ${proof.text}`] : [])].join("\n") };
}

// What a card away from its lines says of them, with the code the thread was written on (it may
// be a blank line's ""). Never the code there now. An Outdated claim thread: the copy of its claim
function written(t) {
  if (t.acAnchor) return t.outdated ? claimSeen(t.acAnchor) : null;
  const a = t.anchor;
  if (typeof a?.code !== "string") return null;
  const why = t.outdated ? "" : t.inView === false ? "Its code isn't in this view. " : "Not among the lines shown. ";
  return { text: `${why}Written on ${linesText(a.side, a.startLine, a.endLine)}:`, code: a.code };
}

// The view that shows a thread whose lines aren't on screen: the one it was written in, when the
// page shows another. Never an outdated one's: no view has its code on its lines
function shownIn(t, state) {
  const view = t.anchor?.view ?? "";
  if (!t.anchor || t.outdated || view === (state.server.changeset.view ?? "")) return null;
  return { view, text: `Show it in ${viewLabel(view)}` };
}

/** The card of <thread> (as the API gives it) in the page <state>. <placed>: it sits under its
 *  lines. <where>: what its head says of where it is, when nothing around it does. {id, where,
 *  needsYou, picture (it has a marked picture: GET /api/threads/<id>/picture), frame (on a video, the
 *  frame time or range it asks about: "Frame 0:03.25"; "" for none), tone, labels: [{text, tone}], nextStep (what a Failed thread says to do, else ""), folds (it is resolved or dismissed), folded, gist,
 *  written: {text, code} | null, elsewhere (the view that shows it, when it is away from its
 *  lines: {view, text}, else null), comments (those shown: a long thread's middle ones are not,
 *  while its bar is shut), more (a long thread's bar, long_threads.js: {at (how many comments
 *  come before it), count (how many it hides), open, key (what the page's opened folds name it
 *  by)}, else null), reply: boxModel | null, actions: [{status, text}],
 *  submit (what submits this thread alone, while it has a held comment: {text, off (it is being sent)}, else null), error, and focused on the one last gone to (the Vim keys, Next and Previous)}. A comment is {id, kind: "comment", time, agent, who, title (the
 *  role behind a reviewer name, else ""), body (Markdown blocks), held (its
 *  label, only on one that waits for a submit), from (where it is from, only on a reply by an agent
 *  session)}; a note
 *  {id, kind: "note", time, line (spans), more (blocks), open}. An unread thread's card also has
 *  unread: the id of the comment the reviewer hasn't seen (unread.js). */
export function threadCard(thread, state, { placed, where = null }) {
  const open = thread.status === "open";
  const failed = open && thread.state === "failed";
  const unread = unreadIn(state)(thread);
  const hidden = barOf(state, thread);
  const more = hidden && { at: hidden.from, count: hidden.count, open: isOpen(state, moreKey(thread.id)), key: moreKey(thread.id) };
  const comments = thread.comments.map((c) => comment(state, c, failed));
  return {
    ...(state.own.vim.focus === thread.id && { focused: true }),
    ...(unread && { unread }),
    id: thread.id, where, needsYou: needsYou(thread), tone: labels(thread)[0].tone, labels: labels(thread),
    folds: !open, folded: !open && !isOpen(state, thread.id), gist: (thread.comments[0]?.body ?? "").split("\n")[0],
    written: placed ? null : written(thread),
    picture: Boolean(thread.acAnchor?.picture),
    frame: thread.acAnchor?.frame ? frameText(thread.acAnchor.frame) : "",
    elsewhere: placed ? null : shownIn(thread, state),
    comments: more && !more.open ? comments.filter((_, i) => i < hidden.from || i >= hidden.to) : comments,
    more,
    nextStep: failed ? nextStep(state) : "",
    reply: open ? boxModel(state, replyKey(thread.id), "reply") : null,
    copy: "Copy for agent",
    actions: open ? [{ status: "resolved", text: "Resolve" }, { status: "dismissed", text: "Dismiss" }] : [{ status: "open", text: "Reopen" }],
    submit: isHeld(thread) ? { text: "Submit this thread", off: state.own.submitting.includes(thread.id) } : null,
    error: state.own.errors[thread.id] ?? "",
  };
}
