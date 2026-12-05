// The browser view's calls to the review API. The page never sees the API token: the launch link got it
// a cookie, which its calls send with the page's header. DOM-free: it is given fetch.

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

const SIGNED_IN = () => ({ method: "GET", headers: { "X-Difftate": "page" }, credentials: "same-origin" });
const inFolder = (path, folder) => `${path}${path.includes("?") ? "&" : "?"}folder=${encodeURIComponent(folder)}`;

/** media(path) for the checked-out <folder>: the picture or video at <path> that desk-check.md names
 *  (as it writes it), as a Blob, or an ApiError. The page shows it from the Blob: an <img> or
 *  <video> can't send the page's header. */
export function claimsMedia(fetch, folder) {
  return (path) => blobAt(fetch, inFolder(`/api/desk-check/media?path=${encodeURIComponent(path)}`, folder), `GET ${path}`);
}

/** picture(id) for the checked-out <folder>: the marked picture of the thread <id>, as a Blob, or
 *  an ApiError. */
export function threadPicture(fetch, folder) {
  return (id) => blobAt(fetch, inFolder(`/api/threads/${encodeURIComponent(id)}/picture`, folder), `GET the picture of ${id}`);
}

async function blobAt(fetch, url, what) {
  const r = await fetch(url, SIGNED_IN());
  if (r.ok) return r.blob();
  let body = null;
  try { body = JSON.parse(await r.text()); } catch { body = null; }
  throw new ApiError(r.status, body?.error ?? `${what}: ${r.status}`);
}

/** api(method, path, payload) about the checked-out <folder> (the link that opened the page names
 *  it): the answer's JSON (its text, when it answers in plain text), or an ApiError. */
export function reviewApi(fetch, folder) {
  return async (method, path, payload) => {
    const options = { ...SIGNED_IN(), method };
    if (payload !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(payload);
    }
    const r = await fetch(inFolder(path, folder), options);
    const text = await r.text();
    // The one answer that isn't JSON is the export's
    if (r.ok && r.headers?.get("Content-Type")?.startsWith("text/plain")) return text;
    let body = null;
    try { body = text ? JSON.parse(text) : null; } catch { body = null; }
    if (!r.ok) throw new ApiError(r.status, body?.error ?? `${method} ${path}: ${r.status}`);
    return body;
  };
}

/** What to tell the reviewer when a call failed with <error>. */
export function problemText(error) {
  if (!(error instanceof ApiError)) return "Can't reach the watcher: is difftate still running in this repository?";
  return error.status === 401 ? "This page's watcher has stopped. Open the link a running difftate prints." : error.message;
}
