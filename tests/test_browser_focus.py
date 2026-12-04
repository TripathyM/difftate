"""The browser view reports the reviewer's focus (#330): the file at the reading position of Files
changed, or none on Conversation, away from the page, or idle for 3 minutes; sent only when it
changes, one call at a time (web/focus.js). Node runs it with fake timers and a fake review API."""
import json
import shutil
import unittest

from browser import run_js

# Fake timers: fire() runs the timer due now, as the page's setTimeout would
TIMERS = """
const due = new Map(); let next = 0;
const timers = { set: (does, ms) => { due.set(++next, { does, ms }); return next; }, clear: (t) => due.delete(t) };
const pending = () => [...due.values()].map((t) => t.ms);
const fire = () => { for (const [id, t] of [...due]) { due.delete(id); t.does(); } };
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class TheFocusReports(unittest.TestCase):
    def sent(self, steps, here=True):
        """What the page told the watcher (each file or null), after <steps> on a reporter made with
        the page shown and focused (<here>)."""
        return run_js("focus", f"""{TIMERS}
const sent = [];
const focus = m.focusReports((file) => sent.push(file), timers, {json.dumps(here)});
{steps}
console.log(JSON.stringify(sent));""")

    def test_it_sends_the_file_at_the_reading_position_only_when_it_changes(self):
        self.assertEqual(self.sent('focus.at("app.py"); focus.at("app.py"); focus.at("lib.py"); focus.at("lib.py");'),
                         ["app.py", "lib.py"])

    def test_conversation_is_none(self):
        self.assertEqual(self.sent('focus.at("app.py"); focus.at(null);'), ["app.py", None])

    def test_leaving_the_page_is_none_and_the_next_key_scroll_or_click_sends_the_file_again(self):
        self.assertEqual(self.sent('focus.at("app.py"); focus.away(); focus.at("app.py"); focus.active();'),
                         ["app.py", None, "app.py"])

    def test_three_minutes_with_nothing_done_is_none(self):
        got = run_js("focus", f"""{TIMERS}
const sent = [];
const focus = m.focusReports((file) => sent.push(file), timers, true);
focus.at("app.py");
focus.active();
const waiting = pending();
fire();
const idle = [...sent];
focus.active();
console.log(JSON.stringify([waiting, idle, sent]));""")

        self.assertEqual(got, [[180000], ["app.py", None], ["app.py", None, "app.py"]])

    def test_a_page_opened_away_sends_none_until_the_reviewer_does_something(self):
        self.assertEqual(self.sent('focus.at("app.py"); focus.active();', here=False), [None, "app.py"])

    def test_the_calls_go_one_at_a_time_in_order_and_a_failed_one_does_not_stop_the_next(self):
        got = run_js("focus", """
const calls = [], waiting = [];
const api = (method, path, payload) => { calls.push([method, path, payload]);
  return new Promise((resolve, reject) => waiting.push({ resolve, reject })); };
const send = m.oneAtATime(api);
const tick = () => new Promise((r) => setTimeout(r));
send("app.py"); send(null);
await tick();
const first = calls.length;
waiting[0].reject(new Error("409"));
await tick();
console.log(JSON.stringify([first, calls]));""")

        self.assertEqual(got, [1, [["PUT", "/api/focus", {"file": "app.py"}], ["PUT", "/api/focus", {"file": None}]]])


if __name__ == "__main__":
    unittest.main()
