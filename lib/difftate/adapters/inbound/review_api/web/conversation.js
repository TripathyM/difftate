// The browser view's Conversation tab: the timeline of threads. DOM-free: draw_conversation.js draws it.

import { claimWhere } from "./claims.js";
import { generalKey } from "./drafts.js";
import { heldByReviewer } from "./long_threads.js";
import { threadTarget } from "./scroll.js";
import { needsYouOn, withOwn } from "./state.js";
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

// The threads of the one file the tab is on, or every thread
function ofOneFile(state) {
  const { threads } = state.server;
  const file = state.own.onlyFile;
  return file === null ? threads : threads.filter((t) => t.anchor?.file === file);
}

// Where each card of the tab is: {key, cards: [[thread id, the group (a thread status) it was put
// in]]}, in the order they came. A card stays where it was put until the tab is opened again or
// the filter or the one file changes (<key>), whatever becomes of its thread: what the reviewer is
// on mustn't move from under them. One that comes later joins the end of its group
function placesOf(state) {
  const filtering = needsYouOn(state);
  const key = JSON.stringify([state.server.review.id, filtering, state.own.onlyFile]);
  const kept = state.own.places?.key === key ? state.own.places.cards : [];
  const there = new Set(kept.map(([id]) => id));
  const added = ofOneFile(state).filter((t) => !there.has(t.id) && (!filtering || staysUnderFilter(state, t)))
    .sort((a, b) => opened(a).localeCompare(opened(b))).map((t) => [t.id, t.status]);
  return added.length || !kept.length ? { key, cards: [...kept, ...added] } : state.own.places;
}

/** The page <state> with the places of the tab's cards recorded (main.js does so after every
 *  change): none while the tab isn't shown, so that it is grouped anew when it is opened. */
export function arrange(state) {
  const places = state.server && state.own.tab === "conversation" ? placesOf(state) : null;
  return places === state.own.places ? state : withOwn(state, { places });
}

// The cards under a heading for each group that has one. A heading counts the cards whose thread
// has its status now, which one kept from another group says itself
function grouped(places, threads, toCard) {
  const byId = new Map(threads.map((t) => [t.id, t]));
  const cards = places.flatMap(([id, group]) => (byId.has(id) ? [{ thread: byId.get(id), group }] : []));
  return STATUSES.map(([status, name]) => ({
    status, label: `${name} (${cards.filter((c) => c.thread.status === status).length})`,
    threads: cards.filter((c) => c.group === status).map((c) => toCard(c.thread)),
  })).filter((g) => g.threads.length);
}

/** The tab's model from the page <state>, which has a poll's answers, and the <files> of the
 *  Files changed tab (files_changed.js): {kind: "conversation", groups ([{status, label ("Open (3)"),
 *  threads}], by the thread status the card was placed with (arrange): open, resolved, dismissed; one
 *  with no card left out. The label counts the cards with that status now), onlyFile
 *  ({path, text} while the tab shows one file's threads, else null), threads (the groups' cards, flat, in
 *  the groups' order; each card, threads.js's, is of a thread the Needs-you filter and the one file leave, or left when the tab was grouped, the one opened first at the top of its group, a later one at its end;
 *  where: {text, target (scroll.js) | null}), filterNote (what to say while the filter is on, else
 *  ""), empty (what to say without a card), general (the box for a general thread: boxModel plus
 *  {title, hint})}. */
export function conversation(state, files) {
  const filtering = needsYouOn(state);
  const file = state.own.onlyFile;
  const ofFile = ofOneFile(state);
  const groups = grouped(placesOf(state).cards, ofFile, (t) => card(t, state, files));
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
