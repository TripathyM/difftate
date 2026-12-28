// The browser view starts here: the page state, a poll of the review API every 1.5 s, and the page drawn
// from its model whenever the state changes.

import { arrange } from "./conversation.js";
import { confirmLive, exportReview, exportThread, foldAll, markViewed, send, setAgent, setDone, setMode, setStatus, setView, showThreadIn, submitThread, viewedNext } from "./actions.js";
import { claimsMedia, problemText, reviewApi, threadPicture } from "./api.js";
import { loadedPicture, markedPng } from "./marked_picture.js";
import { framePicture, loadedVideo } from "./frames.js";
import { followClaim } from "./claims.js";
import { drawClaims, openMedia } from "./draw_claims.js";
import { drawConversation } from "./draw_conversation.js";
import { drawPathPopover, drawFiles, fileAtTop, filesBack, filesPlace, firstLineShown, isLineInSight, isOnScreen, isThreadOnScreen, placePathPopover, reveal, scrollToFile, scrollToTarget, uncover, unreadShown } from "./draw_files.js";
import { drawHeader, keepPinnedHeight } from "./draw_header.js";
import { holdPlace } from "./draw_place.js";
import { drawSettings } from "./draw_settings.js";
import { drawToasts } from "./draw_toasts.js";
import { drawTree } from "./draw_tree.js";
import { drawPicker } from "./draw_views.js";
import { drawVim } from "./draw_vim.js";
import { el, icon } from "./dom.js";
import { focusReports, oneAtATime } from "./focus.js";
import { heldOpen } from "./held_open.js";
import { load as loadGrammar } from "./highlight.js";
import { keepShown } from "./long_threads.js";
import { keyAction } from "./keys.js";
import { pageModel } from "./page.js";
import { newestOnly, readReview } from "./poll.js";
import { keyboardReach } from "./reach.js";
import { readingPlaces } from "./reading_place.js";
import { boxOf, discard, dragEnd, dragOver, dragStart, followOtherTab, isSummary, keepDrafts, keepWriting, openAsk, pressCancel, restoreDrafts, showBoxTab, summaryKey, typeIn } from "./drafts.js";
import { closeKeys, keepSettings, readSettings, resetKeys, seeVimNotice, setKey, setTheme, setVim, switchTheme, vimOn } from "./settings.js";
import { closePicker, filterPicker } from "./picker.js";
import { importReview, shareReview } from "./sharing.js";
import { clearOnlyFile, closeAskLive, followCode, closePathPopover, closeToast, dialogOpen, dismissWarning, filterFiles, followThread, foldFile, initialState, onlyFile, openSubmit, pageCovered, pollFailed, polled, pressNeedsYou, sawComment, scrolledTo, selectFile, setLayout, setOpen, showTab, sortTree, systemTheme, toggleComments, togglePathPopover, withOwn, withVim } from "./state.js";
import { addressWithTab, tabIn } from "./tabs.js";
import { toastTimes } from "./toasts.js";
import { followSeen, keepSeen, restoreSeen, seenTimes } from "./unread.js";
import { escapedBox, keyPress, pick as pickItem, pickerKey, stepOpenThread } from "./vim.js";

