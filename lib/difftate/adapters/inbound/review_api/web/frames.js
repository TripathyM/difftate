// A question on a claim's video (#359): the frame, or the range of frames, the reviewer picked by
// pausing it, and the PNG of a paused frame with the reviewer's box drawn on it.

/** <seconds> as m:ss.ss, to the hundredth: 75.5 is "1:15.50". */
export function frameTime(seconds) {
  const hundredths = Math.round(seconds * 100);
  const s = (hundredths % 6000) / 100;
  return `${Math.floor(hundredths / 6000)}:${s.toFixed(2).padStart(5, "0")}`;
}

const hundredth = (seconds) => Math.round(seconds * 100) / 100;

/** The reviewer paused the video at <seconds> and marked it as <which> ("start" or "end") of the
 *  frames the question is about, <frame> ({start, end} in seconds, or null for none yet): the new
 *  {start, end}, to the hundredth. One paused frame is start == end; a start past the end (or an
 *  end before the start) moves the other with it. */
export function pickFrame(frame, which, seconds) {
  const t = hundredth(seconds);
  return which === "start"
    ? { start: t, end: Math.max(t, frame?.end ?? t) }
    : { start: Math.min(t, frame?.start ?? t), end: t };
}

/** What a thread on a video says of its <frame> ({start, end}): "Frame 0:03.25" for one,
 *  "Frames 0:01.00–0:04.50" for a range, as the run prompt's Frame: and Frames: lines say it. */
export const frameText = ({ start, end }) => (start === end
  ? `Frame ${frameTime(start)}` : `Frames ${frameTime(start)}–${frameTime(end)}`);

// <video> paused and showing the frame at <seconds>: at once when it is there already
function pauseAt(video, seconds) {
  video.pause();
  if (Math.abs(video.currentTime - seconds) < 0.005 && video.readyState >= 2) return Promise.resolve();
  return new Promise((done) => {
    video.addEventListener("seeked", done, { once: true });
    video.currentTime = seconds;
  });
}

/** The PNG Blob the coding agent gets for a question on <video>: its frame at <seconds>, at the
 *  video's own size, with <box> ({x, y, w, h} in the video's pixels, or null for none) drawn on it.
 *  The video stays paused there. <doc>: the document to make the canvas in. */
export async function framePicture(video, seconds, box, doc = document) {
  await pauseAt(video, seconds);
  const canvas = doc.createElement("canvas");
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(video, 0, 0);
  if (box) {
    ctx.strokeStyle = "#ff3b30";
    ctx.lineWidth = Math.max(3, Math.round(canvas.width / 320));
    ctx.strokeRect(box.x, box.y, box.w, box.h);
  }
  return new Promise((done, failed) => canvas.toBlob((blob) => (blob ? done(blob) : failed(new Error("the frame can't be made a PNG"))), "image/png"));
}
