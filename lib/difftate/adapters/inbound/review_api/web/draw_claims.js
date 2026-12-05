// Draws the Claims tab (claims.js): where the claims were verified, the notices, and each claim with
// its source, code, thumbnail and proofs. A claim's card keeps its node while it says the same, so
// a poll doesn't fetch its thumbnail again.

import { claimKey } from "./claims.js";
import { drawSpans } from "./draw_markdown.js";
import { drawBox, drawThread } from "./draw_threads.js";
import { el, keptByKey, keptWhileSame, place, setText } from "./dom.js";

const kept = keptWhileSame();

// Runs each node's fetch as it comes near the screen, once: an open claim with many videos fetches
// only those the reviewer scrolls to (each is fetched whole, as a Blob)
let nearScreen = null;
const fetches = new WeakMap();
function whenNearScreen(node, fetch) {
  nearScreen ??= new IntersectionObserver((seen, observer) => seen.filter((e) => e.isIntersecting).forEach(({ target }) => {
    observer.unobserve(target);
    fetches.get(target)?.();
  }), { rootMargin: "200px" });
  fetches.set(node, fetch);
  nearScreen.observe(node);
}

// The picture or video at <path>, fetched with the page's sign-in (on.media gives its address);
// <lazy>: only once it comes near the screen
function mediaNode({ path, kind }, on, props = {}, lazy = false) {
  const node = el(kind === "video" ? "video" : "img", { ...props, alt: kind === "video" ? false : path });
  // the attribute sets only defaultMuted on a video made in script
  if (props.muted) node.muted = true;
  const fetch = () => on.media(path).then((src) => { node.src = src; }, (e) => node.replaceWith(el("span", { class: "muted", text: `Can't show ${path}: ${e.message}` })));
  if (lazy) whenNearScreen(node, fetch);
  else fetch();
  return node;
}

const result = (c) => (c.result === null ? null : el("span", { class: `claim-result ${c.result.toLowerCase()}` },
  c.stale ? el("s", { text: c.result }) : c.result));
const stale = (c) => (c.stale ? el("span", { class: "label stale", title: "Its code changed after the verified commit: the result may no longer hold", text: "Stale" }) : null);

// A video's thumbnail: its first frame, still and silent
const STILL = { muted: true, preload: "metadata" };

// A proof's picture or video: a small thumbnail (a video's with a play mark), then its link; either
// opens it full size
const proofMedia = (p, on) => {
  const shown = { path: p.media, kind: p.kind };
  const open = () => on.openMedia(shown);
  const video = p.kind === "video";
  return [
    el("button", { type: "button", class: "proof-thumb", title: "Full size", onclick: open },
      mediaNode(shown, on, video ? STILL : {}, true), video ? el("span", { class: "play-mark", "aria-hidden": "true" }) : null),
    el("button", { type: "button", class: "link", title: p.media, text: p.text, onclick: open }),
  ];
};

const part = (p, on) => {
  if (p.media) return proofMedia(p, on);
  if (p.path) return el("span", { title: "The browser can't open it: copy its path" }, p.text, " (", el("code", { text: p.path }), ")");
  return drawSpans([p]);
};

const codeButton = (ref, on) => el("button", {
  type: "button", class: "link claim-code", text: ref.text, disabled: !ref.target,
  title: ref.target ? "Show this code in Files changed" : "Not in the changes shown", onclick: () => on.followCode(ref.target),
});

const counted = (n) => (n ? el("span", { class: "thread-count", title: "Threads on it", text: `${n} thread${n === 1 ? "" : "s"}` }) : null);

// Ask (or Answer, on a QUESTION proof): shown on a proof line only when pointed at, unless <always>
const askButton = (ask, on) => el("button", { type: "button", class: `btn ask${ask.always ? " always" : ""}`, "data-focus": ask.key, text: ask.text, onclick: () => on.ask(ask) });

// The threads and the open Ask box of a claim or a proof (<x>), below it
const talk = (x, on) => [...x.threads.map((t) => drawThread(t, on)), x.box ? drawBox(x.box, on) : null].filter(Boolean);

