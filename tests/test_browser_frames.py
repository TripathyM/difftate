"""A question on a claim's video (#359, spec #355): the frame or the range of frames the reviewer
picked, as the page shows it, and the PNG of a paused frame with the reviewer's box drawn on it (the
model of web/frames.js). Node runs them; the video and canvas are fakes of the browser's."""
import json
import shutil
import unittest

from browser import DOCUMENT, run_js
from test_browser_claim_threads import CLAIMS, PAGE, claim_thread, poll

VIDEO = "/tmp/runs/1/e2e.webm"
BOX = {"x": 4, "y": 8, "w": 30, "h": 20}
# Claim 2 with a proof that links a video
ON_VIDEO = poll(claims={"problem": None, "claims": dict(CLAIMS["claims"], items=[
    dict(CLAIMS["claims"]["items"][1], proofs=[{"verdict": "PASS", "text": f"the e2e [video]({VIDEO})"}])])})
# A fake picture maker: the frame the page would draw on a canvas, said in words
MAKER = 'use.picture = async (a, at) => `png of ${a.media.path} at ${at}`;'


def frames(show, steps=""):
    return run_js("frames", f"{steps}\nconsole.log(JSON.stringify({show}));")


@unittest.skipUnless(shutil.which("node"), "needs node")
class FrameTime(unittest.TestCase):
    def test_a_time_shows_as_minutes_and_seconds_to_a_hundredth(self):
        self.assertEqual(frames('[0, 3.25, 59.999, 61.5, 754.04].map(m.frameTime)'),
                         ["0:00.00", "0:03.25", "1:00.00", "1:01.50", "12:34.04"])


@unittest.skipUnless(shutil.which("node"), "needs node")
class PickingFrames(unittest.TestCase):
    def test_a_paused_frame_is_a_range_from_it_to_itself_to_the_hundredth(self):
        self.assertEqual(frames('m.pickFrame(null, "start", 3.14159)'), {"start": 3.14, "end": 3.14})

    def test_pausing_again_and_marking_the_end_makes_a_range(self):
        self.assertEqual(frames('m.pickFrame(m.pickFrame(null, "start", 1), "end", 4.5)'), {"start": 1, "end": 4.5})

    def test_a_start_after_the_end_moves_the_end_with_it(self):
        self.assertEqual(frames('m.pickFrame({start: 1, end: 4.5}, "start", 6)'), {"start": 6, "end": 6})

    def test_an_end_before_the_start_moves_the_start_with_it(self):
        self.assertEqual(frames('m.pickFrame({start: 4, end: 4}, "end", 2)'), {"start": 2, "end": 2})

    def test_a_box_drawn_outside_the_range_widens_it_to_the_boxs_frame(self):
        self.assertEqual(frames('[m.withFrameAt({start: 1, end: 4.5}, 6), m.withFrameAt({start: 1, end: 4.5}, 0.5), m.withFrameAt({start: 1, end: 4.5}, 2)]'),
                         [{"start": 1, "end": 6}, {"start": 0.5, "end": 4.5}, {"start": 1, "end": 4.5}])


@unittest.skipUnless(shutil.which("node"), "needs node")
class FrameText(unittest.TestCase):
    def test_one_frame_shows_its_time(self):
        self.assertEqual(frames('m.frameText({start: 3.25, end: 3.25})'), "Frame 0:03.25")

    def test_a_range_shows_its_start_and_end(self):
        self.assertEqual(frames('m.frameText({start: 1, end: 64.5})'), "Frames 0:01.00–1:04.50")


