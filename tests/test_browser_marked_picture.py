"""A box on a claim's screenshot in the browser view's Claims tab (#358, spec #355): the box the
reviewer drags, Ask with it, the marked picture sent with the question, the boxes of a claim's
threads on its thumbnail, and the picture in the thread (the models of web/claims.js, drafts.js and
actions.js). Node runs them, with answers shaped like the released transcript."""
import json
import shutil
import unittest

from browser import run_js
from test_browser_claim_threads import CLAIMS, PAGE, claim_thread, poll

THUMB = CLAIMS["claims"]["items"][0]["thumbnail"]  # claim 1's: /tmp/runs/greet.png
BOX = {"x": 20, "y": 40, "w": 100, "h": 50}
# A fake picture maker: what the page would draw on a canvas, said in words
MAKER = 'use.picture = async (a) => `png of ${a.media.path} with ${JSON.stringify(a.box)}`;'


@unittest.skipUnless(shutil.which("node"), "needs node")
class MarkedPicture(unittest.TestCase):
    def page(self, show, steps="", given=None):
        setup = PAGE.replace("POLL", json.dumps(given or poll()))
        return run_js("page", f"{setup}\n{MAKER}\n{steps}\nconsole.log(JSON.stringify({show}));")

    def claims(self, show):
        return run_js("claims", f"console.log(JSON.stringify({show}));")

    def test_the_box_dragged_is_in_pixels_of_the_picture_whichever_way_it_is_dragged(self):
        # Shown at 200×100, the picture is 400×200
        got = self.claims("[m.boxIn([10, 20], [60, 45], [200, 100], [400, 200]), m.boxIn([60, 45], [10, 20], [200, 100], [400, 200])]")

        self.assertEqual(got, [BOX, BOX])

    def test_a_box_dragged_past_the_picture_stops_at_its_edge_and_a_click_is_no_box(self):
        got = self.claims("[m.boxIn([-5, -5], [300, 10], [200, 100], [400, 200]), m.boxIn([10, 10], [10, 10], [200, 100], [400, 200])]")

        self.assertEqual(got, [{"x": 0, "y": 0, "w": 400, "h": 20}, None])

    def test_the_thumbnail_and_a_proofs_picture_mark_for_their_claim_and_proof(self):
        items = [dict(CLAIMS["claims"]["items"][0], proofs=[{"verdict": "PASS", "text": "the page [shot](/tmp/runs/1/a.png), [log](/tmp/run.webm)"}])]
        given = poll(claims={"problem": None, "claims": dict(CLAIMS["claims"], items=items)})

        got = self.page("[claim(1).thumbnail.ask.key === claim(1).ask.key, claim(1).proofs[0].parts.filter((p) => p.media).map((p) => p.ask?.key === claim(1).proofs[0].ask.key)]",
                        given=given)

        self.assertEqual(got, [True, [True, True]], "a video takes a question on its frames (#359)")

    def test_ask_with_a_box_sends_the_media_the_box_and_the_marked_picture(self):
        calls = self.page("calls", f'''
s = drafts.openAsk(s, claim(1).ask, {{ path: "{THUMB}", box: {json.dumps(BOX)} }});
s = drafts.typeIn(s, claim(1).ask.key, "Why this word?");
await send(use, claim(1).ask.key);''')

        self.assertEqual(calls[0][2]["claimAnchor"]["media"], {"path": THUMB})
        self.assertEqual(calls[0][2]["claimAnchor"]["box"], BOX)
        self.assertEqual(calls[0][2]["picture"], f"png of {THUMB} with {json.dumps(BOX, separators=(',', ':'))}")

    def test_a_picture_that_cant_be_drawn_is_said_in_the_box_and_nothing_is_sent(self):
        got = self.page("[calls, claim(1).box.error]", f'''
use.picture = async () => {{ throw new Error("the picture is gone"); }};
s = drafts.openAsk(s, claim(1).ask, {{ path: "{THUMB}", box: {json.dumps(BOX)} }});
s = drafts.typeIn(s, claim(1).ask.key, "Why?");
await send(use, claim(1).ask.key);''')

        self.assertEqual(got, [[], f"Can't draw the box on {THUMB}: the picture is gone"])

    def test_its_box_says_what_it_is_marked_on_and_a_plain_ask_sends_no_picture(self):
        got = self.page("[claim(1).box.mark, calls[0][2].picture ?? null, calls[0][2].claimAnchor.box ?? null]", f'''
s = drafts.openAsk(s, claim(1).ask, {{ path: "{THUMB}", box: {json.dumps(BOX)} }});
const shown = claim(1).box.mark;
s = drafts.typeIn(s, claim(2).ask.key, "Plain");
s = drafts.openAsk(s, claim(2).ask);
s = drafts.typeIn(s, claim(2).ask.key, "Plain");
await send(use, claim(2).ask.key);''')

        self.assertEqual(got, [f"With a box on {THUMB}: 100×50 at 20, 40", None, None])

    def test_a_claims_thumbnail_shows_the_boxes_of_its_threads_on_that_picture(self):
        marked = dict(media={"path": THUMB}, box=BOX, picture="ab" * 32)
        threads = [claim_thread("on-thumb", "Greets in an f-string"), claim_thread("plain", "Greets in an f-string")]
        threads[0]["claimAnchor"].update(marked)
        threads.append(claim_thread("old-run", "Greets in an f-string"))
        threads[2]["claimAnchor"].update(dict(marked, media={"path": "/tmp/runs/0/greet.png"}))

        got = self.page("claim(1).thumbnail.boxes", given=poll(threads))

        self.assertEqual(got, [BOX])

    def test_a_thread_with_a_marked_picture_shows_it_outdated_or_not(self):
        threads = [claim_thread("marked", "Greets in an f-string"), claim_thread("gone", "A title no claim has now", outdated=True),
                   claim_thread("plain", "Greets in an f-string")]
        for t in threads[:2]:
            t["claimAnchor"].update(media={"path": THUMB}, box=BOX, picture="ab" * 32)

        got = self.page("[claim(1).threads.map((t) => [t.id, t.picture]), tab().gone.map((t) => [t.id, t.picture])]",
                        given=poll(threads))

        self.assertEqual(got, [[["marked", True], ["plain", False]], [["gone", True]]])


if __name__ == "__main__":
    unittest.main()
