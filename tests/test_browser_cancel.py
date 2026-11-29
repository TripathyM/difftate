"""Cancel on a comment box with text asks first in the browser view (#280): web/drafts.js, with the
question in the page's model (page.js). Node runs it."""
import shutil
import unittest

from test_browser_drafts import Drafting

PAGE_MODEL = """
const { pageModel } = await import("{PAGE}");
const asked = () => pageModel(s).discardConfirm;
const cancel = (key) => { s = drafts.pressCancel(s, key); };
"""

QUESTION = {"text": "Discard what you wrote in this comment?", "yes": "Discard", "no": "Keep writing"}


@unittest.skipUnless(shutil.which("node"), "needs node")
class Cancelling(Drafting):
    def test_a_box_with_text_stays_while_the_page_asks(self):
        got = self.run_page(PAGE_MODEL + """
const key = drag(spot(5));
type(key, "Why?");
cancel(key);""", show="[asked(), kept(), st.dialogOpen(s)]")

        self.assertEqual(got, [QUESTION, [["long.py", "new", 5, 5, "Why?"]], True])

    def test_discard_throws_the_box_away_and_keep_writing_leaves_it_as_it_was(self):
        got = self.run_page(PAGE_MODEL + """
const key = drag(spot(5));
type(key, "Why?");
cancel(key);
s = drafts.keepWriting(s);
const stayed = [asked(), kept(), st.dialogOpen(s)];
cancel(key);
s = drafts.discard(s);""", show="[stayed, [asked(), kept(), st.dialogOpen(s)]]")

        self.assertEqual(got, [[None, [["long.py", "new", 5, 5, "Why?"]], False], [None, [], False]])

    def test_a_box_with_nothing_written_goes_at_once(self):
        got = self.run_page(PAGE_MODEL + """
const key = drag(spot(5));
type(key, " \\n ");
cancel(key);""", show="[asked(), kept(), st.dialogOpen(s)]")

        self.assertEqual(got, [None, [], False])

    def test_a_checkout_takes_the_question_away_with_its_box(self):
        from browser import answers
        other = answers()
        other["review"] = dict(other["review"], id="other-12345678", branch="other")

        got = self.run_page(PAGE_MODEL + """
const key = drag(spot(5));
type(key, "Mine");
cancel(key);
s = st.polled(s, other);
const there = [asked(), st.dialogOpen(s)];
s = st.polled(s, first);""", show="[there, asked(), kept()]", other=other, first=answers())

        self.assertEqual(got, [[None, False], None, [["long.py", "new", 5, 5, "Mine"]]])


if __name__ == "__main__":
    unittest.main()