@unittest.skipUnless(shutil.which("node"), "needs node")
class AskingOnAVideo(unittest.TestCase):
    def page(self, show, steps="", given=ON_VIDEO):
        setup = PAGE.replace("POLL", json.dumps(given))
        return run_js("page", f"{setup}\n{MAKER}\n{steps}\nconsole.log(JSON.stringify({show}));")

    def ask(self, mark, show="calls[0][2]", sent=True):
        return self.page(show, f'''
const proof = claim(2).proofs[0];
s = drafts.openAsk(s, proof.ask, {json.dumps(mark)});
s = drafts.typeIn(s, proof.ask.key, "What moves?");
{"await send(use, proof.ask.key);" if sent else ""}''')

    def test_a_proofs_video_takes_a_question_on_its_frames_for_that_proof(self):
        got = self.page("claim(2).proofs[0].parts.filter((p) => p.media).map((p) => p.ask?.key === claim(2).proofs[0].ask.key)")

        self.assertEqual(got, [True])

    def test_a_box_on_a_paused_frame_sends_the_frame_the_box_and_that_frame_as_the_picture(self):
        sent = self.ask({"path": VIDEO, "box": BOX, "frame": {"start": 3.25, "end": 3.25}, "at": 3.25})

        self.assertEqual({k: sent["claimAnchor"][k] for k in ("media", "box", "frame")},
                         {"media": {"path": VIDEO}, "box": BOX, "frame": {"start": 3.25, "end": 3.25}})
        self.assertEqual(sent["picture"], f"png of {VIDEO} at 3.25")

    def test_a_range_with_a_box_sends_the_frame_the_box_was_drawn_on(self):
        sent = self.ask({"path": VIDEO, "box": BOX, "frame": {"start": 1, "end": 4.5}, "at": 2})

        self.assertEqual(sent["picture"], f"png of {VIDEO} at 2")

    def test_a_range_with_no_box_sends_its_first_frame(self):
        sent = self.ask({"path": VIDEO, "frame": {"start": 1, "end": 4.5}})

        self.assertEqual((sent["claimAnchor"]["box"], sent["claimAnchor"]["frame"], sent["picture"]),
                         (None, {"start": 1, "end": 4.5}, f"png of {VIDEO} at 1"))

    def test_its_ask_box_says_the_frames_and_the_box(self):
        got = [self.ask(mark, "claim(2).proofs[0].box.mark", sent=False) for mark in (
            {"path": VIDEO, "box": BOX, "frame": {"start": 3.25, "end": 3.25}, "at": 3.25},
            {"path": VIDEO, "frame": {"start": 1, "end": 4.5}})]

        self.assertEqual(got, [f"With a box on {VIDEO}, Frame 0:03.25: 30×20 at 4, 8", f"On {VIDEO}, Frames 0:01.00–0:04.50"])

    def test_a_thread_on_a_video_shows_its_frame_time_or_range(self):
        threads = [claim_thread(id, "Long numbers") for id in ("one", "range", "plain")]
        threads[0]["claimAnchor"].update(media={"path": VIDEO}, box=BOX, picture="ab" * 32, frame={"start": 3.25, "end": 3.25})
        threads[1]["claimAnchor"].update(media={"path": VIDEO}, box=None, picture="ab" * 32, frame={"start": 1, "end": 4.5})

        got = self.page("claim(2).threads.map((t) => t.frame)", given=dict(ON_VIDEO, threads=threads))

        self.assertEqual(got, ["Frame 0:03.25", "Frames 0:01.00–0:04.50", ""])

    def test_a_box_on_a_video_thumbnail_says_its_frame_time(self):
        items = [dict(CLAIMS["claims"]["items"][1], thumbnail=VIDEO, proofs=[])]
        threads = [claim_thread("boxed", "Long numbers")]
        threads[0]["claimAnchor"].update(media={"path": VIDEO}, box=BOX, picture="ab" * 32, frame={"start": 1, "end": 4.5})

        got = self.page("claim(2).thumbnail.boxes", given=poll(threads, claims={"problem": None, "claims": dict(CLAIMS["claims"], items=items)}))

        self.assertEqual(got, [dict(BOX, frame="Frames 0:01.00–0:04.50")])

    def test_a_box_on_a_proof_s_video_shows_on_its_thumbnail_with_its_frame_time(self):
        threads = [claim_thread(id, "Long numbers") for id in ("range", "other")]
        threads[0]["claimAnchor"].update(media={"path": VIDEO}, box=BOX, picture="ab" * 32, frame={"start": 1, "end": 4.5})
        threads[1]["claimAnchor"].update(media={"path": "/tmp/runs/1/other.webm"}, box=BOX, picture="ab" * 32, frame={"start": 2, "end": 2})

        got = self.page("claim(2).proofs[0].parts.filter((p) => p.media).map((p) => p.boxes)", given=dict(ON_VIDEO, threads=threads))

        self.assertEqual(got, [[dict(BOX, frame="Frames 0:01.00–0:04.50")]], "only the boxes drawn on this video")


