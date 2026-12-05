// The browser view's Claims tab (GLOSSARY.md, Desk check): the verifier's claims, read from desk-check.md
// through GET /api/desk-check, shown before the code. Problems come first (FAILED, OPEN and Stale),
// then each VERIFIED claim folded to one line. DOM-free: draw_claims.js draws it.

import { askKey } from "./drafts.js";
import { frameText } from "./frames.js";
import { spans } from "./markdown.js";
import { codeTarget } from "./scroll.js";
import { isOpen, setOpen, showTab, withOwn } from "./state.js";
import { boxModel, heldHint, threadCard } from "./threads.js";

/** What the page calls the entry <c> (GET /api/desk-check's): "AC 2" by its AC: line, "Entry 4" by
 *  its place in the file without one. */
export const label = (c) => (c.ac ? `AC ${c.ac.number}` : `Entry ${c.number}`);

/** The key a claim's fold is kept under in the page state (state.js's setOpen). */
export const claimKey = (number) => `claim:${number}`;

/** The reviewer followed the link of the claim thread <id> to the claim <number>: the Desk check tab
 *  shows, with the claim open, and the thread too when it is resolved or dismissed. */
export function followClaim(state, id, number) {
  // "Only not VERIFIED" may hide the claim: a link lands on what it names
  const shown = setOpen(showTab(withOwn(state, { onlyNotVerified: false }), "desk-check"), claimKey(number), true);
  const closed = state.server.threads.some((t) => t.id === id && t.status !== "open");
  return closed ? setOpen(shown, id, true) : shown;
}

/** What a card in Conversation says of where the claim thread <thread> is, and where its link goes:
 *  {text: "AC 2 · <title>", with the proof's verdict, target: {claim: 2}, or null when the claim is
 *  gone or the claims are another branch's}. */
export function claimWhere(state, thread) {
  const claims = state.server.claims?.deskCheck;
  const { claim } = claimPlace(claims?.items ?? [], thread);
  const { title, proof } = thread.acAnchor;
  const text = `${claim ? label(claim) : "Gone AC"} · ${title}${proof ? ` · ${proof.verdict}` : ""}`;
  // Another branch's claims show no threads: a link would go to none
  return { text, target: claim && !claims.anotherBranch ? { claim: claim.number } : null };
}

// A claim whose result may be trusted as it stands: VERIFIED, and its code unchanged since
const holds = (c) => c.result === "VERIFIED" && !c.stale;
// FAILED first, then OPEN, then a Stale VERIFIED; in file order within each
const RANK = { FAILED: 0, OPEN: 1, VERIFIED: 2 };

/** What the Desk check tab's button counts in <answer> (GET /api/desk-check's): the claims that hold of
 *  all of them, "9/12"; with the claims of another branch, whose results are hidden, all of
 *  them; "" for a desk-check.md that can't be read or is gone. */
export function claimsCount(answer) {
  const claims = answer?.deskCheck;
  if (!claims) return "";
  return claims.anotherBranch ? `${claims.items.length}` : `${claims.items.filter(holds).length}/${claims.items.length}`;
}

const counted = (n, what) => `${n} ${what}${n === 1 ? "" : "s"}`;
const verifiedAt = ({ commit, commitsBehind }) => (commitsBehind === null
  ? `Verified at ${commit}, a commit git doesn't know (rebased away?): every AC is Stale`
  : `Verified at ${commit}, ${counted(commitsBehind, "commit")} behind`);

function notices(claims) {
  const out = [];
  if (claims.anotherBranch) out.push(`This desk check is for another branch (${claims.branch}): ${claims.checkedOut ?? "no branch"} is checked out. Its results are hidden.`);
  if (claims.trackedByGit) out.push("git tracks desk-check.md: it should never be committed. Take it out (git rm --cached desk-check.md).");
  return out.map((text) => ({ kind: "warning", text }));
}

