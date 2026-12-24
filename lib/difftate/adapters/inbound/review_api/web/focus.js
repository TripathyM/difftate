// What the browser view tells the watcher of the reviewer's focus (PUT /api/focus): the file at the
// reading position of Files changed, or none, for the time per file. DOM-free: main.js gives it the
// page's events.

// How long with no key, scroll or click before the reviewer is idle
export const IDLE_MS = 3 * 60 * 1000;

/** The focus reports: send(file or null) is called each time what the reviewer has open changes.
 *  <timers>: {set(does, ms), clear(timer)}. <here>: whether the page is shown and focused as it
 *  opens. Tell it at(file): the file at the reading position now (null: none, as on Conversation);
 *  active(): a key, scroll or click; away(): the page was hidden or lost the focus. */
export function focusReports(send, timers, here) {
  let file = null, sent, idle = null;
  const report = () => {
    const now = here ? file : null;
    if (now === sent) return;
    sent = now;
    send(now);
  };
  const leave = () => {
    here = false;
    timers.clear(idle);
    report();
  };
  const restart = () => {
    timers.clear(idle);
    idle = timers.set(leave, IDLE_MS);
  };
  if (here) restart();
  return {
    at(path) {
      file = path ?? null;
      report();
    },
    active() {
      here = true;
      restart();
      report();
    },
    away: leave,
  };
}

/** A send for focusReports over the page's <api>: each report after the one before has answered,
 *  so the watcher keeps them in order. A failed one is dropped: the next change reports again. */
export function oneAtATime(api) {
  let last = Promise.resolve();
  return (file) => {
    last = last.then(() => api("PUT", "/api/focus", { file })).catch(() => {});
  };
}
