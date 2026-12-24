// Draws the Conversation tab (conversation.js): the timeline of threads, and the box for a general
// thread under it. A thread's card and a box keep their nodes through a poll (draw_threads.js).

import { drawBox, drawThread } from "./draw_threads.js";
import { el, keptByKey, place, setText } from "./dom.js";

// The heading of a group of threads: "Open (3)"
const headings = keptByKey(() => {
  const node = el("h3", { class: "thread-group" });
  return { node, update: (label) => setText(node, label) };
});
const heading = (group) => headings(group.status, group.label);

/** The Conversation tab's model, drawn. on: draw_threads.js's. */
export function drawConversation({ groups, onlyFile, filterNote, empty, general }, on) {
  const chip = document.getElementById("only-file");
  chip.hidden = !onlyFile;
  setText(document.getElementById("only-file-text"), onlyFile?.text ?? "");
  setText(document.getElementById("needs-filter-text"), filterNote);
  document.getElementById("needs-filter").hidden = !filterNote;
  document.getElementById("no-threads").textContent = empty;
  document.getElementById("no-threads").hidden = !empty;
  place(document.getElementById("timeline"), groups.flatMap((g) => [heading(g), ...g.threads.map((t) => drawThread(t, on))]));
  place(document.getElementById("general"), [drawBox(general, on)]);
}
