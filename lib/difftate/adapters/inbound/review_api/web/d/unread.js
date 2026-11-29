// Layout D's unread threads: those the coding agent has answered, or failed on, since the
// reviewer last looked. DOM-free.

// The comment that says so: a Failed thread's last, which is the run's final progress note, else
// the coding agent's last reply
const newsAt = ({ state, comments }) => (state === "failed"
  ? comments.length - 1 : comments.findLastIndex((c) => c.author === "agent"));

/** The id of the comment of <thread> (as the API gives it) that the reviewer hasn't seen, or null.
 *  Only an open thread has one, and none once the reviewer has written after it, or has seen
 *  <seen> (the id of a comment, or undefined) or a later one. */
export function unreadNews(thread, seen) {
  if (thread.status !== "open") return null;
  const at = newsAt(thread);
  if (at < 0 || thread.comments.slice(at + 1).some((c) => c.author === "reviewer")) return null;
  return thread.comments.findIndex((c) => c.id === seen) >= at ? null : thread.comments[at].id;
}

/** The name of the thread <id> of <review> among what was seen (the page state's own.seen). */
export const seenKey = (review, id) => JSON.stringify([review, id]);

/** unreadNews() for the threads of the review the page <state> shows: (thread) => id | null. */
export const unreadIn = ({ server, own }) => (thread) => unreadNews(thread, own.seen[seenKey(server.review.id, thread.id)]);

/** <seen> with every resolved or dismissed thread among <threads> of <review> seen to its end:
 *  resolving or dismissing a thread counts as seeing it, so reopening it brings no dot back.
 *  <seen> itself when that says nothing new. */
export function seenClosed(seen, review, threads) {
  const news = threads.filter((t) => t.status !== "open" && t.comments.some((c) => c.author !== "reviewer"))
    // A queued note may become the next run's progress note, which would then count as seen
    .map((t) => [seenKey(review, t.id), t.comments.findLast((c) => c.kind !== "queued")?.id])
    .filter(([key, comment]) => comment && seen[key] !== comment);
  return news.length ? { ...seen, ...Object.fromEntries(news) } : seen;
}

// ---------- kept in the browser ----------

// One item for each thread, its name saying the folder, the review and the thread (as drafts.js
// does: two repos can have a review of the same id, at the same address); its text is the id of
// the comment seen. One each, so a tab doesn't undo what was seen in another
const keyPrefix = (folder) => `difftate.seen:${JSON.stringify(folder)}:`;

/** What <storage> keeps as seen in the reviews of <folder>, for the page state's own.seen. */
export function restoreSeen(storage, folder) {
  const prefix = keyPrefix(folder);
  const seen = {};
  try {
    for (let i = 0; i < storage.length; i++) {
      const name = storage.key(i);
      if (name.startsWith(prefix)) seen[name.slice(prefix.length)] = storage.getItem(name);
    }
  } catch { /* none to restore */ }
  return seen;
}

/** Keep in <storage> what changed from what was seen <before> to <after>, in <folder>'s reviews.
 *  Where it is refused, it lasts as long as the page. */
export function keepSeen(storage, folder, before, after) {
  if (before === after) return;
  for (const [key, comment] of Object.entries(after)) {
    if (before[key] === comment) continue;
    try { storage.setItem(keyPrefix(folder) + key, comment); } catch { /* not kept */ }
  }
}

/** Another tab changed what the browser keeps (the storage event's {key, newValue}): <seen> with
 *  what it saw, or <seen> itself. */
export function followSeen(seen, folder, { key: name, newValue }) {
  const prefix = keyPrefix(folder);
  if (!name?.startsWith(prefix) || newValue === null) return seen;
  return { ...seen, [name.slice(prefix.length)]: newValue };
}

// How long a reply is on screen before it counts as seen
const SEEN_MS = 1000;

/** Times what is on screen: a function to call, with the unread comments on screen now
 *  ([{thread, comment}], their ids), whenever that may have changed. saw(thread, comment) is
 *  called for one that stayed for a second. <timers>: as toasts.js's. */
export function seenTimes(timers, saw) {
  const running = new Map(); // seenKey(thread, comment) -> its timer
  return (shown) => {
    const now = new Map(shown.map((s) => [JSON.stringify([s.thread, s.comment]), s]));
    for (const [key, timer] of running) {
      if (now.has(key)) continue;
      timers.clear(timer);
      running.delete(key);
    }
    for (const [key, { thread, comment }] of now) {
      if (!running.has(key)) running.set(key, timers.set(() => saw(thread, comment), SEEN_MS));
    }
  };
}
