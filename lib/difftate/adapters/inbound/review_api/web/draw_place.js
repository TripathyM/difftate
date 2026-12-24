// Keeps the reviewer's place on the Conversation tab through a redraw: a thread that is resolved,
// dismissed, reopened or replied to changes height where it is (conversation.js), and what is read
// or written mustn't move. How far to scroll is scroll.js's placeKeptBy.

import { pinnedHeight } from "./draw_header.js";
import { placeKeptBy } from "./scroll.js";

const GAP = 8; // under the pinned header, as a .thread's scroll margin (style.css)

const tab = () => document.getElementById("conversation-tab");
const box = (node) => node.getBoundingClientRect();
const shown = (node) => Boolean(node?.isConnected) && box(node).height > 0;
const onScreen = (node) => shown(node) && box(node).bottom > pinnedHeight() && box(node).top < window.innerHeight;
const cardOf = (id) => document.getElementById(`thread-${id}`);
const folded = (node) => node.classList.contains("folded");

// A node by its data-focus, which the one drawn in its place has too
const byFocus = (name) => () => tab().querySelector(`[data-focus="${CSS.escape(name)}"]`);

// What may be read, the best first. Not what is in a card that folds or unfolds (<changed>): the
// reader of it is kept by what comes after it
function read() {
  const nodes = [...tab().querySelectorAll(".thread-group, .thread-head, .thread [data-comment], .thread, .box")].filter(onScreen);
  const starts = nodes.filter((node) => box(node).top >= pinnedHeight() && !node.matches(".thread"));
  // Where nothing starts in the window, one that runs through it
  return [...starts, ...nodes.filter((node) => box(node).top < pinnedHeight()).reverse()];
}

// The reviewer's own place: where they write, and the text they selected
function theirs() {
  const focused = document.activeElement?.dataset.focus;
  const selection = getSelection();
  const selected = selection.isCollapsed ? null : selection.anchorNode.parentElement;
  return [
    focused && tab().contains(document.activeElement) ? { find: byFocus(focused), node: document.activeElement } : null,
    selected && tab().contains(selected) ? { find: () => selected, node: selected } : null,
  ].filter((mark) => mark && onScreen(mark.node));
}

let heldFor = null; // the grouping (conversation.js's places) the tab was last drawn in

/** Before a redraw of the page <state>: the function to call after it, which scrolls so that the
 *  reviewer keeps their place. A tab just opened, or grouped anew, is left to the browser. */
export function holdPlace(state) {
  const key = state.own.places?.key ?? null;
  const held = key !== null && key === heldFor && !tab().hidden;
  heldFor = key;
  if (!held) {
    tab().style.minHeight = "";
    return () => {};
  }
  // The page stays as long as it is through the draw, else the browser scrolls up with it
  tab().style.minHeight = `${tab().offsetHeight}px`;
  const cards = [...tab().querySelectorAll(".thread")];
  const was = new Map(cards.map((node) => [node, folded(node)]));
  const changed = (node) => was.has(node.closest(".thread")) && folded(node.closest(".thread")) !== was.get(node.closest(".thread"));
  const acted = state.own.acting.map(cardOf).filter((node) => node && shown(node))
    .map((node) => ({ node, find: () => node, top: box(node).top, acted: true }));
  // At the top of the page there is nothing to keep: a new banner is to be seen
  const others = [...theirs(), ...(window.scrollY ? read().map((node) => ({ node, find: () => node })) : [])]
    .map((mark) => ({ ...mark, top: box(mark.node).top }));
  return () => {
    const marks = [...acted.filter((m) => changed(m.node)), ...others.filter((m) => !changed(m.node))]
      .map((m) => {
        const node = m.find();
        return { top: m.top, now: shown(node) ? box(node).top : null, acted: Boolean(m.acted) };
      });
    const by = placeKeptBy(marks, { pinned: pinnedHeight(), gap: GAP });
    if (by) window.scrollBy(0, by);
    // No longer than it takes to stay where the window is now
    tab().style.minHeight = `${Math.max(0, window.innerHeight - box(tab()).top)}px`;
  };
}
