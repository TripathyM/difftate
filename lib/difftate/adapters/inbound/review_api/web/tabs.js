// The browser view's tabs, Claims (only with a claims.md), Conversation and Files changed: which one a
// review opens on, and what needs the reviewer. DOM-free.

const TABS = ["claims", "conversation", "files"];

/** Whether the folder has a claims.md, by what GET /api/claims answered (<answer>): its claims, or
 *  why they can't be read. */
export const hasClaims = (answer) => Boolean(answer?.claims || answer?.problem);

/** Whether <thread> needs the reviewer: it is open, and replied or failed. */
export const needsYou = (thread) => thread.status === "open" && (thread.state === "replied" || thread.state === "failed");
/** How many of <threads> need the reviewer. */
export const needingYou = (threads) => threads.filter(needsYou).length;

/** The tab a review opens on, and why: {tab: "claims"|"conversation"|"files", why}. <address>: the tab
 *  the page's address names, or null; it wins, with nothing to say. With a claims.md (<claims>,
 *  GET /api/claims's answer) the verifier's evidence comes before the code and the threads. */
export function firstTab(address, threads, claims) {
  if (address) return { tab: address, why: "" };
  if (hasClaims(claims)) return { tab: "claims", why: "Opened on Claims: the verifier's claims come first." };
  const waiting = needingYou(threads);
  if (!waiting) return { tab: "files", why: "Opened on Files changed: no open thread is replied or failed." };
  const who = waiting === 1 ? "1 thread needs" : `${waiting} threads need`;
  return { tab: "conversation", why: `Opened on Conversation: ${who} you (replied or failed).` };
}

/** The tab that an address's query <search> names, or null. */
export function tabIn(search) {
  const named = new URLSearchParams(search).get("tab");
  return TABS.includes(named) ? named : null;
}

/** The address <href> naming <tab>, so that a reload shows it. */
export function addressWithTab(href, tab) {
  const address = new URL(href);
  address.searchParams.set("tab", tab);
  return address.href;
}
