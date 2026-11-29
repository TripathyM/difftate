// The browser view's unread threads: those the coding agent has answered, or failed on, since the
// reviewer last looked. DOM-free.

// The comment that says so: a Failed thread's last, which is the run's final progress note, else
// the coding agent's last reply
const newsAt = ({ state, comments }) => (state === "failed"
  ? comments.length - 1 : comments.findLastIndex((c) => c.author === "agent"));

/** The id of the comment of <thread> (as the API gives it) that the reviewer hasn't seen, or null.
 *  Only an open thread has one, and none once the reviewer has written after it, or has seen
 *  its comment <seen> (an id, or undefined) or a later one. */
export function unreadNews(thread, seen) {
  if (thread.status !== "open") return null;
  const at = newsAt(thread);
  if (at < 0 || thread.comments.slice(at + 1).some((c) => c.author === "reviewer")) return null;
  return thread.comments.findIndex((c) => c.id === seen) >= at ? null : thread.comments[at].id;
}

/** The name of the thread <id> of <review> among what was seen (the page state's own.seen). */
export const seenKey = (review, id) => JSON.stringify([review, id]);

/** unreadNews() for the threads of the review the page <state> shows: (thread) => id | null. */
export const unreadIn = ({ server, own }) => (thread) => unreadNews(thread, own.seen[seenKey(server.review.id, thread.id)]?.comment);

// What resolving or dismissing <thread> sees of it: what it has then. A queued note may become
// the next run's progress note, which would then count as seen; so may the note of a run still
// working (<was>: the thread as the poll before had it), which may yet say that the run failed
function seenByClosing(thread, was) {
  const counts = was?.state === "working" ? (c) => c.author !== "difftate" : (c) => c.kind !== "queued";
  return { comment: thread.comments.findLast(counts)?.id, closed: true };
}

/** <seen> after a poll's <threads> of <review> (<before>: those of the poll before, of the same
 *  review). Resolving or dismissing a thread counts as seeing what it has, so reopening it brings
 *  no dot back: that is recorded once, as the thread is first seen closed, so what comes later
 *  stays unread. <seen> itself when nothing changes. */
export function seenClosed(seen, review, threads, before = []) {
  const entries = threads.flatMap((t) => {
    const key = seenKey(review, t.id);
    const had = seen[key];
    if (t.status === "open") return had?.closed ? [[key, { comment: had.comment }]] : [];
    return had?.closed ? [] : [[key, seenByClosing(t, before.find((b) => b.id === t.id))]];
  });
  return entries.length ? { ...seen, ...Object.fromEntries(entries) } : seen;
}

// ---------- kept in the browser ----------

// One item for each thread, its name saying the folder, the review and the thread (as drafts.js
// does: two repos can have a review of the same id, at the same address); its text is what is
// seen of it, {comment (the id of the last one seen), closed (resolving or dismissing saw it, and
// it is not open since)}. One each, so a tab doesn't undo what was seen in another
const keyPrefix = (folder) => `difftate.seen:${JSON.stringify(folder)}:`;

// What a kept <text> says was seen, or null when it says nothing
function entryOf(text) {
  try {
    const { comment, closed } = JSON.parse(text);
    return typeof comment === "string" ? { comment, ...(closed && { closed: true }) } : null;
  } catch { return null; }
}

/** What <storage> keeps as seen in the reviews of <folder>, for the page state's own.seen. */
export function restoreSeen(storage, folder) {
  const prefix = keyPrefix(folder);
  const seen = {};
  try {
    for (let i = 0; i < storage.length; i++) {
      const name = storage.key(i);
      const entry = name.startsWith(prefix) ? entryOf(storage.getItem(name)) : null;
      if (entry) seen[name.slice(prefix.length)] = entry;
    }
  } catch { /* none to restore */ }
  return seen;
}

/** Keep in <storage> what changed from what was seen <before> to <after>, in <folder>'s reviews.
 *  Where it is refused, it lasts as long as the page. */
export function keepSeen(storage, folder, before, after) {
  if (before === after) return;
  for (const [key, entry] of Object.entries(after)) {
    if (before[key] === entry) continue;
    try { storage.setItem(keyPrefix(folder) + key, JSON.stringify(entry)); } catch { /* not kept */ }
  }
}

/** Another tab changed what the browser keeps (the storage event's {key, newValue}): <seen> with
 *  what it saw, or <seen> itself. */
export function followSeen(seen, folder, { key: name, newValue }) {
  const prefix = keyPrefix(folder);
  const entry = name?.startsWith(prefix) ? entryOf(newValue) : null;
  return entry ? { ...seen, [name.slice(prefix.length)]: entry } : seen;
}

// How long a reply is on screen before it counts as seen
const SEEN_MS = 1000;

/** Times what is on screen: a function to call, with the unread comments on screen now
 *  ([{thread, comment}], their ids), whenever that may have changed. saw(thread, comment) is
 *  called for one that stayed for a second. <timers>: as toasts.js's. */
export function seenTimes(timers, saw) {
  const running = new Map(); // a thread's comment on screen -> its timer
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
