// Draws the Desk check tab (claims.js): where the claims were verified, the notices, and each claim with
// its source, code, thumbnail and proofs. A claim's card keeps its node while it says the same, so
// a poll doesn't fetch its thumbnail again.

import { boxIn, claimKey } from "./claims.js";
import { frameText, frameTime, hundredth, pickFrame, withFrameAt } from "./frames.js";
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

// The picture or video at <path>, fetched with the page's sign-in (on.media gives its address; a
// thread's marked picture, <picture>: on.threadPicture); <lazy>: only once it comes near the screen
function mediaNode({ path, kind, picture }, on, props = {}, lazy = false) {
  const node = el(kind === "video" ? "video" : "img", { ...props, alt: kind === "video" ? false : path });
  // the attribute sets only defaultMuted on a video made in script
  if (props.muted) node.muted = true;
  const fetch = () => (picture ? on.threadPicture(picture) : on.media(path)).then((src) => { node.src = src; }, (e) => node.replaceWith(el("span", { class: "muted", text: `Can't show ${path}: ${e.message}` })));
  if (lazy) whenNearScreen(node, fetch);
  else fetch();
  return node;
}

const result = (c) => (c.result === null ? null : el("span", { class: `claim-result ${c.result.toLowerCase()}` },
  c.stale ? el("s", { text: c.result }) : c.result));
const stale = (c) => (c.stale ? el("span", { class: "label stale", title: "Its code changed after the verified commit: the result may no longer hold", text: "Stale" }) : null);

// A video's thumbnail: its first frame, still and silent
const STILL = { muted: true, preload: "metadata" };

