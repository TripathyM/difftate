// What Space and Enter may press: the control the keyboard went to. A click leaves the focus on its
// button, and a redraw (main.js) gives it back looking as if the keyboard had gone there. DOM-free:
// it is given the nodes.

const BUTTONS = "button, input[type=checkbox]";

export function keyboardReach() {
  let reached = null;
  const has = (node) => node === reached;
  return {
    /** The focus arrived at <node>. The ring is read now: by the keydown, a clicked one shows it too. */
    arrived(node) { reached = node.matches(":focus-visible") ? node : null; },
    has,
    /** Before a redraw, what is to be known of <node>, which has the focus. */
    held: (node) => ({ reached: has(node), pressed: node?.getAttribute("aria-pressed") }),
    /** The redraw gave the focus to <node>, in the place of what <was> (held) says. A mode button
     *  that was pressed or let go under the focus (another viewer, a Vim key) has to be reached
     *  again. Another toggle's state is changed by its own press, which it takes again. */
    gaveBack(was, node) {
      const flipped = node.dataset.focus.startsWith("mode:") && node.getAttribute("aria-pressed") !== was.pressed;
      reached = was.reached && !flipped ? node : null;
    },
    /** Whether the press of <key> on <node> must not press it: a button the page draws
     *  (data-focus) that the keyboard didn't go to. */
    blocks: (key, node) => (key === " " || key === "Enter") && Boolean(node.dataset?.focus)
      && node.matches(BUTTONS) && !has(node),
  };
}