// The media GET /api/desk-check/media serves, by the end of their name
const MEDIA = /\.(png|jpg|gif|webm|mp4)$/i;
const VIDEO = /\.(webm|mp4)$/i;
/** What <path> is to show: "image", "video", or null for none the watcher serves. */
export const mediaKind = (path) => (!MEDIA.test(path) ? null : VIDEO.test(path) ? "video" : "image");

/** The box the reviewer dragged from <start> to <end> ([x, y] on a picture shown <shown> big, [w,
 *  h]), in pixels of the picture (<natural>: its own [w, h]), as a claim anchor's box: {x, y, w, h},
 *  stopped at the picture's edges. null for a click, which is no box. */
export function boxIn(start, end, shown, natural) {
  const at = (i, v) => Math.round((Math.min(Math.max(v, 0), shown[i]) * natural[i]) / shown[i]);
  const [x0, x1] = [at(0, start[0]), at(0, end[0])].sort((a, b) => a - b);
  const [y0, y1] = [at(1, start[1]), at(1, end[1])].sort((a, b) => a - b);
  return x1 - x0 < 1 || y1 - y0 < 1 ? null : { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
}

// A markdown link: [video](/tmp/run/login.webm), as desk-check.md writes it (core/review/claims.py's LINK)
const LINK = /\[([^\]\n]*)\]\(([^()\s]+)\)/g;

/** The parts of a proof's <text>: markdown.js's spans, and each link as {media, kind, text} for a
 *  picture or video the watcher serves, else {text, path}: the page can't open it. */
export function proofParts(text) {
  const out = [];
  let last = 0;
  for (const m of text.matchAll(LINK)) {
    out.push(...spans(text.slice(last, m.index)));
    const kind = mediaKind(m[2]);
    out.push(kind ? { media: m[2], kind, text: m[1] || m[2] } : { text: m[1] || m[2], path: m[2] });
    last = m.index + m[0].length;
  }
  out.push(...spans(text.slice(last)));
  return out;
}

// A proof's text as a claim thread finds it again: each link's target left out ("[video](path)" is
// "[video]"), as each verifier run writes its media to new paths
const withoutTargets = (text) => text.replace(LINK, "[$1]");

/** Where the claim thread <thread> is among the claims <items> (GET /api/desk-check's): {claim (the
 *  claim its title names, or null: it is gone), proof (the index of the proof it is on, or null:
 *  on the whole claim, or an Outdated one, shown at the claim's end)}. */
export function claimPlace(items, { acAnchor: a, outdated }) {
  const claim = items.find((c) => c.title === a.title) ?? null;
  const proof = claim && a.proof && !outdated
    ? claim.proofs.findIndex((p) => withoutTargets(p.text) === withoutTargets(a.proof.text)) : -1;
  return { claim, proof: proof < 0 ? null : proof };
}

const opened = (t) => t.comments[0]?.time ?? "";
// The claim threads of the page <state>, in the order they were opened
const claimThreads = (state) => state.server.threads.filter((t) => t.acAnchor).sort((a, b) => opened(a).localeCompare(opened(b)));

const ranges = (rs) => rs.map(([a, b]) => (a === b ? `${a}` : `${a}-${b}`)).join(",");
// <files>: null for another branch's claims, whose code is not this branch's: it goes nowhere
const codeRef = (files) => (ref) => ({ text: ref.ranges.length ? `${ref.file}:${ranges(ref.ranges)}` : ref.file, target: files && codeTarget(files, ref) });

// What Ask on claim <c> (or its proof <p>) opens: {key (drafts.js's askKey), anchor (the claim anchor,
// what the reviewer sees: the claim as desk-check.md says it at <commit>), text, always (shown without
// pointing at its line: Answer, on a QUESTION proof)}
function askOn(state, commit, c, p = null) {
  const anchor = { commit, title: c.title, source: c.source || "", result: c.result, proof: p && { verdict: p.verdict, text: p.text } };
  const answer = p?.verdict === "QUESTION";
  // Keyed as the thread finds its proof again: a rerun's new media paths keep the box written in
  const keyed = { ...anchor, proof: p && { text: withoutTargets(p.text) } };
  return { key: askKey(state.server.review.id, keyed), anchor, text: answer ? "Answer" : "Ask", always: answer || !p };
}