const POLL_MS = 1500;
// The checked-out folder this page is about: its address names it (?folder=)
const folder = new URLSearchParams(location.search).get("folder") ?? "";
const api = reviewApi((...args) => fetch(...args), folder);
const fetchMedia = claimsMedia((...args) => fetch(...args), folder);
const fetchPicture = threadPicture((...args) => fetch(...args), folder);
// The address of each claim's media fetched, by its path, while desk-check.md says the same: a verifier
// that checks again may write new media at the same path. One that failed is asked for again (the
// verifier may write the media after desk-check.md). None is revoked: a card kept on the page may
// still show it
let mediaShown = new Map(), mediaFor = null;
function media(path) {
  const claims = JSON.stringify(state.server?.claims ?? null);
  if (claims !== mediaFor) {
    mediaShown = new Map();
    mediaFor = claims;
  }
  if (!mediaShown.has(path)) {
    const shown = fetchMedia(path).then((blob) => URL.createObjectURL(blob));
    shown.catch(() => mediaShown.get(path) === shown && mediaShown.delete(path));
    mediaShown.set(path, shown);
  }
  return mediaShown.get(path);
}
// The address of each thread's marked picture fetched, by its thread: it never changes. One that
// failed is asked for again
const pictures = new Map();
function picture(id) {
  if (!pictures.has(id)) {
    const shown = fetchPicture(id).then((blob) => URL.createObjectURL(blob));
    shown.catch(() => pictures.get(id) === shown && pictures.delete(id));
    pictures.set(id, shown);
  }
  return pictures.get(id);
}
// The marked picture of a question's claim anchor, made as it is sent: its media with its box on it;
// on a video, its frame at <at>
async function marked({ media: { path }, box, frame }, at) {
  if (frame) return framePicture(await loadedVideo(await media(path)), at, box);
  const img = await loadedPicture(await media(path));
  return markedPng(img, img.naturalWidth, img.naturalHeight, box);
}
const $ = (id) => document.getElementById(id);

// A browser set to keep nothing throws on the name itself
const storage = (() => { try { return localStorage; } catch { return null; } })();
const darkSystem = matchMedia("(prefers-color-scheme: dark)");

const fresh = systemTheme(initialState(tabIn(location.search), readSettings(storage)), darkSystem.matches);
let state = withOwn(restoreDrafts(fresh, storage, folder), { seen: restoreSeen(storage, folder) });

// What of the page as drawn the state records, so that it isn't moved or folded from under the reviewer
const recorded = (s) => arrange(keepShown(s));
// The page's state is <next> from here: what of it is the reviewer's to keep goes to the browser
function become(change) {
  const next = recorded(change);
  keepSettings(storage, state.own.settings, next.own.settings);
  keepDrafts(storage, folder, state.own.boxes, next.own.boxes);
  keepSeen(storage, folder, state.own.seen, next.own.seen);
  state = next;
}
// Another tab kept something else. The browser has it already: writing it back could undo what
// that tab has kept since
addEventListener("storage", (e) => {
  const drafted = followOtherTab(state, folder, e);
  const seen = followSeen(drafted.own.seen, folder, e);
  const next = seen === drafted.own.seen ? drafted : withOwn(drafted, { seen });
  if (next === state) return;
  state = recorded(next);
  draw();
});
function update(change) {
  const next = change(state);
  if (next === state) return;
  become(next);
  draw();
}

const refresh = newestOnly(
  () => readReview(api, state.server),
  (answers) => update((s) => polled(s, answers)),
  (e) => update((s) => pollFailed(s, problemText(e))),
);

// The text on the clipboard: the async API where the page may use it, else a selected textarea
async function copy(text) {
  try { await navigator.clipboard.writeText(text); return; } catch { /* fall through */ }
  const area = el("textarea", { class: "off-screen" });
  area.value = text;
  document.body.append(area);
  area.select();
  const took = document.execCommand("copy");
  area.remove();
  if (!took) throw new Error("the browser refused to copy");
}