# The video dialog (draw_claims.js's openMedia) of a claim's video, in browser.py's DOCUMENT: press(text)
# presses its button; controls() is whether its video shows its controls
DIALOG = """
DOCUMENT
globalThis.IntersectionObserver = class { observe() {} unobserve() {} };
const dialog = document.getElementById("media-view");
dialog.showModal = () => { dialog.open = true; };
const on = { media: () => new Promise(() => {}), mark() {} };
const inDialog = () => all(document.getElementById("media-view-body"));
const video = () => inDialog().find((n) => n.tag === "video");
const open = () => { m.openMedia({ path: "VIDEO", kind: "video", ask: { key: "k" } }, on); video().pause = () => {}; };
const press = (text) => inDialog().find((n) => n.tag === "button" && n.textContent === text).click();
const controls = () => video().controls;
open();
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class DrawingABox(unittest.TestCase):
    def dialog(self, steps):
        script = DIALOG.replace("DOCUMENT", DOCUMENT).replace("VIDEO", VIDEO)
        return run_js("draw_claims", f"{script}\nconst seen = [];\n{steps}\nconsole.log(JSON.stringify(seen));")

    def test_the_video_has_no_controls_while_drawing_and_gets_them_back_after_clear(self):
        got = self.dialog('seen.push(controls()); press("Draw a box"); seen.push(controls()); press("Clear"); seen.push(controls());')

        self.assertEqual(got, [True, False, True])

    def test_the_controls_come_back_after_ask_and_when_the_dialog_opens_again(self):
        got = self.dialog('press("Draw a box"); press("Ask about these frames"); seen.push(controls()); '
                          'press("Draw a box"); open(); seen.push(controls());')

        self.assertEqual(got, [True, True])


# A playing 1280×720 video at 0:02.00, and a document whose canvas keeps what is drawn on it: its
# PNG is that, as JSON. picture(seconds, box) is framePicture's PNG, read back, then the video's state
FAKES = """
const drawn = [];
const video = {
  videoWidth: 1280, videoHeight: 720, readyState: 4, paused: false, seeked: null, _t: 2,
  get currentTime() { return this._t; },
  set currentTime(t) { this._t = t; this.readyState = 1; setTimeout(() => { this.readyState = 4; this.seeked?.(); }); },
  pause() { this.paused = true; },
  addEventListener(kind, f) { if (kind === "seeked") this.seeked = () => { this.seeked = null; f(); }; },
};
const canvas = {
  width: 0, height: 0,
  getContext: () => new Proxy({}, { get: (_, k) => (...a) => drawn.push([k, ...a.map((x) => (x === video ? "video" : x))]), set: () => true }),
  toBlob(f, type) {
    const png = new TextEncoder().encode(JSON.stringify({ type, size: [this.width, this.height], drawn }));
    setTimeout(() => f({ arrayBuffer: async () => png.buffer }));
  },
};
globalThis.document = { createElement: (tag) => (tag === "canvas" ? canvas : null) };
const picture = async (seconds, box) => {
  const png = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(await m.framePicture(video, seconds, box)), (c) => c.charCodeAt(0))));
  return { png, time: video.currentTime, paused: video.paused };
};
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class FramePicture(unittest.TestCase):
    def picture(self, call):
        return run_js("frames", f"{FAKES}\nconsole.log(JSON.stringify(await {call}));")

    def test_the_frame_at_a_time_is_a_png_of_the_video_at_its_own_size_with_no_box_for_none(self):
        shot = self.picture("picture(3.25, null)")

        self.assertEqual(shot["png"], {"type": "image/png", "size": [1280, 720], "drawn": [["drawImage", "video", 0, 0, 1280, 720]]})
        self.assertEqual((shot["time"], shot["paused"]), (3.25, True))

    def test_the_box_is_drawn_on_the_frame_the_video_is_paused_on_in_its_pixels(self):
        shot = self.picture("picture(2, {x: 100, y: 50, w: 300, h: 200})")

        self.assertEqual(shot["png"]["drawn"][1], ["strokeRect", 102, 52, 296, 196], "inside the box, 4 pixels wide")
        self.assertEqual((shot["time"], shot["paused"]), (2, True))


if __name__ == "__main__":
    unittest.main()
