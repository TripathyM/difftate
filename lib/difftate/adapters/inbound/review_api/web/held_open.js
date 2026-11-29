// A reply box with nothing in it and no focus is one line (style.css). The press that takes its
// focus away must not make it one line there and then: all that is under it would move up, and the
// button pressed would be gone from under the pointer before its click. It reads no page of its
// own: main.js tells it of the presses, with the node that has the focus.

/** Holds open the reply box with the focus when the pointer is pressed, until the click has
 *  landed: {press(focused (the node with the focus)), release()}. <later>(does) runs does after
 *  the click the release makes. style.css leaves a box with data-held open. */
export function heldOpen(later) {
  const held = new Set();
  return {
    press(focused) {
      const box = focused?.closest(".box.reply");
      if (!box) return;
      box.setAttribute("data-held", "");
      held.add(box);
    },
    release() {
      later(() => {
        for (const box of held) box.removeAttribute("data-held");
        held.clear();
      });
    },
  };
}
