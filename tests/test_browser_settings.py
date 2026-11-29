"""The browser view's settings (#262): the diff's layout and the theme, which follows the system until the
reviewer picks one, kept in the browser (web/settings.js, with the page's model). Node runs it,
with a fake browser storage."""
import json
import shutil
import unittest

from browser import answers, run_js

# A browser's storage, as localStorage is, and a reload: a new page state with what was kept
PAGE = """
import * as st from "{STATE}";
import * as page from "{PAGE}";
const stored = new Map();
const storage = {
  getItem: (key) => (stored.has(key) ? stored.get(key) : null),
  setItem: (key, value) => stored.set(key, String(value)),
  removeItem: (key) => stored.delete(key),
};
const open = (kept = m.readSettings(storage)) => st.initialState("files", kept);
let s = open();
const change = (next) => { m.keepSettings(storage, s.own.settings, next.own.settings); s = next; };
const reload = () => { s = open(); };
const shown = () => page.pageModel(s).settings;
const pressed = () => shown().themes.filter((t) => t.current).map((t) => t.text).join();
const theme = () => { const t = shown(); return [t.theme, pressed(), t.flip.to, t.flip.icon]; };
const layout = () => shown().layouts.find((l) => l.current).layout;"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class Settings(unittest.TestCase):
    def run_page(self, steps, show):
        return run_js("settings", f"""
{PAGE}
{steps}
console.log(JSON.stringify({show}));""")


class TheTheme(Settings):
    def test_by_default_the_theme_follows_the_system_and_the_switch_offers_the_other_one(self):
        got = self.run_page("""
const light = theme();
change(st.systemTheme(s, true));""", show="[light, theme()]")

        # (the theme the page forces, null: none; the pressed choice; the switch's theme and icon)
        self.assertEqual(got, [[None, "System", "dark", "moon"], [None, "System", "light", "sun"]])

    def test_the_choices_are_system_light_and_dark(self):
        self.assertEqual(self.run_page("", show="shown().themes.map((t) => t.text)"), ["System", "Light", "Dark"])

    def test_the_switch_shows_the_other_theme_which_then_no_longer_follows_the_system(self):
        got = self.run_page("""
change(m.switchTheme(s));
const switched = theme();
change(st.systemTheme(s, true));
const systemDark = theme();
change(m.switchTheme(s));""", show="[switched, systemDark, theme()]")

        # Sun or moon leaves System: Light or Dark is the pressed choice from then on
        self.assertEqual(got, [["dark", "Dark", "light", "sun"], ["dark", "Dark", "light", "sun"],
                               ["light", "Light", "dark", "moon"]])

    def test_light_and_dark_hold_whatever_the_system_says_and_system_follows_it_again(self):
        got = self.run_page("""
change(m.setTheme(s, "light"));
change(st.systemTheme(s, true));
const light = theme();
change(m.setTheme(s, "dark"));
const dark = theme();
change(m.setTheme(s, null));""", show="[light, dark, theme()]")

        self.assertEqual(got, [["light", "Light", "dark", "moon"], ["dark", "Dark", "light", "sun"],
                               [None, "System", "light", "sun"]])

    def test_picking_the_theme_on_screen_already_presses_that_choice(self):
        # #288: the system is light, and the reviewer picks Light: the pressed choice moves
        got = self.run_page("""change(m.setTheme(s, "light"));""", show="theme().slice(0, 2)")

        self.assertEqual(got, ["light", "Light"])

    def test_the_switch_says_what_it_does(self):
        self.assertEqual(self.run_page("", show="shown().flip.text"), "Switch to the dark theme")


class KeptInTheBrowser(Settings):
    def test_a_chosen_theme_and_layout_are_there_after_a_reload(self):
        got = self.run_page("""
change(m.switchTheme(s));
change(st.setLayout(s, "split"));
reload();""", show="[theme()[0], layout()]")

        self.assertEqual(got, ["dark", "split"])

    def test_a_picked_theme_is_there_after_a_reload_and_so_is_system_again(self):
        got = self.run_page("""
change(m.setTheme(s, "dark"));
reload();
const dark = theme().slice(0, 2);
change(m.setTheme(s, null));
reload();""", show="[dark, theme().slice(0, 2)]")

        self.assertEqual(got, [["dark", "Dark"], [None, "System"]])

    def test_a_theme_kept_by_the_follow_the_system_checkbox_is_still_the_pick(self):
        # What the page with the checkbox kept: the theme's text when unticked, nothing when ticked
        got = self.run_page("""
const ticked = pressed();
stored.set("difftate.theme", "dark");
reload();""", show="[ticked, theme().slice(0, 2)]")

        self.assertEqual(got, ["System", ["dark", "Dark"]])

    def test_a_choice_in_one_tab_does_not_undo_what_another_tab_chose(self):
        got = self.run_page("""
const first = s;                     // two tabs, both opened before either chose
change(m.switchTheme(s));            // the second tab picks dark
s = first;
change(st.setLayout(s, "split"));    // then the first one picks split
reload();""", show="[theme()[0], layout()]")

        self.assertEqual(got, ["dark", "split"])

    def test_with_nothing_kept_or_something_unknown_the_diff_is_unified_and_the_theme_follows(self):
        got = self.run_page("""
const nothing = [layout(), theme()[0]];
stored.set("difftate.layout", "three-way");
stored.set("difftate.theme", "sepia");
reload();""", show="[nothing, [layout(), theme()[0]]]")

        self.assertEqual(got, [["unified", None], ["unified", None]])

    def test_a_browser_that_refuses_storage_still_shows_the_page_and_takes_choices(self):
        got = self.run_page("""
const refuses = () => { throw new Error("SecurityError"); };
const none = { getItem: refuses, setItem: refuses, removeItem: refuses };
const got = [];
for (const broken of [none, null]) {
  s = open(m.readSettings(broken));
  const before = s.own.settings;
  s = m.switchTheme(st.setLayout(s, "split"));
  m.keepSettings(broken, before, s.own.settings);
  got.push([layout(), theme()[0]]);
}""", show="got")

        self.assertEqual(got, [["split", "dark"], ["split", "dark"]])


class SettingsAndPolls(Settings):
    def test_the_page_has_its_settings_before_the_first_answers_and_a_poll_keeps_them(self):
        other = answers()
        other["review"] = dict(other["review"], id="other-12345678", branch="other")

        got = self.run_page(f"""
change(m.switchTheme(st.setLayout(s, "split")));
const loading = [layout(), theme()[0]];
s = st.polled(st.polled(s, {json.dumps(answers())}), {json.dumps(other)});""",
                            show="[loading, [layout(), theme()[0]]]")

        self.assertEqual(got, [["split", "dark"], ["split", "dark"]])


if __name__ == "__main__":
    unittest.main()
