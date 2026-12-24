// Keeps the reviewer's place on the Conversation tab through a redraw: a thread that is resolved,
// dismissed, reopened or replied to changes height where it is (conversation.js), and what is read
// or written mustn't move, nor the keyboard's focus end on the body. How far to scroll is
// scroll.js's placeKeptBy.

import { pinnedHeight } from "./draw_header.js";
import { placeKeptBy } from "./scroll.js";

const GAP = 8; // under the pinned header, as a .thread's scroll margin (style.css)

const tab = () => document.getElementById("conversation-tab");
const box = (node) => node.getBoundingClientRect();
const shown = (node) => Boolean(node?.isConnected) && box(node).height > 0;
const onScreen = (node) => shown(node) && box(node).bottom > pinnedHeight() && box(node).top < window.innerHeight;
const cardOf = (id) => document.getElementById(`thread-${id}`);
const closed = (card) => Boolean(card.querySelector(".fold-thread")); // resolved or dismissed

// A node by its data-focus, which the one drawn in its place has too
const byFocus = (name) => () => tab().querySelector(`[data-focus="${CSS.escape(name)}"]`);

// What may be read, the best first: what starts in the window, else what runs through its top
function read() {
  const nodes = [...tab().querySelectorAll(".thread-group, .thread, .thread-head, .thread [data-comment], .box")].filter(onScreen);
  const starts = (node) => box(node).top >= pinnedHeight();
  return [...nodes.filter(starts), ...nodes.filter((node) => !starts(node)).reverse()];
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
 *  reviewer keeps their place. It gives the button for the keyboard's focus, should a thread's
 *  new status have taken the control that had it, else null. A tab just opened, or grouped anew,
 *  is left to the browser. */
export function holdPlace(state) {
  const key = state.own.places?.key ?? null;
  const held = key !== null && key === heldFor && !tab().hidden;
  heldFor = key;
  if (!held) {
    tab().style.minHeight = "";
    return () => null;
  }
  // The page stays as long as it is through the draw, else the browser scrolls up with it
  tab().style.minHeight = `${tab().offsetHeight}px`;
  const was = new Map([...tab().querySelectorAll(".thread")].map((card) => [card, closed(card)]));
  // Whether <node> is in a card whose thread was closed or reopened in this draw
  const changed = (node) => {
    const card = node.closest(".thread");
    return was.has(card) && closed(card) !== was.get(card);
  };
  const focused = document.activeElement?.closest("#timeline .thread");
  // The card the reviewer is acting on, unless they have scrolled away from it since
  const acted = state.own.acting.map(cardOf).filter(Boolean);
  const marked = (mark) => ({ ...mark, top: box(mark.node).top });
  const first = acted.filter(onScreen).map((node) => marked({ node, find: () => node, acted: true }));
  const own = theirs().map(marked);
  const others = read().map((node) => marked({ node, find: () => node }));
  // At the top of the page, what a new banner pushes down stays pushed, so that the banner is seen
  const atTop = window.scrollY === 0;
  const tabTop = box(tab()).top;
  return () => {
    const banners = atTop ? box(tab()).top - tabTop : 0;
    const marks = [
      ...first.filter((m) => changed(m.node)),
      // What is in a card that was closed or reopened is left behind: what comes after it stays
      ...own.filter((m) => !changed(m.node)),
      ...others.filter((m) => !changed(m.node)).map((m) => ({ ...m, top: m.top + banners })),
    ].map((m) => {
      const node = m.find();
      return { top: m.top, now: shown(node) ? box(node).top : null, acted: Boolean(m.acted) };
    });
    const by = placeKeptBy(marks, { pinned: pinnedHeight(), gap: GAP });
    if (by) window.scrollBy(0, by);
    // No longer than it takes to stay where the window is now
    tab().style.minHeight = `${Math.max(0, window.innerHeight - box(tab()).top)}px`;

    const card = focused ?? acted.find((node) => node.closest("#timeline"));
    if (!card || !changed(card)) return null;
    // The status button only for the reviewer's own change: a press there mustn't undo another's
    return card.querySelector(acted.includes(card) ? '[data-focus^="thread:"], [data-focus^="status:"]' : '[data-focus^="thread:"]');
  };
}
