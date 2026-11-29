"""What the reviewer wrote in the browser view and hasn't sent survives a reload (#280): web/drafts.js
keeps it in the browser's storage. Node runs it with a fake storage and a fake review API."""
import shutil
import unittest

from test_browser_drafts import Drafting

# A browser's storage, as localStorage is. Every change of the page goes through change(), as
# main.js's does, and reload() is a new page of the folder <at> in the same browser
STORED = """
const stored = new Map();
const storage = {
  get length() { return stored.size; },
  key: (i) => [...stored.keys()][i] ?? null,
  getItem: (key) => stored.get(key) ?? null,
  setItem: (key, text) => { stored.set(key, text); },
  removeItem: (key) => { stored.delete(key); },
};
let folder = "/repo";
const change = (next) => { drafts.keepDrafts(storage, folder, s.own.boxes, next.own.boxes); s = next; };
use.update = (does) => change(does(s));
const write = (key, text) => change(drafts.typeIn(s, key, text));
const pickLines = (...spots) => {
  change(drafts.dragStart(s, spots[0]));
  for (const to of spots.slice(1)) change(drafts.dragOver(s, to));
  change(drafts.dragEnd(s));
  return s.own.active;
};
const reload = (at = folder, from = storage) => {
  folder = at;
  s = st.polled(drafts.restoreDrafts(st.initialState(), from, at), first);
};
const text = (key) => drafts.boxOf(s, key).text;
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class Keeping(Drafting):
    def reloading(self, steps, show):
        from browser import answers
        return self.run_page(STORED + steps, show, first=answers())


class AfterAReload(Keeping):
    def test_a_draft_is_back_under_its_lines_with_its_text(self):
        got = self.reloading("""
write(pickLines(spot(5), spot(7)), "Why these three?");
reload();""", show="kept()")

        self.assertEqual(got, [["long.py", "new", 5, 7, "Why these three?"]])

    def test_another_folder_does_not_see_it_though_its_review_has_the_same_id(self):
        # a review's id is made of its branch and base alone, so two repos can share one
        got = self.reloading("""
const key = drafts.summaryKey(s.server.review.id);
write(key, "About this repo");
reload("/other");
const there = text(key);
reload("/repo");""", show="[there, text(key)]")

        self.assertEqual(got, ["", "About this repo"])

    def test_what_was_sent_cancelled_or_emptied_stays_gone_and_leaves_nothing_in_the_browser(self):
        got = self.reloading("""
const sent = pickLines(spot(5));
write(sent, "Sent");
await m.send(use, sent);
const cancelled = pickLines(spot(8));
write(cancelled, "Cancelled");
change(drafts.cancelDraft(s, cancelled));
const reply = drafts.replyKey("t1");
write(reply, "No");
write(reply, " \\n");
pickLines(spot(12));
change(drafts.showBoxTab(s, drafts.generalKey(s.server.review.id), "preview"));
const items = stored.size;
reload();""", show="[items, s.own.boxes]")

        self.assertEqual(got, [0, {}])

    def test_a_comment_the_api_took_is_not_back_after_a_reload_that_comes_before_the_next_poll(self):
        got = self.reloading("""
const key = pickLines(spot(5));
write(key, "Posted");
let inTheNewPage;
use.refresh = async () => {
  inTheNewPage = drafts.boxOf(drafts.restoreDrafts(st.initialState(), storage, folder), key).text;
};
await m.send(use, key);""", show="[calls.filter((c) => c[0] === 'POST').length, inTheNewPage]")

        self.assertEqual(got, [1, ""])

    def test_every_kind_of_box_is_back_and_a_draft_the_reviewer_closed_is_still_closed(self):
        got = self.reloading("""
const closed = pickLines(spot(5));
write(closed, "Later");
change(drafts.closeDraft(s, closed));
const keys = [drafts.replyKey("t1"), drafts.generalKey(s.server.review.id), drafts.summaryKey(s.server.review.id)];
keys.forEach((key, i) => write(key, `box ${i}`));
reload();""", show="[drafts.boxOf(s, closed).closed, keys.map(text)]")

        self.assertEqual(got, [True, ["box 0", "box 1", "box 2"]])


class ABrowserThatCannotKeep(Keeping):
    def test_a_browser_that_refuses_storage_or_holds_nonsense_still_shows_the_page_and_takes_text(self):
        got = self.reloading("""
const refuses = () => { throw new Error("blocked"); };
const blocked = { get length() { return refuses(); }, key: refuses, getItem: refuses, setItem: refuses, removeItem: refuses };
const key = drafts.replyKey("t1");
for (const none of [blocked, null]) {
  drafts.keepDrafts(none, folder, {}, drafts.typeIn(s, key, "typed").own.boxes);
  drafts.keepDrafts(none, folder, drafts.typeIn(s, key, "typed").own.boxes, {});
  reload(folder, none);
}
const empty = s.own.boxes;
write(key, "ok");
write(drafts.replyKey("t2"), "ok too");
const [first_item, second_item] = [...stored.keys()];
stored.set(first_item, "{not json");
stored.set(second_item, "null");
reload();""", show="[empty, s.own.boxes, s.server !== null]")

        self.assertEqual(got, [{}, {}, True])


class OtherTabs(Keeping):
    # What a browser tells a tab of another tab's change: here, of what <does> keeps
    ELSEWHERE = """
const elsewhere = (does) => {
  const before = new Map(stored);
  does();
  return [...new Set([...before.keys(), ...stored.keys()])]
    .map((key) => ({ key, oldValue: before.get(key) ?? null, newValue: stored.get(key) ?? null }))
    .filter((e) => e.oldValue !== e.newValue);
};
// The other tab keeps these boxes; this tab hears of it
const otherTab = (before, after) => {
  for (const e of elsewhere(() => drafts.keepDrafts(storage, folder, before.own.boxes, after.own.boxes))) {
    s = drafts.followOtherTab(s, folder, e);
  }
};
"""

    def test_what_another_tab_sent_or_threw_away_goes_here_too_so_it_is_not_sent_twice(self):
        got = self.reloading(self.ELSEWHERE + """
const key = drafts.replyKey("t1");
write(key, "Wh");
reload();
const loaded = s;
const typedThere = drafts.typeIn(loaded, key, "Why?");
otherTab(loaded, typedThere);
const followed = text(key);
otherTab(typedThere, drafts.boxTaken(typedThere, key));""", show="[followed, text(key), key in s.own.boxes]")

        self.assertEqual(got, ["Why?", "", False])

    def test_what_was_written_here_since_stays_whatever_another_tab_does(self):
        got = self.reloading(self.ELSEWHERE + """
const key = drafts.replyKey("t1");
write(key, "Both had this");
const there = s;
s = drafts.typeIn(s, key, "Only this tab has this");
otherTab(there, drafts.dropBox(there, key));
const stayed = text(key);
for (const e of [{ key: "difftate.theme", oldValue: null, newValue: "dark" }, { key: null, oldValue: null, newValue: null }]) {
  s = drafts.followOtherTab(s, folder, e);
}""", show="[stayed, Object.keys(s.own.boxes).length]")

        self.assertEqual(got, ["Only this tab has this", 1])

    def test_a_box_with_nothing_written_here_does_not_remove_what_another_tab_wrote_in_it(self):
        got = self.reloading("""
const key = drafts.replyKey("t1");
const here = s;
write(key, "From the other tab");
s = here;
change(drafts.showBoxTab(s, key, "preview"));
reload();""", show="text(key)")

        self.assertEqual(got, "From the other tab")


if __name__ == "__main__":
    unittest.main()
