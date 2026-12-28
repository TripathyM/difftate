// What the browser view shows: the model of the whole page, from the page state. DOM-free: main.js has it
// drawn. It is never blank: until a poll answered, and for a tab it doesn't have, there is still
// something to show.

import { sentBeforeText, waitingText, warningsShown } from "./banners.js";
import { claimsCount, claimsTab } from "./claims.js";
import { conversation } from "./conversation.js";
import { discardConfirm } from "./drafts.js";
import { asShown, filesChanged } from "./files_changed.js";
import { settingsModel } from "./settings.js";
import { needsYouOn } from "./state.js";
import { liveConfirm, reviewModes, submitReviewControl } from "./submit.js";
import { hasClaims, needingYou } from "./tabs.js";
import { toastsOf } from "./toasts.js";
import { unreadIn } from "./unread.js";
import { viewLabel } from "./views.js";
import { vimModel } from "./vim.js";

const counted = (n, what) => `${n} ${what}${n === 1 ? "" : "s"}`;
// What is still going on, which a reviewer sees beside Done: marking it gates nothing
const stillOpen = ({ openThreads, runsInFlight }) => [
  openThreads ? `${counted(openThreads, "thread")} still open` : "",
  runsInFlight ? `${counted(runsInFlight, "run")} still working` : "",
].filter(Boolean).join(" · ");

// Done is a state of the review, not an approval (GLOSSARY.md, Done)
function header(state) {
  const { review, done } = state.server;
  const doneButton = done.done
    ? { text: "Undo Done", mark: false, title: "Put the review back in review" }
    : { text: "Mark as Done", mark: true, title: "Mark the review Done at the commit its branch is at. It gates nothing, and a new commit makes it not done again" };
  return { importItem: importItem(state), branch: review.branch, base: review.base, state: done.done ? "Done" : "In review", done: done.done, doneButton, stillOpen: stillOpen(done), modes: reviewModes(state), submit: submitReviewControl(state) };
}

// The menu's Import: off in a live review, saying why (it never changes the mode itself), and
// while one is under way
function importItem({ server, own }) {
  const why = server.mode.mode === "batched" ? "" : "Import needs a Batched review: change to Batched first.";
  return { off: Boolean(why) || own.importing, why };
}

const title = ({ review, changeset }) => `difftate · ${review.branch}${changeset.view ? ` · ${viewLabel(changeset.view)}` : ""}`;

function tabs(state, shown, files) {
  const { server } = state;
  const waiting = needingYou(server.threads);
  const filtering = needsYouOn(state);
  // With the filter on, the label stays when nothing needs the reviewer: it turns the filter off
  const needs = waiting || filtering ? `${waiting} need${waiting === 1 ? "s" : ""} you` : "";
  // Claims only with a desk-check.md, or while shown: a desk-check.md that goes doesn't take the tab away under the reviewer
  const claims = hasClaims(server.claims) || shown === "desk-check"
    ? [{ id: "desk-check", text: "Desk check", count: claimsCount(server.claims), unread: 0, needs: "", filtering: false }] : [];
  return [
    ...claims,
    { id: "conversation", text: "Conversation", count: server.threads.length, unread: server.threads.filter(unreadIn(state)).length, needs, filtering },
    { id: "files", text: "Files changed", count: files.files.length, unread: 0, needs: "", filtering: false },
  ].map((t) => ({ ...t, current: t.id === shown }));
}

/** {title, settings (settings.js), confirm (submit.js's liveConfirm), discardConfirm
 *  (drafts.js), toasts (toasts.js),
 *  waiting (what the waitingForRun banner says, or ""), sentBefore (what a batched review says while
 *  a run works, or ""), warnings: [{id, text}] (banners.js),
 *  header: null | {branch, base, state, done, doneButton: {text, mark (what it makes done), title},
 *  stillOpen (the open threads and running runs, or ""), modes, submit (submit.js), importItem: {off, why (what keeps Import off, said under it, or "")}}, tab (the one shown, null before
 *  the first answers), tabs: [{id, text, count, current, unread (how many threads are, unread.js),
 *  needs (the label that the tab needs the reviewer, or ""), filtering (that label's filter is
 *  on)}], body: {kind: "loading", text} | the Desk check tab (claims.js) | the Conversation tab | the
 *  Files changed tab (files_changed.js), vim: what the Vim keys show (vim.js)}. */
export function pageModel(state) {
  const { server } = state;
  const settings = settingsModel(state);
  const vim = vimModel(state);
  const toasts = toastsOf(state);
  if (!server) return { toasts, vim, title: "difftate", settings, confirm: null, discardConfirm: null, waiting: "", sentBefore: "", warnings: [], header: null, tab: null, tabs: [], body: { kind: "loading", text: "Loading the review…" } };
  const files = filesChanged(state);
  const { tab } = state.own;
  const body = tab === "conversation" ? conversation(state, files.files) : tab === "desk-check" ? claimsTab(state, files.files) : asShown(files, state);
  return {
    toasts, vim, title: title(server), settings, header: header(state),
    confirm: liveConfirm(state), discardConfirm: discardConfirm(state),
    waiting: waitingText(server.review), sentBefore: sentBeforeText(server.mode.mode, server.done), warnings: warningsShown(server.review, state.own.dismissed),
    tab: body.kind, tabs: tabs(state, body.kind, files), body,
  };
}
