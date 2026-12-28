// Draws the review's header: its state, the review mode (and what is asked before going live),
// Submit review with its panel, Done and the overflow menu; the tabs and the banners (page.js).
// And how tall what of it is pinned stands, for what must not go under it.

import { drawBox } from "./draw_threads.js";
import { el, keptWhileSame, place, setText, showDialog, unreadDot } from "./dom.js";

const drawn = keptWhileSame(); // a button stays while it says the same, so no poll eats a click

/** How much of the window's top the pinned header (index.html: the app bar, the header, the
 *  Files changed toolbar and the banners there) covers once the reviewer has scrolled. */
export const pinnedHeight = () => document.getElementById("pinned").offsetHeight;

/** Keep style.css's --pinned-height at pinnedHeight(), which changes as the header wraps and as
 *  those banners come and go: what sticks or is scrolled to stays below it. */
export function keepPinnedHeight() {
  new ResizeObserver(() => document.documentElement.style.setProperty("--pinned-height", `${pinnedHeight()}px`))
    .observe(document.getElementById("pinned"));
}

const modeSwitch = (modes, on) => el("div", { class: "modes", role: "group", "aria-label": "Review mode" },
  modes.map((m) => el("button", { type: "button", "aria-pressed": String(m.current), title: m.title, "data-text": m.text, "data-focus": `mode:${m.mode}`, text: m.text, onclick: () => on.setMode(m.mode) })));

// open: whether its panel is
const submitButton = ({ text, count, off }, open, on) => el("button", { type: "button", class: "btn primary", disabled: Boolean(off), title: off || false, "aria-expanded": String(open), "data-focus": "submit-review", onclick: () => on.openSubmit(!open) },
  text, el("span", { class: "counter", text: count }));

const doneButton = ({ text, mark, title }, on) => el("button", { type: "button", class: "btn", title, "data-focus": "done", text, onclick: () => on.setDone(mark) });

function heldList({ held, none }) {
  return el("div", {}, none ? el("p", { class: "muted", text: none })
    : el("ul", {}, held.map((t) => el("li", {}, el("span", { class: "held-where", text: t.where }),
      t.comments.map((text) => el("p", { text }))))));
}

// The panel stays on the page, so that what is typed in its summary does too
function drawPanel(panel, on) {
  document.getElementById("submit-panel").hidden = !panel;
  if (!panel) return;
  place(document.getElementById("held"), [drawn("held", [panel.held, panel.none], () => heldList(panel))]);
  place(document.getElementById("summary"), [drawBox(panel.box, on)]);
}

// The menu's Import and, under it, why it is off (index.html): the menu's buttons stay on the page
function drawImport(importing) {
  document.getElementById("import").disabled = !importing || importing.off;
  const why = document.getElementById("import-off");
  setText(why, importing?.why ?? "");
  why.hidden = !importing?.why;
}

// A question over the page, {text, yes, no} or null: index.html's dialog <name>-confirm
function drawQuestion(name, asked) {
  if (asked) {
    setText(document.getElementById(`${name}-confirm-text`), asked.text);
    setText(document.getElementById(`${name}-yes`), asked.yes);
    setText(document.getElementById(`${name}-no`), asked.no);
  }
  showDialog(document.getElementById(`${name}-confirm`), Boolean(asked));
}

const tabButton = (t, on) => el("button", { type: "button", class: "tab", "aria-current": t.current ? "page" : false, "data-focus": `page-tab:${t.id}`, onclick: () => on.tab(t.id) },
  t.text, el("span", { class: "counter", text: t.count }),
  t.unread ? el("span", { class: "unread-count" }, unreadDot(`${t.unread} unread thread${t.unread === 1 ? "" : "s"}`), String(t.unread)) : null);

// The Needs-you filter's toggle, beside its tab: a button can't be inside the tab's
const needsToggle = (t, on) => el("button", {
  type: "button", class: "label needs-you", "aria-pressed": String(t.filtering), "data-focus": "needs-you", text: t.needs, onclick: () => on.pressNeedsYou(),
  title: t.current && t.filtering ? "Showing only the threads that need you (a reply or a failed run). Press to show all"
    : "Show only the threads that need you: a reply or a failed run waits",
});

const warningFlash = (w, on) => el("div", { class: "flash warning" }, el("span", { text: w.text }),
  el("button", { type: "button", class: "link", "data-focus": `dismiss:${w.id}`, text: "Dismiss", onclick: () => on.dismissWarning(w.id) }));

/** The header of the page's model, its tabs, the banners and what the page asks: before going
 *  live, and before it throws a draft's text away.
 *  on:
 *  draw_threads.js's, and {tab(id), pressNeedsYou(), setMode(mode), openSubmit(open), setDone(done),
 *  dismissWarning(id)} */
export function drawHeader({ header, tabs, waiting, sentBefore, warnings, confirm, discardConfirm }, on) {
  drawQuestion("live", confirm);
  drawQuestion("discard", discardConfirm);
  document.getElementById("open-more").hidden = !header;
  drawImport(header?.importing);
  place(document.getElementById("warnings"), warnings.map((w) => drawn(`warning:${w.id}`, w, () => warningFlash(w, on))));
  document.getElementById("review").replaceChildren(...(header ? [
    el("h1", {}, el("span", { text: header.branch }), el("span", { class: "muted", text: ` → ${header.base}` })),
    el("span", { class: `state${header.done ? " done" : ""}`, text: header.state }),
  ] : []));
  const submit = header?.submit;
  const open = Boolean(submit?.panel);
  // What is still open grows as a change to live starts a run, and must move nothing: it comes
  // first, takes only the room left (style.css), and holds it while it says nothing
  place(document.getElementById("actions"), header ? [
    drawn("still-open", header.stillOpen, (text) => el("span", { class: "muted still-open", text })),
    drawn("modes", header.modes, () => modeSwitch(header.modes, on)),
    drawn("submit", [submit.text, submit.count, submit.off, open], () => submitButton(submit, open, on)),
    drawn("done", header.doneButton, () => doneButton(header.doneButton, on)),
  ] : []);
  drawPanel(submit?.panel, on);
  place(document.getElementById("tabs"), tabs.flatMap((t) => [
    drawn(`tab:${t.id}`, t, () => tabButton(t, on)),
    t.needs ? drawn(`needs:${t.id}`, t, () => needsToggle(t, on)) : null,
  ]).filter(Boolean));
  setText(document.getElementById("waiting"), waiting);
  document.getElementById("waiting").hidden = !waiting;
  setText(document.getElementById("sent-before"), sentBefore);
  document.getElementById("sent-before").hidden = !sentBefore;
}