// A proof's picture or video: a small thumbnail (a video's with a play mark), with the boxes its
// threads drew on it, then its link; either opens it full size
const proofMedia = (p, on) => {
  const shown = { path: p.media, kind: p.kind, ask: p.ask };
  const open = () => on.openMedia(shown);
  const video = p.kind === "video";
  return [
    el("button", { type: "button", class: "proof-thumb", title: "Full size", onclick: open },
      withBoxes(mediaNode(shown, on, video ? STILL : {}, true), p.boxes), video ? el("span", { class: "play-mark", "aria-hidden": "true" }) : null),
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
  const head = el("div", { class: "claim-head" }, el("span", { class: "claim-number", text: c.label }), result(c), stale(c), el("span", { class: "claim-title", text: c.title }), slots.count);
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
      c.scenarios ? el("p", { class: "muted claim-scenarios", text: `Scenarios: ${c.scenarios}` }) : null,
      c.code.length ? el("p", { class: "claim-codes" }, "Code: ", c.code.flatMap((ref, i) => [i ? ", " : null, codeButton(ref, on)])) : null,
      c.thumbnail ? el("button", { type: "button", class: "claim-thumb", title: !c.thumbnail.ask ? "Full size" : c.thumbnail.kind === "video" ? "Full size: pause it to ask about its frames" : "Full size: drag a box on it to ask about a spot", onclick: () => on.openMedia(c.thumbnail) },
        withBoxes(mediaNode(c.thumbnail, on, c.thumbnail.kind === "video" ? STILL : {}), c.thumbnail.boxes)) : null,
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

/** The Desk check tab's model, drawn. on: draw_threads.js's, and {media(path) → a promise of its
 *  address, openMedia({path, kind}), followCode(target), setOpen(key, open), ask(ask) (Ask or
 *  Answer pressed: a claim's or a proof's ask, of claims.js's claimsTab), toggleOnlyNotVerified()} */
export function drawClaims({ empty, problem, summary, toggle, allHidden, verifiedAt, report, notices, first, folded, gone, notInAcs }, on) {
  const said = empty || problem;
  setText(document.getElementById("claims-said"), said);
  document.getElementById("claims-said").hidden = !said;
  place(document.getElementById("claims-notices"), notices.map((n) => kept(`notice:${n.text}`, n, () => el("div", { class: "flash warning", text: n.text }))));
  place(document.getElementById("claims-head"), verifiedAt ? [kept("head", [verifiedAt, report], () => el("p", { class: "muted" }, verifiedAt,
    report ? el("span", {}, " · Full report: ", el("code", { text: report })) : null))] : []);
  // The summary line, and next to it the "Only not VERIFIED" toggle; neither with no counts
  place(document.getElementById("claims-summary"), summary ? [kept("summary", [summary, toggle.on], () => el("div", { class: "claims-summary" },
    el("strong", { text: summary }),
    el("button", { type: "button", class: "label", "aria-pressed": String(toggle.on), "data-focus": "only-not-verified",
      text: "Only not VERIFIED", title: "Show only the ACs that are not VERIFIED", onclick: () => on.toggleOnlyNotVerified() })))] : []);
  place(document.getElementById("claims-all-hidden"), allHidden ? [kept("all-hidden", allHidden, () => el("p", { class: "blank", text: allHidden }))] : []);
  place(document.getElementById("claims-list"), [...first, ...folded].map((c) => cards(`claim:${c.number}`, c, on)));
  const goneList = document.getElementById("claims-gone");
  goneList.hidden = !gone.length;
  place(goneList, gone.length ? [kept("gone-head", "", () => el("h3", { class: "thread-group", text: "Threads whose AC is gone" })), ...gone.map((t) => drawThread(t, on))] : []);
  // The changed files no entry names: a change no AC asked for, each a link to its file in Files changed
  const notIn = document.getElementById("claims-not-in");
  notIn.hidden = !notInAcs.length;
  place(notIn, notInAcs.length ? [kept("not-in", JSON.stringify(notInAcs), () => el("div", {},
    el("h3", { class: "thread-group", text: "Not in the ACs" }),
    el("p", { class: "muted", text: "Changed files no entry's Code: line names: make each an AC or call it unwanted." }),
    el("ul", { class: "not-in-acs" }, notInAcs.map((f) => el("li", {}, el("button", {
      type: "button", class: "link claim-code", text: f.path, title: "Show this file in Files changed", onclick: () => on.followCode(f.target) }))))))] : []);
}

const SVG = "http://www.w3.org/2000/svg";
const LABEL_PX = 10;
// <img> (or a video's first frame) with the threads' <boxes> ({x, y, w, h}, in its own pixels) drawn
// over it, once it has loaded
function withBoxes(img, boxes) {
  if (!boxes?.length) return img;
  const over = document.createElementNS(SVG, "svg");
  over.setAttribute("class", "media-boxes");
  over.setAttribute("preserveAspectRatio", "none");
  over.setAttribute("aria-hidden", "true");
  const labels = [];
  for (const b of boxes) {
    const rect = document.createElementNS(SVG, "rect");
    for (const [k, v] of Object.entries({ x: b.x, y: b.y, width: b.w, height: b.h })) rect.setAttribute(k, v);
    over.append(rect);
    // A box on a video's first frame was drawn on another one: it says which, above it
    if (b.frame) {
      const label = document.createElementNS(SVG, "text");
      for (const [k, v] of Object.entries({ x: b.x, y: Math.max(b.y - 6, 0), "dominant-baseline": b.y > 6 ? "auto" : "hanging" })) label.setAttribute(k, v);
      label.textContent = b.frame;
      over.append(label);
      labels.push([label, b]);
    }
  }
  // In its own pixels (<w>, <h>, known once it has loaded), but each label LABEL_PX high on screen
  // however big it is shown, again as that changes (a tab hidden while it loaded is 0 wide), and one
  // right of the middle ending at its box's right, so it isn't cut off at the edge
  let w = 0, h = 0;
  const fitLabels = () => {
    if (!w) return;
    over.setAttribute("viewBox", `0 0 ${w} ${h}`);
    over.setAttribute("font-size", `${(LABEL_PX * w) / (img.clientWidth || w)}`);
    for (const [label, b] of labels.filter(([, b]) => b.x > w / 2)) {
      label.setAttribute("x", b.x + b.w);
      label.setAttribute("text-anchor", "end");
    }
  };
  img.addEventListener("load", () => { [w, h] = [img.naturalWidth, img.naturalHeight]; fitLabels(); });
  img.addEventListener("loadedmetadata", () => { [w, h] = [img.videoWidth, img.videoHeight]; fitLabels(); });
  if (labels.length) new ResizeObserver(fitLabels).observe(img);
  return el("span", { class: "boxed" }, img, over);
}

// A claim's picture, full size, that the reviewer drags a box on; Ask about this box opens <shown>'s
// ask with it (on.mark)
function boxDrawer(shown, on) {
  const img = mediaNode(shown, on, { draggable: "false" });
  const drawn = el("span", { class: "drawn-box", hidden: true });
  const ask = el("button", { type: "button", class: "btn primary", text: "Ask about this box", disabled: true });
  const area = el("div", { class: "markable" }, img, drawn);
  let start = null, box = null;
  const at = (e) => { const r = img.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const drag = (e) => {
    const end = at(e), shown = [img.clientWidth, img.clientHeight];
    box = boxIn(start, end, shown, [img.naturalWidth, img.naturalHeight]);
    const onScreen = boxIn(start, end, shown, shown);
    if (onScreen) Object.assign(drawn.style, { left: `${onScreen.x}px`, top: `${onScreen.y}px`, width: `${onScreen.w}px`, height: `${onScreen.h}px` });
    drawn.hidden = !box || !onScreen;
    ask.disabled = !box;
  };
  area.addEventListener("pointerdown", (e) => {
    if (!img.naturalWidth) return;
    e.preventDefault();
    area.setPointerCapture(e.pointerId);
    start = at(e);
    drag(e);
  });
  area.addEventListener("pointermove", (e) => start && drag(e));
  area.addEventListener("pointerup", () => { start = null; });
  ask.addEventListener("click", () => box && on.mark(shown.ask, shown.path, box));
  return el("div", {}, area, el("div", { class: "mark-foot" }, el("span", { class: "muted", text: "Drag a box on the picture to ask about that spot." }), ask));
}

// A claim's video, full size: the reviewer plays it, marks the start and end of the frames they ask
// about (one paused frame when they mark none), and may drag a box on the paused frame; Ask opens
// <shown>'s ask with them (on.mark)
function frameDrawer(shown, on) {
  const video = mediaNode(shown, on, { controls: true, preload: "auto" });
  const drawn = el("span", { class: "drawn-box", hidden: true });
  const area = el("div", { class: "markable video" }, video, drawn);
  const said = el("span", { class: "muted" });
  const ask = el("button", { type: "button", class: "btn primary", text: "Ask about these frames" });
  let frame = null, box = null, at = null, start = null, drawing = false;
  const drawButton = el("button", { type: "button", class: "btn", text: "Draw a box" });
  const show = () => {
    const where = frame ? frameText(frame) : "Pause on a frame, or mark a start and an end.";
    said.textContent = box ? `${where} · a box at ${frameTime(at)}` : where;
    drawButton.setAttribute("aria-pressed", String(drawing));
    area.classList.toggle("drawing", drawing);
    // Drawing takes the clicks the controls would: they are off while it lasts
    video.controls = !drawing;
    drawn.hidden = !box;
  };
  const mark = (which) => { video.pause(); frame = pickFrame(frame, which, video.currentTime); show(); };
  drawButton.addEventListener("click", () => { video.pause(); drawing = !drawing; show(); });
  const clear = el("button", { type: "button", class: "btn", text: "Clear", onclick: () => { frame = box = at = null; drawing = false; show(); } });
  const point = (e) => { const r = video.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const drag = (e) => {
    const end = point(e), seen = [video.clientWidth, video.clientHeight];
    box = boxIn(start, end, seen, [video.videoWidth, video.videoHeight]);
    const onScreen = boxIn(start, end, seen, seen);
    if (onScreen) Object.assign(drawn.style, { left: `${onScreen.x}px`, top: `${onScreen.y}px`, width: `${onScreen.w}px`, height: `${onScreen.h}px` });
    at = hundredth(video.currentTime);
    show();
  };
  area.addEventListener("pointerdown", (e) => {
    if (!drawing || !video.videoWidth) return;
    e.preventDefault();
    area.setPointerCapture(e.pointerId);
    start = point(e);
    drag(e);
  });
  area.addEventListener("pointermove", (e) => start && drag(e));
  area.addEventListener("pointerup", () => { start = null; });
  // The box goes away once the video moves on from its frame
  video.addEventListener("play", () => { box = at = null; drawing = false; show(); });
  ask.addEventListener("click", () => {
    video.pause();
    drawing = false;
    show();
    const one = hundredth(at ?? video.currentTime);
    const asked = !frame ? { start: one, end: one } : box ? withFrameAt(frame, at) : frame;
    on.mark(shown.ask, shown.path, box, { frame: asked, at: box ? at : asked.start });
  });
  show();
  return el("div", {}, area, el("div", { class: "mark-foot" }, said, el("span", { class: "mark-tools" },
    el("button", { type: "button", class: "btn", text: "Start here", onclick: () => mark("start") }),
    el("button", { type: "button", class: "btn", text: "End here", onclick: () => mark("end") }),
    drawButton, clear, ask)));
}

/** Show <shown> ({path, kind, ask?, picture?}) full size in index.html's media dialog: a claim's
 *  picture (<ask>: the ask a box drawn on it opens) takes a box. */
export function openMedia(shown, on) {
  const dialog = document.getElementById("media-view");
  setText(document.getElementById("media-view-path"), shown.path);
  place(document.getElementById("media-view-body"), [shown.ask ? (shown.kind === "video" ? frameDrawer : boxDrawer)(shown, on)
    : mediaNode(shown, on, shown.kind === "video" ? { controls: true, autoplay: true } : {})]);
  if (!dialog.open) dialog.showModal();
}
