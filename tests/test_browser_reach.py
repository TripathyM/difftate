"""What Space and Enter may press in the browser view: the control the keyboard went to, not one a
click left the focus on or a redraw gave it back to (web/reach.js). Node runs it, with stand-ins for
the few things it asks of a button."""
import shutil
import unittest

from browser import run_js

# A button drawn with data-focus <focus>. ringed: it matches :focus-visible as the focus arrives
BUTTON = """
const button = (focus, { ringed = false, pressed = null, tag = "button", dialog = false } = {}) => ({
  closest: () => (dialog ? {} : null),
  dataset: focus ? { focus } : {},
  getAttribute: (name) => (name === "aria-pressed" ? pressed : null),
  matches: (selector) => (selector === ":focus-visible" ? ringed : selector.split(", ").includes(tag)),
});
const reach = m.keyboardReach();
// The redraw: <node> has the focus, <drawn> is in its place after, and takes it with the keyboard's ring
const redraw = (node, drawn) => { const was = reach.beforeRedraw(node); reach.arrived(drawn); reach.afterRedraw(was, drawn); };
const out = (...of) => console.log(JSON.stringify(of));"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class WhatSpaceAndEnterPress(unittest.TestCase):
    def run_reach(self, steps):
        return run_js("reach", BUTTON + steps)

    def test_a_clicked_button_stays_unpressed_by_them_after_a_redraw(self):
        got = self.run_reach("""
const clicked = button("mode:batched", { pressed: "true" });
reach.arrived(clicked);
const drawn = button("mode:batched", { pressed: "true", ringed: true });
redraw(clicked, drawn);
out(reach.has(drawn), reach.blocks(" ", drawn), reach.blocks("Enter", drawn), reach.blocks("j", drawn));""")

        self.assertEqual(got, [False, True, True, False])

    def test_one_reached_with_tab_is_still_pressed_after_a_redraw(self):
        got = self.run_reach("""
const tabbed = button("mode:live", { pressed: "false", ringed: true });
reach.arrived(tabbed);
const drawn = button("mode:live", { pressed: "false" });
redraw(tabbed, drawn);
out(reach.has(drawn), reach.blocks(" ", drawn), reach.blocks("Enter", drawn));""")

        self.assertEqual(got, [True, False, False])

    def test_a_mode_button_whose_pressed_state_changed_under_the_focus_is_not_pressed(self):
        got = self.run_reach("""
const tabbed = button("mode:batched", { pressed: "true", ringed: true });
reach.arrived(tabbed);
const drawn = button("mode:batched", { pressed: "false", ringed: true });
redraw(tabbed, drawn);
out(reach.has(drawn), reach.blocks(" ", drawn), reach.blocks("Enter", drawn));""")

        self.assertEqual(got, [False, True, True])

    def test_a_dialog_that_hands_the_focus_back_does_not_make_a_clicked_button_reached(self):
        got = self.run_reach("""
const through = (first) => {
  const node = button("mode:live", { ringed: first });
  reach.arrived(node);
  reach.arrived(button(null, { dialog: true, ringed: true }));
  node.matches = button("mode:live", { ringed: true }).matches; // back after Escape, with the ring
  reach.arrived(node);
  return reach.has(node);
};
out(through(false), through(true));""")

        self.assertEqual(got, [False, True])

    def test_a_toggle_the_reviewer_pressed_with_the_keyboard_can_be_pressed_again(self):
        got = self.run_reach("""
const toggle = button("needs-you", { pressed: "false", ringed: true });
reach.arrived(toggle);
const drawn = button("needs-you", { pressed: "true" });
redraw(toggle, drawn);
out(reach.blocks(" ", drawn));""")

        self.assertEqual(got, [False])

    def test_a_clicked_ask_button_of_the_desk_check_is_left_alone_and_the_media_dialogs_buttons_are_not(self):
        got = self.run_reach("""
const ask = button("box:ask:r:Greets");
reach.arrived(ask);
const inDialog = button(null, { dialog: true });
reach.arrived(inDialog);
out(reach.blocks(" ", ask), reach.blocks("Enter", ask), reach.blocks(" ", inDialog), reach.blocks("Enter", inDialog));""")

        self.assertEqual(got, [True, True, False, False])

    def test_what_no_redraw_replaces_and_what_is_no_button_keeps_its_keys(self):
        got = self.run_reach("""
out(reach.blocks("Enter", button(null)), reach.blocks("Enter", button("box:general", { tag: "textarea" })));""")

        self.assertEqual(got, [False, False])


if __name__ == "__main__":
    unittest.main()
