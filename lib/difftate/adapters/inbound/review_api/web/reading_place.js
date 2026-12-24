// Where the window goes after a draw of the browser view, so that the reviewer keeps their
// reading place: each tab's when they return to it, and on Files changed their line through a
// change that moves the diff's lines. What a link, a label or another view asks for by name
// scrolls after the draw, and so wins. DOM-free: main.js reads the places and scrolls
// (draw_files.js).

/** A function to call before each draw, with what it is to show ({review, view, tab,
 *  hideComments, layout}, or null with no review yet) and here(), which reads the place still on
 *  screen (asked only when it is wanted). It gives where the window goes after the draw: "top",
 *  a place here() gave, or null to leave it. */
export function readingPlaces() {
  let shown = null;
  let kept = {}; // tab -> the place it was left at
  return (next, here) => {
    const was = shown;
    shown = next;
    if (!was || !next) return null;
    if (next.review !== was.review) {
      kept = {};
      return "top";
    }
    // Another view has other files: a place on Files changed in the last one says nothing of this
    // one. The Conversation tab's threads are the same
    const sameView = next.view === was.view;
    if (!sameView) delete kept.files;
    if (next.tab !== was.tab) {
      if (sameView || was.tab !== "files") kept[was.tab] = here();
      return kept[next.tab] ?? "top";
    }
    const moved = next.tab === "files" && (next.hideComments !== was.hideComments || next.layout !== was.layout);
    return moved && sameView ? here() : null;
  };
}