// The box Ask opened for <ask>, or null: {...boxModel, title, was (the claim and proof it is about),
// mark (the box drawn on a picture, said in words; "" for none)}
function askBox(state, c, p, ask) {
  if (!Object.hasOwn(state.own.boxes, ask.key)) return null;
  const was = { text: `${label(c)} · ${c.title} · ${c.result}`, code: p ? `${p.verdict}: ${p.text}` : c.source ? `Source: ${c.source}` : "" };
  const { media, box, frame } = state.own.boxes[ask.key].ask?.acAnchor ?? {};
  const on = frame ? `${media.path}, ${frameText(frame)}` : media?.path;
  const mark = box ? `With a box on ${on}: ${box.w}×${box.h} at ${box.x}, ${box.y}` : frame ? `On ${on}` : "";
  return { ...boxModel(state, ask.key, "draft"), title: p ? "Ask about this proof" : "Ask about this AC", was, mark, hint: heldHint(state) };
}

// A picture or video of claim <c>, with the <ask> a box drawn on it (on a video, its frames) opens:
// the claim's or its proof's
const withAsk = (shown, ask) => ({ ...shown, ask });

// <hidden>: the claims are another branch's, so the result and its proofs say nothing of this one
function claimModel(state, files, c, hidden, placed = []) {
  const shown = { number: c.number, label: label(c), scenarios: (c.ac?.scenarios ?? []).join(", "), title: c.title, source: c.source || "", code: c.code.map(codeRef(hidden ? null : files)) };
  if (hidden) return { ...shown, result: null, stale: false, foldable: false, folded: false, proofs: [], thumbnail: null, ask: null, box: null, count: 0, threads: [] };
  const { commit } = state.server.claims.deskCheck;
  const mine = placed.filter((x) => x.claim === c);
  const claimAsk = askOn(state, commit, c);
  // The boxes its threads drew on the picture or video at <path>, as it is now: one on a picture of an earlier
  // run is not on this one (on a video, each with the frame time it was asked on)
  const boxesOn = (path) => mine.map((x) => x.thread.acAnchor).filter((a) => a.box && a.media?.path === path)
    .map((a) => (a.frame ? { ...a.box, frame: frameText(a.frame) } : a.box));
  const thumbnail = c.thumbnail && mediaKind(c.thumbnail)
    ? { ...withAsk({ path: c.thumbnail, kind: mediaKind(c.thumbnail) }, claimAsk), boxes: boxesOn(c.thumbnail) } : null;
  const cards = (proof) => mine.filter((x) => x.proof === proof).map((x) => threadCard(x.thread, state, { placed: false }));
  return {
    ...shown, result: c.result, stale: c.stale, foldable: holds(c), folded: holds(c) && !isOpen(state, claimKey(c.number)), thumbnail,
    ask: claimAsk, box: askBox(state, c, null, claimAsk), count: mine.length, threads: cards(null),
    proofs: c.proofs.map((p, i) => {
      const ask = askOn(state, commit, c, p);
      const parts = proofParts(p.text).map((x) => (x.media ? { ...withAsk(x, ask), boxes: boxesOn(x.media) } : x));
      return { verdict: p.verdict, parts, ask, box: askBox(state, c, p, ask), count: mine.filter((x) => x.proof === i).length, threads: cards(i) };
    }),
  };
}

/** What a file's header says of the claims about <path> in <answer> (GET /api/desk-check's): "Entry 1,
 *  AC 3" (each entry's label), "" for none, and for another branch's claims: they are not about this branch's files. */
export function fileClaims(answer, path) {
  if (answer?.deskCheck?.anotherBranch) return "";
  return (answer?.deskCheck?.items ?? []).filter((c) => c.code.some((ref) => ref.file === path)).map(label).join(", ");
}

/** Turn "Only not VERIFIED" on or off: on, the Desk check tab hides the claims that hold. Page state,
 *  like Hide comments: off at each page load. */