// A claim's card, but its threads, counts and Ask box: those are drawn in its slots, so a poll or a
// reply doesn't draw the card (and fetch its thumbnail) again
function cardOf(c, on) {
  const slots = { count: el("span"), end: el("div", { class: "claim-threads" }), proofs: [] };
  const head = el("div", { class: "claim-head" }, el("span", { class: "claim-number", text: c.number }), result(c), stale(c), el("span", { class: "claim-title", text: c.title }), slots.count);
  if (c.folded) return { node: el("article", { class: "claim folded", id: `claim-${c.number}` }, el("button", { type: "button", class: "claim-fold", "aria-expanded": "false", onclick: () => on.setOpen(claimKey(c.number), true) }, head)), slots };
  const proof = (p) => {
    const slot = { count: el("span"), threads: el("div", { class: "proof-threads" }) };
    slots.proofs.push(slot);
    return el("li", { class: "proof" },
      el("span", { class: `verdict ${p.verdict.toLowerCase().replace(" ", "-")}`, text: p.verdict }), " ", ...p.parts.flatMap((x) => part(x, on)),
      slot.count, p.ask ? askButton(p.ask, on) : null, slot.threads);
  };
  return {
    node: el("article", { class: "claim", id: `claim-${c.number}` },
      el("div", { class: "claim-top" }, c.foldable ? el("button", { type: "button", class: "claim-fold", "aria-expanded": "true", onclick: () => on.setOpen(claimKey(c.number), false) }, head) : head,
        c.ask ? askButton(c.ask, on) : null),
      c.source ? el("p", { class: "muted claim-source", text: `Source: ${c.source}` }) : null,
      c.code.length ? el("p", { class: "claim-codes" }, "Code: ", c.code.flatMap((ref, i) => [i ? ", " : null, codeButton(ref, on)])) : null,
      c.thumbnail ? el("button", { type: "button", class: "claim-thumb", title: "Full size", onclick: () => on.openMedia(c.thumbnail) },
        mediaNode(c.thumbnail, on, c.thumbnail.kind === "video" ? STILL : {})) : null,
      c.proofs.length ? el("ul", { class: "proofs" }, c.proofs.map(proof)) : null,
      slots.end),
    slots,
  };
}

// What of a claim's model is drawn into its slots, not with its card
const still = (c) => ({ ...c, count: 0, threads: [], box: null, proofs: c.proofs.map((p) => ({ ...p, count: 0, threads: [], box: null })) });

const cards = keptByKey((key, on) => {
  let sig = null, drawn = null;
  return {
    get node() { return drawn.node; },
    update(c) {
      const now = JSON.stringify(still(c));
      if (now !== sig) [sig, drawn] = [now, cardOf(c, on)];
      place(drawn.slots.count, [counted(c.count)].filter(Boolean));
      if (c.folded) return;
      place(drawn.slots.end, talk(c, on));
      c.proofs.forEach((p, i) => {
        place(drawn.slots.proofs[i].count, [counted(p.count)].filter(Boolean));
        place(drawn.slots.proofs[i].threads, talk(p, on));
      });
    },
  };
});

/** The Claims tab's model, drawn. on: draw_threads.js's, and {media(path) → a promise of its
 *  address, openMedia({path, kind}), followCode(target), setOpen(key, open), ask(ask) (Ask or
 *  Answer pressed: a claim's or a proof's ask, of claims.js's claimsTab)} */
export function drawClaims({ empty, problem, verifiedAt, report, notices, first, folded, gone }, on) {
  const said = empty || problem;
  setText(document.getElementById("claims-said"), said);
  document.getElementById("claims-said").hidden = !said;
  place(document.getElementById("claims-notices"), notices.map((n) => kept(`notice:${n.text}`, n, () => el("div", { class: "flash warning", text: n.text }))));
  place(document.getElementById("claims-head"), verifiedAt ? [kept("head", [verifiedAt, report], () => el("p", { class: "muted" }, verifiedAt,
    report ? el("span", {}, " · Full report: ", el("code", { text: report })) : null))] : []);
  place(document.getElementById("claims-list"), [...first, ...folded].map((c) => cards(`claim:${c.number}`, c, on)));
  const goneList = document.getElementById("claims-gone");
  goneList.hidden = !gone.length;
  place(goneList, gone.length ? [kept("gone-head", "", () => el("h3", { class: "thread-group", text: "Threads whose claim is gone" })), ...gone.map((t) => drawThread(t, on))] : []);
}

/** Show <shown> ({path, kind}) full size in index.html's media dialog. */
export function openMedia(shown, on) {
  const dialog = document.getElementById("media-view");
  setText(document.getElementById("media-view-path"), shown.path);
  place(document.getElementById("media-view-body"), [mediaNode(shown, on, shown.kind === "video" ? { controls: true, autoplay: true } : {})]);
  if (!dialog.open) dialog.showModal();
}
