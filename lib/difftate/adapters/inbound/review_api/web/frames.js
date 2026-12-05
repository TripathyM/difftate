// A question on a claim's video (#359): the frame, or the range of frames, the reviewer picked by
// pausing it, and the PNG of a paused frame with the reviewer's box drawn on it.

import { markedPng } from "./marked_picture.js";

/** <seconds> as m:ss.ss, to the hundredth: 75.5 is "1:15.50". */
export function frameTime(seconds) {
  const hundredths = Math.round(seconds * 100);
  const s = (hundredths % 6000) / 100;
  return `${Math.floor(hundredths / 6000)}:${s.toFixed(2).padStart(5, "0")}`;
}

/** <seconds> to the hundredth, as a frame time is kept. */
export const hundredth = (seconds) => Math.round(seconds * 100) / 100;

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

/** <frame> ({start, end}) grown to hold the time <at> of the frame a box was drawn on, so the
 *  picture is one of the frames the question names. */
export const withFrameAt = ({ start, end }, at) => ({ start: Math.min(start, at), end: Math.max(end, at) });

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

/** The marked picture (GLOSSARY.md) of a question on <video>: its frame at <seconds>, at the
 *  video's own size, with <box> ({x, y, w, h} in the video's pixels, or null for none) drawn on
 *  it, a promise of the PNG in base64 (marked_picture.js's markedPng). The video stays paused
 *  there. */
export async function framePicture(video, seconds, box) {
  await pauseAt(video, seconds);
  return markedPng(video, video.videoWidth, video.videoHeight, box);
}

/** The video at the address <src>, loaded far enough to show a frame: a promise of the <video>. */
export function loadedVideo(src) {
  const video = document.createElement("video");
  video.muted = true;
  video.preload = "auto";
  return new Promise((done, failed) => {
    video.addEventListener("loadeddata", () => done(video), { once: true });
    video.addEventListener("error", () => failed(new Error("the video can't be played")), { once: true });
    video.src = src;
  });
}