export const toggleOnlyNotVerified = (state) => withOwn(state, { onlyNotVerified: !state.own.onlyNotVerified });

/** The summary line of GET /api/desk-check's <summary> (counted once, in the core): "3 VERIFIED · 1
 *  FAILED · 1 OPEN · 1 Stale", 0 counts too; "" for null, when there are no counts. */
export const summaryLine = (summary) => (summary
  ? `${summary.verified} VERIFIED · ${summary.failed} FAILED · ${summary.open} OPEN · ${summary.stale} Stale` : "");

const NONE = { kind: "desk-check", empty: "", problem: "", summary: "", toggle: null, allHidden: "", verifiedAt: "", report: null, notices: [], first: [], folded: [], gone: [], notInAcs: [] };

/** The tab's model from the page <state>, which has a poll's answers: {kind: "desk-check", empty (what
 *  to say without a desk-check.md, else ""), problem (why desk-check.md can't be read, else ""), summary
 *  (summaryLine: how many ACs are VERIFIED, FAILED, OPEN and Stale; "" for none), toggle ("Only not
 *  VERIFIED": {on}; null with no summary), allHidden (what to say when it hides every claim, else ""), verifiedAt
 *  (the commit the claims were verified at, and how far HEAD is past it), report (the path of the
 *  verifier's full report, or null), notices: [{kind, text}] (claims of another branch, a desk-check.md
 *  git tracks), first (the claims to look at: FAILED, OPEN and Stale; with another branch's, all of
 *  them in file order), folded (each VERIFIED claim that holds; folded until the reviewer opens
 *  it), notInAcs (each changed file no entry's Code: line names, a change no AC asked for: {path,
 *  target (scroll.js's codeTarget: its top)}; none for another branch's desk check)}. <files>: the Files changed tab's (files_changed.js), where the claims' code is. A claim:
 *  {number, label ("AC 2", or "Entry 4" with no AC: line), scenarios (those its proofs cover: "S1, S3"; "" for
 *  none), title, source ("" for none), result (null when hidden), stale (its result is crossed
 *  out), foldable (a VERIFIED claim that holds: it folds to one line), folded, thumbnail ({path, kind: "image"|"video",
 *  boxes (its threads' boxes on it; on a video, each with its frame: "Frame 0:03.25"), ask (a picture's: what a box drawn on it opens)}, or null), proofs: [{verdict, parts
 *  (proofParts; a picture's or video's with its ask and boxes, as the thumbnail's)}], code: [{text ("src/a.py:10-48,90"), target (scroll.js's codeTarget)}]}. */
export function claimsTab(state, files) {
  const { deskCheck: claims, problem } = state.server.claims ?? {};
  if (problem) return { ...NONE, problem };
  if (!claims) return { ...NONE, empty: "No desk-check.md in this folder." };
  const head = { ...NONE, summary: summaryLine(claims.summary), verifiedAt: verifiedAt(claims), report: claims.report || null, notices: notices(claims) };
  if (claims.anotherBranch) return { ...head, first: claims.items.map((c) => claimModel(state, files, c, true)) };
  const first = claims.items.filter((c) => !holds(c)).sort((a, b) => RANK[a.result] - RANK[b.result] || a.number - b.number);
  const placed = claimThreads(state).map((thread) => ({ thread, ...claimPlace(claims.items, thread) }));
  const model = (c) => claimModel(state, files, c, false, placed);
  const gone = placed.filter((x) => !x.claim).map((x) => threadCard(x.thread, state, { placed: false }));
  const named = new Set(claims.items.flatMap((c) => c.code.map((ref) => ref.file)));
  const notInAcs = files.filter((f) => !named.has(f.path)).map((f) => ({ path: f.path, target: codeTarget(files, { file: f.path, ranges: [] }) }));
  const only = state.own.onlyNotVerified;
  const folded = only ? [] : claims.items.filter(holds).map(model);
  const allHidden = only && !first.length ? "Every AC is VERIFIED." : "";
  return { ...head, toggle: { on: only }, allHidden, first: first.map(model), folded, gone, notInAcs };
}
