"""A reply box in the browser view doesn't collapse under a click (#280): web/held_open.js holds the box
with the focus open while the pointer is down. Node runs it with stand-ins for the page's nodes;
style.css leaves a held box open."""
import shutil
import unittest

from browser import run_js

# <box> is a reply box: what has the focus in it finds it with closest(). <outside> is in no box.
# What waits for the click runs when click() has: the browser fires it right after the release
PAGE = """
const attributes = new Set();
const box = { setAttribute: (name) => attributes.add(name), removeAttribute: (name) => attributes.delete(name) };
const inside = { closest: (which) => (which === ".box.reply" ? box : null) };
const outside = { closest: () => null };
const waiting = [];
const hold = m.heldOpen((does) => waiting.push(does));
const click = () => { for (const does of waiting.splice(0)) does(); };
const held = () => attributes.has("data-held");
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class AReplyBoxAndAClick(unittest.TestCase):
    def test_the_box_with_the_focus_stays_open_until_the_click_has_landed(self):
        got = run_js("held_open", PAGE + """
const seen = [];
hold.press(inside); seen.push(held());
hold.release(); seen.push(held());
click(); seen.push(held());
console.log(JSON.stringify(seen));""")

        self.assertEqual(got, [True, True, False])

    def test_a_press_with_the_focus_in_no_reply_box_holds_nothing(self):
        got = run_js("held_open", PAGE + """
hold.press(outside); hold.press(null);
const pressed = held();
hold.release(); click();
console.log(JSON.stringify([pressed, held()]));""")

        self.assertEqual(got, [False, False])


if __name__ == "__main__":
    unittest.main()
