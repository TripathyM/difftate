"""A question on a claim's video (#359, spec #355): the frame or the range of frames the reviewer
picked, as the page shows it, and the PNG of a paused frame with the reviewer's box drawn on it (the
model of web/frames.js). Node runs them; the video and canvas are fakes of the browser's."""
import shutil
import unittest

from browser import run_js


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


@unittest.skipUnless(shutil.which("node"), "needs node")
class FrameText(unittest.TestCase):
    def test_one_frame_shows_its_time(self):
        self.assertEqual(frames('m.frameText({start: 3.25, end: 3.25})'), "Frame 0:03.25")

    def test_a_range_shows_its_start_and_end(self):
        self.assertEqual(frames('m.frameText({start: 1, end: 64.5})'), "Frames 0:01.00–1:04.50")


# A playing 1280×720 video at 0:02.00 and a canvas that keeps what is drawn on it; its toBlob gives
# {type, size: [w, h], drawn}. picture(seconds, box) is framePicture's Blob, then the video's state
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
  getContext: () => new Proxy({}, { get: (_, k) => (k in ctx ? ctx[k] : (...a) => drawn.push([k, ...a.map((x) => (x === video ? "video" : x))])), set: (_, k, v) => { ctx[k] = v; return true; } }),
  toBlob(f, type) { setTimeout(() => f({ type, size: [this.width, this.height], drawn })); },
};
const ctx = {};
const doc = { createElement: (tag) => (tag === "canvas" ? canvas : null) };
const picture = async (seconds, box) => {
  const blob = await m.framePicture(video, seconds, box, doc);
  return { blob, time: video.currentTime, paused: video.paused };
};
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class FramePicture(unittest.TestCase):
    def picture(self, call):
        return run_js("frames", f"{FAKES}\nconsole.log(JSON.stringify(await {call}));")

    def test_the_frame_at_a_time_is_a_png_of_the_video_at_its_own_size(self):
        shot = self.picture("picture(3.25, null)")

        self.assertEqual(shot["blob"], {"type": "image/png", "size": [1280, 720], "drawn": [["drawImage", "video", 0, 0]]})
        self.assertEqual((shot["time"], shot["paused"]), (3.25, True))

    def test_the_box_is_drawn_on_the_frame_in_the_videos_pixels(self):
        shot = self.picture("picture(2, {x: 100, y: 50, w: 300, h: 200})")

        self.assertEqual(shot["blob"]["drawn"], [["drawImage", "video", 0, 0], ["strokeRect", 100, 50, 300, 200]])


if __name__ == "__main__":
    unittest.main()