// Saves <text> as the file <name>, where the browser puts downloads
function download(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
  const link = el("a", { href: url, download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000); // not before the browser has read it
}

const LINE_PX = 20; // a diff line's height (style.css)

// What the Vim keys ask of the window (vim.js)
const screen = {
  firstShown: firstLineShown,
  isShown: isOnScreen,
  isThreadShown: isThreadOnScreen,
  fileInView: fileAtTop,
  toTop: scrollToFile,
  halfScreen: () => Math.max(4, Math.floor(window.innerHeight / (2 * LINE_PX))),
  reveal,
  scrollLines: (by) => window.scrollBy(0, by * 2 * LINE_PX), // two lines a press, so j gets on
  scrollEnd: (bottom) => window.scrollTo(0, bottom ? document.body.scrollHeight : 0),
  top: () => window.scrollTo(0, 0),
  showThread: scrollToTarget,
  focusBox: (key) => focusBox(key),
  leaveBox: (key) => { if (boxIn(document.activeElement) === key) document.activeElement.blur(); },
};

const use = { api, state: () => state, update, refresh, copy, download, scrollTo: ({ file }) => scrollToFile(file), screen, picture: marked };

// Put the caret in the comment box <key>, and bring it into sight
function focusBox(key) {
  const area = document.querySelector(`[data-focus="${CSS.escape(`box:${key}`)}"]`);
  area?.focus({ preventScroll: true });
  area?.scrollIntoView({ block: "nearest" });
}

const on = {
  fold: (path, folded) => update((s) => foldFile(s, path, folded)),
  togglePathPopover: (path) => update((s) => togglePathPopover(s, path, fileAtTop())),
  viewed: (path, viewed) => markViewed(use, path, viewed),
  viewedNext: (path) => viewedNext(use, path),
  dragStart: (spot, extend) => update((s) => dragStart(s, spot, { extend })),
  dragOver: (spot) => update((s) => dragOver(s, spot)),
  dragEnd() {
    if (!state.own.drag) return;
    update(dragEnd);
    if (state.own.active) focusBox(state.own.active);
  },
  // The textarea shows what is typed already: nothing is drawn, unless an error is to go
  type(key, text) {
    if (boxOf(state, key).error) update((s) => typeIn(s, key, text));
    else become(typeIn(state, key, text));
  },
  boxTab(key, tab) {
    update((s) => showBoxTab(s, key, tab));
    if (tab === "write") focusBox(key);
  },
  send: (key) => send(use, key),
  startReview: (key) => send(use, key, { start: true }),
  tab: (tab) => openTab(tab),
  onlyFile(path) {
    update((s) => onlyFile(s, path));
    window.scrollTo(0, 0); // asked for by name: the top, not where the tab was left
  },
  clearOnlyFile: () => update(clearOnlyFile),
  pressNeedsYou() {
    const { tab } = state.own;
    update(pressNeedsYou);
    if (state.own.tab !== tab) window.scrollTo(0, 0); // asked for by name: the top, not where the tab was left
  },
  setLayout: (layout) => update((s) => setLayout(s, layout)),
  setTheme: (theme) => update((s) => setTheme(s, theme)),
  setMode: (mode) => setMode(use, mode),
  setDone: (done) => setDone(use, done),
  openSubmit(open) {
    if (open === state.own.submitOpen) return;
    const inside = $("controls").contains(document.activeElement);
    update((s) => openSubmit(s, open));
    if (open) focusBox(summaryKey(state.server.review.id));
    else if (inside || document.activeElement === document.body) document.querySelector('[data-focus="submit-review"]')?.focus({ preventScroll: true });
  },
  cancel: (key) => update((s) => pressCancel(s, key)),
  // With the Vim keys on, the box is remembered, for i to go back into, and no button is given
  // the focus, which would take Space
  escape: (key) => (isSummary(key) && !vimOn(state) ? on.openSubmit(false) : update((s) => escapedBox(s, key))),
  pick: (value) => pickItem(use, value),
  setKey: (action, key) => update((s) => setKey(s, action, key)),
  setStatus: (id, status) => setStatus(use, id, status),
  submitThread: (id) => submitThread(use, id),
  copyThread: (id) => exportThread(use, id),
  setOpen: (id, open) => update((s) => setOpen(s, id, open)),
  follow(id, target) {
    // A claim thread's link: its claim in the Desk check tab
    if (target.claim) {
      update((s) => followClaim(s, id, target.claim));
      return document.querySelector(`#claims-tab [data-thread="${CSS.escape(id)}"]`)?.scrollIntoView({ block: "center" });
    }
    update((s) => followThread(s, id, target.file));
    scrollToTarget(target, id);
  },
  async showIn(id, view) {
    const target = await showThreadIn(use, id, view);
    if (target) on.follow(id, target);
  },
  dismissWarning: (id) => update((s) => dismissWarning(s, id)),
  media,
  threadPicture: picture,
  openMedia: (shown) => openMedia(shown, on),
  // A box drawn on a claim's picture, or a video's frames (the media dialog): Ask opens with it, with
  // the caret in it. <video>: {frame, at} (drafts.js's openAsk)
  mark(ask, path, box, video = {}) {
    $("media-view").close();
    update((s) => openAsk(s, ask, { path, box, ...video }));
    focusBox(ask.key);
  },
  // A claim's code: its file open in Files changed, its first line shown (null: the file's top)
  followCode(target) {
    update((s) => followCode(s, target.file));
    if (target.row === null) scrollToFile(target.file);
    else scrollToTarget(target);
  },
  closeToast: (id) => update((s) => closeToast(s, id)),
  // Ask or Answer on a claim or a proof: its box opens, with the caret in it
  ask(ask) {
    update((s) => openAsk(s, ask));
    focusBox(ask.key);
  },
};
const timers = { set: (does, ms) => setTimeout(does, ms), clear: (timer) => clearTimeout(timer) };
const timeToasts = toastTimes(timers, on.closeToast);
const timeSeen = seenTimes(timers, (thread, comment) => update((s) => sawComment(s, thread, comment)));
// What is unread and on screen may have changed. Nothing is read in a hidden tab or a window the
// reviewer has left for another app, or under what is over the page: a dialog, the Submit review
// panel, a menu
const lookForUnread = () => timeSeen(document.visibilityState === "visible" && document.hasFocus()
  && !pageCovered(state) && !document.querySelector(":popover-open") ? unreadShown() : []);
for (const event of ["scroll", "resize", "focus", "blur"]) window.addEventListener(event, lookForUnread, { passive: true });
document.addEventListener("visibilitychange", lookForUnread);
document.addEventListener("toggle", lookForUnread, true); // a menu opened or closed, which draws nothing
// The reviewer's focus, for the time per file (focus.js): the file at the top of Files changed, none
// on Conversation. None too when the page is hidden or loses the focus, or after 3 minutes with no
// key, scroll or click; the next one reports the file again. A tree click or a header click moves
// the window, so the file it brings to the top is the one reported. Only the reviewer's own input
// counts as theirs: a wheel, a key, a press or a touch, in the page they are in. The page's own
// scrolls (a redraw, a jump to a thread) move the reading position but are not the reviewer there
const here = () => document.visibilityState === "visible" && document.hasFocus();
const reviewerFocus = focusReports(oneAtATime(api), timers, here());
const reportReadingPosition = () => reviewerFocus.at(state.own.tab === "files" ? fileAtTop() : null);
window.addEventListener("scroll", reportReadingPosition, { passive: true });
for (const event of ["keydown", "pointerdown", "click", "wheel", "touchmove"]) {
  window.addEventListener(event, () => {
    reportReadingPosition();
    if (here()) reviewerFocus.active();
  }, { passive: true, capture: true });
}
window.addEventListener("blur", () => reviewerFocus.away());
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") reviewerFocus.away(); });
// The pick ends wherever the pointer is let go
document.addEventListener("mouseup", () => on.dragEnd());
// A reply box the press takes the focus from stays open until the click has landed. Read as the
// press starts, before the browser has moved the focus
const replyHold = heldOpen((does) => setTimeout(does));
document.addEventListener("mousedown", () => replyHold.press(document.activeElement), true);
document.addEventListener("mouseup", () => replyHold.release(), true);

// The reviewer changed tab: the draw puts the window where they left that one
function openTab(tab) {
  update((s) => showTab(s, tab));
}

// The question before a draft goes was answered with no: back to writing in it
function answerKeepWriting() {
  const key = state.own.askDiscard;
  if (!key) return;
  update(keepWriting);
  focusBox(key);
}

function pick(path) {
  update((s) => selectFile(s, path));
  scrollToFile(path);
}

// The files are in another order now: read them from the top
function sort(by) {
  const was = state;
  update((s) => sortTree(s, by));
  if (state !== was) window.scrollTo(0, 0);
}

// A menu opens under its button, its <side> edge on the button's, and in the window even when
// the button has scrolled out of it
function placeUnder(menu, button, side) {
  $(menu).addEventListener("beforetoggle", (e) => {
    if (e.newState !== "open") return;
    const at = $(button).getBoundingClientRect();
    $(menu).style.top = `${Math.max(8, at.bottom + 4)}px`;
    $(menu).style[side] = `${Math.max(8, side === "left" ? at.left : document.documentElement.clientWidth - at.right)}px`;
  });
}

// Another view has other files: read them from the top. True when the watcher shows <view>
async function pickView(view) {
  $("view-menu").hidePopover();
  const took = await setView(use, view);
  window.scrollTo(0, 0);
  return took;
}

// What each of the page's keys does (keys.js)
const KEY_DOES = {
  filterFiles() {
    openTab("files");
    $("filter").focus();
    $("filter").select();
  },
  pickView() {
    openTab("files");
    if (!$("view-menu").matches(":popover-open")) $("view-menu").showPopover();
    $("view-choices").querySelector("[aria-current]")?.focus();
  },
  toggleComments: () => update(toggleComments),
  nextThread: () => stepOpenThread(use, 1),
  previousThread: () => stepOpenThread(use, -1),
  conversation: () => openTab("conversation"),
  files: () => openTab("files"),
};

const asked = new Set();
// Fetch the grammar of each language the open files are in, once; the page is drawn again when it
// arrives, with colour. Without one (the file wasn't served) the code stays plain
function loadGrammars(files) {
  for (const { language } of files) {
    if (!language || asked.has(language)) continue;
    asked.add(language);
    loadGrammar(language).then(draw, (e) => console.warn(`difftate: no syntax colour for ${language}: ${e.message}`));
  }
}

function drawPage() {
  const page = pageModel(state);
  document.title = page.title;
  drawSettings(page.settings, on);
  drawHeader(page, on);
  drawVim(page.vim, on);
  // The address keeps the tab, so that a reload shows it
  if (page.tab && tabIn(location.search) !== page.tab) history.replaceState(history.state, "", addressWithTab(location.href, page.tab));
  drawToasts(page.toasts, on);
  timeToasts(page.toasts);
  const { body } = page;
  $("loading").textContent = body.text ?? "";
  $("loading").hidden = body.kind !== "loading";
  $("files-tab").hidden = body.kind !== "files";
  $("toolbar").hidden = body.kind !== "files";
  $("conversation-tab").hidden = body.kind !== "conversation";
  $("claims-tab").hidden = body.kind !== "desk-check";
  if (body.kind === "conversation") drawConversation(body, on);
  if (body.kind === "desk-check") drawClaims(body, on);
  if (body.kind !== "files") return drawPathPopover(null);
  drawPicker(body.picker, pickView);
  $("comments-hidden").hidden = !body.commentsHidden;
  $("fold-all").hidden = !body.foldAll;
  $("fold-all").textContent = body.foldAll?.text ?? "";
  $("thread-nav").hidden = !body.threadNav;
  $("thread-nav-text").textContent = body.threadNav?.text ?? "";
  document.querySelector(".columns").classList.toggle("no-tree", !body.sidebar);
  drawTree(body, pick, sort);
  drawFiles(body, on);
  loadGrammars(body.files);
  drawPathPopover(body.popover);
}

// The keyboard's focus for <node>, drawn anew or in place of what <was> (reach.js)
function giveFocus(node, was) {
  node.focus({ preventScroll: true });
  reach.afterRedraw(was, node);
}

// Where the window goes after a draw (reading_place.js)
const placeAfterDraw = readingPlaces();
function showing() {
  const { server, own } = state;
  return server && own.tab ? { review: server.review.id, view: server.changeset.view ?? "", tab: own.tab, hideComments: own.hideComments, layout: own.settings.layout } : null;
}
// The place still on screen, before a draw: of the tab that is there now
const placeOnScreen = () => ($("files-tab").hidden ? { y: window.scrollY } : filesPlace());

function goTo(place) {
  if (place === "top") {
    window.scrollTo(0, 0);
  } else if (state.own.tab === "files") {
    filesBack(place);
  } else {
    window.scrollTo(0, place.y);
  }
}

function draw() {
  const place = placeAfterDraw(showing(), placeOnScreen);
  // A node drawn anew takes the keyboard's focus with it: give it to the one in its place
  const focused = document.activeElement?.dataset.focus;
  const was = reach.beforeRedraw(document.activeElement);
  const keepPlace = holdPlace(state);
  try {
    drawPage();
  } catch (e) {
    // Say so: a page left half drawn would look like the review
    drawToasts([{ id: "draw", kind: "error", text: `difftate couldn't draw the review: ${e.message}` }], { closeToast: () => drawToasts([]) });
    throw e;
  }
  const again = focused && document.querySelector(`[data-focus="${CSS.escape(focused)}"]`);
  if (again) giveFocus(again, was);
  // A thread's new status took that control with it: its card gets the focus. A status button the
  // page chose has to be reached before a key presses it, as a press there flips the thread back
  const button = keepPlace();
  if (button && document.activeElement === document.body) {
    giveFocus(button, button.matches(".fold-thread") ? was : { reached: false });
  }
  if (place) goTo(place);
  lookForUnread();
  reportReadingPosition(); // another tab, or the files drawn anew
}

async function poll() {
  try {
    await refresh();
  } finally {
    setTimeout(poll, POLL_MS);
  }
}

darkSystem.addEventListener("change", (e) => update((s) => systemTheme(s, e.matches)));
$("open-settings").append(icon("settings"));
$("flip-theme").addEventListener("click", () => update(switchTheme));
const MENUS = ["view-menu", "more", "settings"];
const boxIn = (node) => (node.dataset?.focus?.startsWith("box:") ? node.dataset.focus.slice("box:".length) : null);

// The control the keyboard moved the focus to, which alone Space and Enter press (reach.js)
const reach = keyboardReach();
document.addEventListener("focusin", (e) => reach.arrived(e.target));
// Where Tab went may be under the headers. Read as the key comes up, when the browser has moved
// the focus: a click, a redraw or the window coming back must not move the page
document.addEventListener("keyup", (e) => { if (e.key === "Tab" && document.activeElement !== document.body) uncover(document.activeElement); });

// The Vim keys have a press first (vim.js). True when it was theirs
function vimTook(e) {
  const { key, ctrlKey, metaKey, altKey, isComposing, defaultPrevented, repeat, target } = e;
  const ringed = reach.has(target);
  if (!keyPress(use, { key, ctrlKey, metaKey, altKey, isComposing, defaultPrevented, repeat, target, ringed, box: boxIn(target) })) return false;
  e.preventDefault(); // else the key is typed into the box it just gave the caret to
  // A menu left open would be over what the key did
  for (const menu of MENUS) if ($(menu).matches(":popover-open")) $(menu).hidePopover();
  return true;
}

// A click leaves behind the box Escape left: i is the page's own key again
document.addEventListener("mousedown", () => update((s) => (s.own.vim.leftBox ? withVim(s, { leftBox: null }) : s)), true);
document.addEventListener("keydown", (e) => {
  if (dialogOpen(state) || $("media-view").open || vimTook(e)) return;
  if (reach.blocks(e.key, e.target)) return e.preventDefault();
  const action = state.server && keyAction(e);
  if (!action) return;
  e.preventDefault(); // else the key is typed into the box it just gave the caret to
  // The view menu is Files changed's: another key's move would leave it open over the page
  if (action !== "pickView" && $("view-menu").matches(":popover-open")) $("view-menu").hidePopover();
  KEY_DOES[action]();
});
placeUnder("view-menu", "view-button", "left");
placeUnder("more", "open-more", "right");
keepPinnedHeight();
$("commit").addEventListener("keydown", async (e) => {
  if (e.key !== "Enter" || e.isComposing) return;
  const view = $("commit").value.trim();
  if (view && await pickView(view)) $("commit").value = "";
});
$("agent").addEventListener("change", async (e) => {
  await setAgent(use, e.target.value);
  draw(); // a pick that wasn't taken goes back
});
// The browser closed the review path's popover (Escape, a click elsewhere): the state follows.
// This comes after the close, when another file's may be open already
$("path-popover").addEventListener("toggle", () => { if (!$("path-popover").matches(":popover-open")) update(closePathPopover); });
// While it is open, it goes where its line goes
function followLine() {
  const file = state.own.pathPopover?.file;
  if (!file) return;
  update((s) => scrolledTo(s, fileAtTop(), isLineInSight(file)));
  if (state.own.pathPopover) placePathPopover(file);
}
window.addEventListener("scroll", followLine, { passive: true });
window.addEventListener("resize", () => { if (state.own.pathPopover) placePathPopover(state.own.pathPopover.file); });
$("export").addEventListener("click", () => {
  $("more").hidePopover();
  exportReview(use);
});
$("share").addEventListener("click", () => {
  $("more").hidePopover();
  shareReview(use);
});
// The review the picker was opened on: a checkout may come while it is open
let importInto = null;
$("import").addEventListener("click", () => {
  $("more").hidePopover();
  importInto = state.server.review.id;
  $("import-file").click();
});
$("import-file").addEventListener("change", ({ target }) => {
  const [file] = target.files;
  target.value = ""; // so that choosing the same file again is a change too
  if (file) importReview(use, file, importInto);
});
$("needs-filter-off").addEventListener("click", () => on.pressNeedsYou());
$("only-file-off").addEventListener("click", () => on.clearOnlyFile());
$("fold-all").addEventListener("click", () => foldAll(use, pageModel(state).body.files.map((f) => f.path)));
$("thread-previous").addEventListener("click", () => stepOpenThread(use, -1));
$("thread-next").addEventListener("click", () => stepOpenThread(use, 1));
$("show-comments").addEventListener("click", () => update(toggleComments));
$("live-yes").addEventListener("click", () => confirmLive(use));
$("live-no").addEventListener("click", () => update(closeAskLive));
// Closed by the browser, as by Escape: the state follows, and it is a Cancel
$("live-confirm").addEventListener("close", () => { if (!$("live-confirm").open) update(closeAskLive); });
$("discard-yes").addEventListener("click", () => update(discard));
$("discard-no").addEventListener("click", answerKeepWriting);
// As live-confirm's: closed by the browser, it is a Keep writing
$("discard-confirm").addEventListener("close", () => { if (!$("discard-confirm").open) answerKeepWriting(); });
$("submit-close").addEventListener("click", () => on.openSubmit(false));
$("controls").addEventListener("keydown", (e) => { if (e.key === "Escape" && !e.isComposing) on.openSubmit(false); });
$("filter").addEventListener("input", (e) => update((s) => filterFiles(s, e.target.value)));
$("vim-on").addEventListener("change", (e) => update((s) => setVim(s, e.target.checked)));
$("open-keys").addEventListener("click", () => {
  $("settings").hidePopover();
  update((s) => withVim(s, { help: true }));
});
$("vim-notice-off").addEventListener("click", () => update((s) => setVim(seeVimNotice(s), false)));
$("vim-notice-seen").addEventListener("click", () => update(seeVimNotice));
$("picker").addEventListener("keydown", (e) => { if (!e.isComposing && pickerKey(use, e)) e.preventDefault(); });
$("picker-query").addEventListener("input", (e) => update((s) => filterPicker(s, e.target.value)));
// Closed by the browser, as by a second Escape: the state follows. This comes after the close, when
// another picker may be open already
$("picker").addEventListener("close", () => { if (!$("picker").open) update((s) => (s.own.vim.picker ? closePicker(s) : s)); });
$("keys-help").addEventListener("close", () => { if (!$("keys-help").open) update((s) => (s.own.vim.help ? closeKeys(s) : s)); });
$("media-view-close").addEventListener("click", () => $("media-view").close());
// A video shown full size stops with the dialog
$("media-view").addEventListener("close", () => $("media-view-body").replaceChildren());
$("keys-close").addEventListener("click", () => update(closeKeys));
$("keys-reset").addEventListener("click", () => update(resetKeys));
draw();
poll();
