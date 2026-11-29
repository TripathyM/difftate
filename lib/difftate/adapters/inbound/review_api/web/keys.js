// The browser view's keys, GitHub's (and n for the next open thread): what a key press does. DOM-free: main.js does it. The Vim keys,
// which the reviewer can change or turn off, are keymap.js's.

// n and Shift+N step through the open threads (not p: the Vim keys' p is the review path's)
const KEYS = { t: "filterFiles", c: "pickView", i: "toggleComments", 1: "conversation", 2: "files", n: "nextThread", N: "previousThread" };

/** Whether <key> is one of these. */
export const isPageKey = (key) => Object.hasOwn(KEYS, key);

// The inputs that take no text
const NOT_TYPED_IN = new Set(["button", "checkbox", "radio"]);

/** Whether a press at <target> is the reviewer typing, or picking from a list by its letters. */
export const typing = ({ tagName, type, isContentEditable }) => Boolean(isContentEditable)
  || tagName === "TEXTAREA" || tagName === "SELECT" || (tagName === "INPUT" && !NOT_TYPED_IN.has(type));

/** What the keydown event <press> does: "filterFiles", "pickView", "toggleComments",
 *  "conversation" or "files" (those two tabs), "nextThread" or "previousThread", or null: no key of the page's, typed text, a
 *  shortcut of the browser's, or a key held down. */
export function keyAction(press) {
  if (press.ctrlKey || press.metaKey || press.altKey || press.isComposing || press.defaultPrevented || press.repeat) return null;
  if (typing(press.target)) return null;
  return isPageKey(press.key) ? KEYS[press.key] : null;
}
