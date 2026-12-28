// Share and Import in the browser view's ⋯ menu (GLOSSARY.md, Share and Import; ADR 0013): the
// calls, the file and what the page says. DOM-free: given what actions.js is, and download (saves
// a text as the file <name>).

import { ApiError, problemText } from "./api.js";
import { importEnded, importStarted, noted, onReview, refused, told } from "./state.js";

const counted = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** The name of the shared file of <branch>: what a file name can't have is replaced. */
export const shareName = (branch) => `difftate-review-${branch.replace(/[\\/:*?"<>|\x00-\x1f\x7f]/g, "-")}.json`;

const elsewhere = () => new Error("another branch is checked out now.");

// The API's calls go to the review the folder is on, which a checkout changes: ask which first
async function stillOn(api, review) {
  if ((await api("GET", "/api/review")).id !== review) throw elsewhere();
}

// Why it failed: a call in the page's words, the rest say themselves
const why = (e) => (e instanceof ApiError || e instanceof TypeError ? problemText(e) : e.message);

function leftOutText({ resolved, dismissed, replies, notes }) {
  const left = [[resolved, "resolved thread"], [dismissed, "dismissed thread"], [replies, "reply", "replies"], [notes, "note"]]
    .filter(([n]) => n).map((what) => counted(...what));
  return left.length ? ` Left out: ${left.join(", ")}.` : "";
}

/** Download the review's open threads as a file for another reviewer (use.download), and say
 *  what is in it and what was left out. True when it was downloaded. */
export async function shareReview({ api, state, update, download }) {
  const { id, branch } = state().server.review;
  update((s) => told(noted(s, ""), ""));
  let said;
  let saved = false;
  try {
    await stillOn(api, id);
    const { shared, leftOut } = await api("GET", "/api/share");
    if (shared.branch !== branch) throw elsewhere(); // a checkout between the two calls
    const { threads } = shared;
    if (!threads.length) {
      said = `There are no open threads to share: nothing was downloaded.${leftOutText(leftOut)}`;
    } else {
      const name = shareName(shared.branch);
      download(name, `${JSON.stringify(shared, null, 2)}\n`);
      saved = true;
      const comments = threads.reduce((sum, t) => sum + t.comments.length, 0);
      said = `Shared ${counted(threads.length, "open thread")} (${counted(comments, "comment")}) in ${name}.${leftOutText(leftOut)}`;
    }
  } catch (e) {
    update((s) => refused(s, `Could not share: ${why(e)}`));
    return false;
  }
  update((s) => onReview(s, id, (on) => told(refused(on, ""), said)));
  return saved;
}

// What is in <file>, as `difftate import` reads it: UTF-8 and JSON
async function sharedIn(file) {
  let bytes;
  try {
    bytes = await file.arrayBuffer();
  } catch {
    throw new Error(`could not read ${file.name}.`);
  }
  try {
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  } catch {
    throw new Error(`${file.name} is not a shared file: it is no JSON.`);
  }
}

function importedText({ threads, comments, reviewers, closed, outdated }, name) {
  if (!comments) return `Nothing to import: the review has every comment in ${name} already.`;
  return [
    `Imported ${counted(comments, "comment")} from ${reviewers.join(", ")}: ${threads ? counted(threads, "new thread") : "no new thread"}.`,
    "All are held: read them before you submit.",
    closed ? `${counted(closed, "comment is", "comments are")} on a resolved or dismissed thread, which stays so: to send it, open that thread, then submit it.` : "",
    outdated === 1 ? "1 new thread is outdated: its code isn't in this checkout." : "",
    outdated > 1 ? `${outdated} new threads are outdated: their code isn't in this checkout.` : "",
  ].filter(Boolean).join(" ");
}

/** Add <file>, which another reviewer shared, to the review <review>: the one shown when the file
 *  picker opened. What was added, or why nothing was, is said. The watcher checks the file, and
 *  whether the review takes it: the mode is never changed here. True when it was taken. */
export async function importReview({ api, state, update, refresh }, file, review) {
  if (state().own.importing) return false;
  update((s) => told(importStarted(noted(s, "")), `Importing ${file.name}…`));
  let answer;
  try {
    const shared = await sharedIn(file);
    if (state().server.review.id !== review) throw elsewhere();
    await stillOn(api, review);
    answer = await api("POST", "/api/import", { shared });
  } catch (e) {
    update((s) => refused(told(importEnded(s), ""), `Nothing was imported: ${why(e)}`));
    return false;
  }
  update((s) => onReview(importEnded(s), review, (on) => told(refused(on, ""), importedText(answer, file.name))));
  await refresh(); // the threads show at once
  return true;
}
