// A marked picture (GLOSSARY.md): a claim's picture with the box the reviewer drew on it, made on a
// canvas as a PNG for the coding agent. It takes anything a canvas draws, so a video paused on a
// frame can be marked the same way.

const STROKE = "#e5534b";

/** <source> (an <img>, or a <video> paused on a frame) at its own <width> × <height>, with <box>
 *  ({x, y, w, h}, in its pixels; null for none: a video's frame may have none) drawn on it: a promise of the PNG, in base64 as POST /api/threads
 *  takes it. */
export async function markedPng(source, width, height, box) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const g = canvas.getContext("2d");
  g.drawImage(source, 0, 0, width, height);
  if (box) {
    const line = Math.max(2, Math.round(Math.min(width, height) / 200));
    g.lineWidth = line;
    g.strokeStyle = STROKE;
    // Inside the box, so the stroke covers none of what is outside it
    g.strokeRect(box.x + line / 2, box.y + line / 2, Math.max(box.w - line, 1), Math.max(box.h - line, 1));
  }
  const png = await new Promise((done, failed) => canvas.toBlob((b) => (b ? done(b) : failed(new Error("the browser made no PNG"))), "image/png"));
  const bytes = new Uint8Array(await png.arrayBuffer());
  let text = "";
  for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(text);
}

/** The picture at the address <src>, loaded: a promise of the <img>. */
export async function loadedPicture(src) {
  const img = new Image();
  img.src = src;
  await img.decode();
  return img;
}
