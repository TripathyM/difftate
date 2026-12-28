# The difftate viewer guide

This viewer guide tells a coding agent how to build a difftate viewer for any editor: the review API, difftate's capabilities, where to start, and how to check the work. `difftate --guide` prints it for the difftate that is installed; the same text is `docs/viewer-guide.md` in difftate's repository. The words in **bold** are difftate's own (its glossary): use them in the viewer too.

## 1. What a viewer is

A **viewer** is anything that talks to the **watcher**, the one difftate process on the machine, through its review API. In a viewer the **reviewer** reads a **review** (one branch against its **base**, like a pull request) and writes **comments**; the **coding agent** answers them. The **bundled viewers** (the browser and the Neovim viewer) use the same API as yours, and get nothing from difftate that your viewer can't. Your viewer belongs to the reviewer: their keys, their layout (threads inline or in a side panel), their editor. Nothing in this viewer guide fixes those.

## 2. Finding the watcher

**The difftate folder.** The watcher keeps its running files in the difftate folder of the home: `$DIFFTATE_HOME` when it is set and not empty, else `~/.difftate`. Read two files there for every request (a restarted watcher has a new port and a new token):

- `api.json`: `{"port": 51234, "pid": 4321}`. The API is `http://127.0.0.1:<port>`.
- `token`: the one token of the review API, on one line (strip the newline).

No `api.json`, or no answer on its port, means no watcher runs. Then show the reviewer: "No difftate is running: run `difftate` in a terminal".

**The token goes in a header**: `Authorization: Bearer <token>`, set by your HTTP client inside your viewer's process. Keep it out of every URL and every command line, where other processes and logs can read it. If your viewer shells out to `curl`, give the header in a config on stdin (`curl -K -`, then `header = "Authorization: Bearer <token>"`), as the Neovim viewer does. A request without the right token gets 401.

**Every request names its folder**: the query parameter `?folder=<path>`, on every method (GET, POST, PUT, PATCH), an absolute path in the checked-out folder (a repository or one of its worktrees) the editor has open, URL-encoded. A path below the folder's top names the same folder. The watcher answers about the review of the branch checked out there. File paths in answers and requests are relative to that folder's top (as in `git diff`). A request may also name a base, `&base=<branch>`; without one, the folder keeps its own base (the repository's default branch the first time). A request without a folder, or with a path in no checked-out folder of a git repository, gets 400. The one request that names no folder is `POST /api/stop`.

**A viewer never starts the watcher.** `difftate` starts it. The reviewer runs `difftate --open none` in the folder: it starts the watcher if none runs, adds the folder's review, and opens no bundled viewer. Then they open your viewer, which finds the watcher as above. (`DT_OPEN=none` makes that the default for plain `difftate`.)

**The first call**, and the one to repeat:

- `GET /api/review` sends nothing. Returns `{"id", "branch", "base", "waitingForRun", "checkedOut", "mode", "held", "folder", "warnings"}`. The first request that names a folder adds it to what the watcher serves.
  - `id` names the review. The watcher follows the checked-out branch: when `id` changes, the reviewer checked out another branch, and every list you show must be read again.
  - `branch` is the checked-out branch. With the base branch checked out, or a detached HEAD, the review is of the current commit: `branch` and `checkedOut` are its full id; shorten it for display.
  - `waitingForRun` is true while another branch is checked out than the review's; `checkedOut` names it. That lasts until a run that holds this review ends, or, with no run, until the watcher follows the checkout (within about a second). Show it in one line and keep polling: the review takes no new thread or viewed mark meanwhile (409).
  - `folder` is the checked-out folder's top. `mode` and `held` are the review mode (see 3.5).
  - `warnings`: `[{"id", "time", "text"}]` about the review (such as a `review-path.md` that can't be read). Show each `id` once.

**Rules for every call:**

- Bodies are JSON objects (`Content-Type: application/json`). Answers are JSON, except the export (text).
- Text that people and agents write is Markdown: every comment, reply and note `body`, and the review path's questions, answers, section text and side file text. Render it as untrusted: no raw HTML, no scripts, no links that run commands.
- An error is `{"error": "<message>"}` with 400 (a bad request), 401 (the token), 403 (a role that may not do this), 404 (no such thread, note or file), 409 (not now: another branch is checked out, the thread to submit isn't held, the review can't take this import, or an import couldn't take this share), 413 (a body over 1 MiB; 4 MiB for an import) or 502 (git could not be read). Show the message to the reviewer as it is.
- The review API only grows: difftate updates add calls and fields, and never rename or remove one. Ignore fields you don't know, and keep working when a list has a value you don't know.
- Nothing is pushed to a viewer. Poll: the bundled viewers ask again every second or two (`GET /api/review`, `GET /api/threads`, and whatever else they show).
- `author` (in several bodies) is the role, and must be `"reviewer"`, the default: leave it out. A viewer always writes as the reviewer.

## 3. Capabilities

A **capability** is one thing difftate can do that a viewer may use. Each one below has what it is, its calls (method, path, what it sends, what it returns) and its rules. None is required: build the ones the reviewer wants.

### 3.1 Threads

**What it is.** A **thread** is a conversation about one **anchor**, or about the changeset as a whole (a **general thread**: `anchor` null). An anchor is a file, a **side** (`old`: before the change; `new`: after it), a line range, and the code on those lines when the thread was opened. When only the line numbers of its code change, the anchor moves with it. When the code itself changes, the thread is **outdated**: it stays, and keeps the lines and code it was written on. A thread may instead have an **AC anchor** (`acAnchor`, with `anchor` null): it is about an AC of `desk-check.md` (see 3.10), or one proof of it. A thread holds **comments** (the reviewer's), **replies** (the coding agent's) and **notes** (difftate's own progress messages: a queued note or a progress note). Its **thread status** is `open`, `resolved` or `dismissed`; only a reviewer changes it. Its **thread state** says where an open thread stands in the loop: `held`, `waiting`, `queued`, `working`, `replied` or `failed` (null when not open). `held` is true on a comment that waits for the reviewer to submit a batched review (see 3.5), and on a thread that has one: that thread's state is `held`, or `working`, `queued` or `waiting` when a run has it or a comment submitted before still waits.

A thread, as every call returns it:

```json
{"id": "8f1c…",
 "anchor": {"file": "app.py", "side": "new", "startLine": 2, "endLine": 2,
            "code": "    return f'hello {name}'", "snapshot": "<hash>", "view": "", "commit": "<sha>"},
 "acAnchor": null,
 "outdated": false, "status": "open", "statusBy": null, "state": "replied", "held": false,
 "comments": [{"id": "…", "author": "reviewer", "by": "Ada", "kind": "comment", "body": "Why an f-string?", "time": "2026-11-26T10:00:00+00:00", "held": false},
              {"id": "…", "author": "difftate", "by": null, "kind": "progress", "body": "✅ **Done** in 12s", "time": "…", "held": false},
              {"id": "…", "author": "agent", "by": "opus", "via": "run", "kind": "reply", "body": "It reads better.", "time": "…", "held": false}]}
```

`author` is `reviewer`, `agent` or `difftate`; `kind` is `comment`, `reply`, `queued` or `progress`; `by` names the writer, in either role; show it with `author`: the **reviewer name** of a comment, the **agent name** of a reply (`"reviewer security-bot"`, `"agent opus"`, never the bare name, which could pose as the other role), null for a note or a comment or reply with no name. `via` is where a reply came from, `"run"` or `"session"`, null for a comment, a note, or an older reply. A viewer says so on a `"session"` reply (see 3.5). `statusBy` is the reviewer name of the last thread status change. In a view, `"inView": false` means the view's version of that file and side doesn't have the thread's code (most often: a thread on a deleted line); its lines are then those of the view it was written in, `anchor.view`. A thread without `inView` may still be on a file the view doesn't show, or on lines outside every hunk.

**Calls.**

- `GET /api/threads` sends nothing; optional `&status=open` (or `resolved`, `dismissed`) and `&view=<view>`. Returns a list of threads. With a view, each anchor's lines are where its code is in that view. Without `&view=`, the lines are those of all changes, not of the view viewers show (unlike the changeset and the review path): always pass the view you display.
- `POST /api/threads` sends `{"anchor": {"file", "side", "startLine", "endLine", "code", "version"}, "body", "view"}`. Returns the new thread. Send `anchor: null` for a general thread.
  - `startLine` and `endLine` are 1-based line numbers of that side, as the changeset's diff numbers them (1 ≤ start ≤ end). One line: both the same.
  - `code`: the exact text of those lines as the viewer showed them, joined with `\n`, with no newline at the end. A thread whose `code` isn't on those lines is outdated at once.
  - `version`: the changeset's `versions[file][side]` (see 3.3), a string to send back as it is; leave `version` out when that is null. With it, a file that changed since the viewer showed it still gets the thread on the right code.
  - `view`: the view the lines are in (default `""`, all changes).
  - Optional `reviewer`: a reviewer name (one line, at most 100 characters). Without one it is the repository's git `user.name`.
  - Optional `acAnchor`, with `anchor: null`, for a thread on an AC (see 3.10).
- `POST /api/threads/<id>/comments` sends `{"body"}` (optional `reviewer`). Returns the new comment: `{"id", "author", "by", "via", "kind", "body", "time"}` (no `held`: list the threads for that). A viewer writes comments; `{"kind": "reply"}` with an optional `by` (an agent name, checked like a reviewer name) is how `dt-reply` posts an agent session's reply.
- `PATCH /api/threads/<id>/status` sends `{"status": "open"|"resolved"|"dismissed"}` (optional `reviewer`). Returns `{"id", "status", "statusBy"}`.
- `PATCH /api/notes/<id>` sends `{"kind": "queued"|"progress", "body"}`. Returns the note. It is difftate's own call for its notes: a viewer shows notes and never edits them (anything that isn't a note gets 403).

**Rules.**

- Place a thread on its anchor's side and lines in the view you show. Place it on a line only when your view shows that file (it is in the changeset's `versions`) and that line; show every other thread, and each `inView: false` one, in a list.
- An outdated thread keeps the lines it was written on, and they may now hold other code. Show it with its own `code`, marked outdated, either off the lines (the browser viewer: at the top of its file, and on its Conversation tab) or on its kept lines (the Neovim viewer, under "code when written"). Never show it as if it were about the code now on those lines.
- A viewer writes comments only (`kind` left out): the reviewer answers a thread, or a reply in it, by adding a comment. Replies come from the coding agent, notes from difftate.
- Show the thread state: it tells the reviewer whether the coding agent has the thread (`queued`, `working`), answered (`replied`) or failed (`failed`: its run ended with no reply; a new comment sends it again).
- Resolving or dismissing a thread is the reviewer's. Offer reopening (`open`) too.
- 409 while another branch is checked out: show the message, keep the reviewer's text.
- A thread with an `acAnchor` belongs with its AC (see 3.10). A viewer that doesn't show the desk check shows it as a general thread.

### 3.2 Review path

**What it is.** The **review path** is the coding agent's reading order for the review's changed files: a tree of **stops**, each with **questions** and their answers, written by the coding agent in `review-path.md` at the folder's top. It is used only for the branch it was written for (`branch:` in its frontmatter): git ignores the file, so it stays in the folder when another branch is checked out. A stop is a numbered file (`"1"`, `"1.1"`, `"2"`: the numbers are the reading order), with optional line ranges. A **key stop** (★, `key: true`) is one where the reviewer should slow down. A stop's **depth** (`depth`) is `"read"` or `"skim"`, and its **minutes** (`minutes`) are the agent's estimate for the stop and its side files; both are `null` for a stop with no `Depth:` line (an old path) or one the watcher does not know, and `minutes` is `null` for `skim` with no minutes. A **side file** is read together with its stop and has no number. A **skipped file** is a changed file the path names as not worth reading, with a reason. **Not on the path** are the changed files the path names nowhere, listed after the last stop. **Path sections** are named text after the stops that a stop's answers point to (`see`). The **overview** (`intro`, markdown) is the text before the first stop: a general note on the path, `""` when there is none; show it above the stops, and nothing when it is empty. A **spec** is a test a stop names.

**Calls.**

- `POST /api/review-path` sends nothing. Starts a **review path run**, in which the coding agent writes the path, when the review has none or one that is broken or out of date. It answers no thread and sends no comment. Returns `{"outcome", "run"}` at once: `outcome` is `"started"`, `"writing"` (one is in progress: no second one starts), `"there"` (a path that fits is there), `"no-changes"` or `"failed"` (it could not start), and `run` is as below. 409 while another branch or base waits for a run to end. An older watcher has no such call and answers 405.
- `GET /api/review-path` sends nothing; optional `&view=<view>`. Beside `path` it returns `run`, the review path run: `null` for none (an older watcher sends no `run`), else `{"state", "agent", "step", "why"}`. `state` is `"writing"`, with `step` the last thing the agent did (`""` before the first), or `"failed"`, with `why`. A failure stays until another run starts or a path that fits is there. Returns `{"path": null}` when there is no `review-path.md`; when its `branch:` names another branch than the review's (the names are compared exactly; `GET /api/review` has a warning naming that branch; a file with no `branch:` line, and a review with no branch name, as on a detached HEAD, use the path); or when it is out of shape (a heading out of shape, a file named twice: then `GET /api/review` has a warning). A path that names a file with no changes is **out of date**, not out of shape: it is returned, that stop, side file or skipped file has `"in_changeset": false`, and `GET /api/review` has a warning naming the files. A `review-path.md` the watcher can't open gets 502 with the reason, and the same warning. Text with no stops in it is a path with `stops: []`, every changed file not on the path. Else:

```json
{"path": {
  "stops": [{"number": "1", "file": "greet.py", "key": true, "viewed": false, "in_changeset": true,
             "depth": "read", "minutes": 10,
             "questions": [{"question": "What does this change?", "answer": "…"}],
             "ranges": [[4, 6]], "specs": [{"file": "test_greet.py", "name": "…"}], "see": ["The fallback"],
             "side_files": [{"file": "languages.py", "viewed": false, "ranges": [], "text": "…", "in_changeset": true}],
             "children": [{"number": "1.1", "file": "test_greet.py", "…": "…"}]}],
  "skipped": [{"file": "greetings.lock", "reason": "generated", "in_changeset": false}],
  "not_on_the_path": ["other.py"],
  "sections": [{"name": "The fallback", "text": "…"}],
  "intro": "Mostly new behaviour in `greet.py`; …",
  "estimate": {"minutes": 66, "noEstimate": 2}}}
```

**Rules.**

- Read it again when you poll: the coding agent may rewrite it at any time. Its file lists (`not_on_the_path`, and the files a view keeps) may lag a file that was just added by up to one second, while the changeset already has it: the next poll has it. No call order is needed. With `"path": null`, or a 502 from this call, show the changed files in an order of your choosing (the changeset's order, or by folder, as the browser viewer does) and keep the rest of the poll.
- `ranges` are `[first, last]` new-side lines; `[]` is the whole file. `viewed` is the file's viewed mark (3.4).
- Show stops in their order and with their numbers, ★ on key stops, side files under their stop, then the skipped files with their reasons, then the files not on the path.
- Show each stop's `minutes` at the end of its row (`10m`), nothing when `null`; dim a `"skim"` row. `"read"` is the normal look, so never show the word. Show `estimate` on the overview ("66 min, 2 with no estimate"): `minutes` is the stops' minutes added up for the view asked for, `noEstimate` counts the stops with no minutes and the files not on the path (skipped files count 0). Show no total while `minutes` is 0.
- Show an entry with `"in_changeset": false` marked (red, say) as having no changes, with nothing to open: the reviewer can see the path needs rewriting. It is on the path in every view.
- In a view, the path is cut down to the view's files, numbers kept. Without `&view=` it is the view viewers show (3.3); `&view=` (empty) is all changes. Ask for the view you display.
- The viewer reads `review-path.md` through this call only, and never writes it: the coding agent does.
- Show `run` where the path goes: who is writing it (and `step`), or why it failed. It may come with a `path`: the old one, shown until the new one replaces it. The rest of the review works meanwhile.
- Start a run only when the reviewer asks for it, never by yourself: it costs them a run. `difftate --review-path` does it too.

### 3.3 Views

**What it is.** A **view** is the part of the review's changes that the reviewer looks at: `""` (all changes), a commit such as `HEAD~2` (the commits after it, plus the uncommitted changes), `HEAD` (the uncommitted changes), `staged` or `unstaged`. Every view shows the same review: a thread written in any view belongs to it. The **changeset** is the changes from the base to the files on disk.

**Calls.**

- `GET /api/view` sends nothing. Returns `{"view"}`: the view viewers show.
- `PUT /api/view` sends `{"view"}`. Returns `{"view"}`. It changes the view that viewers show.
- `GET /api/changeset` sends nothing; optional `&view=<view>` (default: the view viewers show). Returns `{"view", "base", "commit", "diff", "versions", "waitingForRun", "checkedOut"}`: `diff` is a unified diff (`git diff`, new untracked files included); `commit` is where the branch left the base; `versions` is `{file: {"old", "new"}}`, the version of each side the diff shows (null for none), to send back as an anchor's `version`. A version is a git blob id in the folder's repository: `git cat-file blob <version>`, run in the folder, gives that side's whole file (for a side-by-side diff editor), in every view, new untracked files included. `versions` has one entry per file whose content the diff changes, in the diff's order: use its keys as the view's file list. A binary file has one too, though the diff only says `Binary files … differ` for it: its blob isn't text, so check before you show it in a text editor. A pure rename (no content change) has no entry today; it shows only as `rename from`/`rename to` lines in `diff`.

**Rules.**

- A view that isn't one gets 400, naming the views there are.
- No call lists the views. A view picker offers: all changes (`""`), `HEAD`, `staged`, `unstaged`, and `HEAD~N` for N from 1 up to the number of commits after `commit` (`git rev-list --count <commit>..HEAD` in the folder), where `commit` comes from `GET /api/changeset`.
- Pass the same `&view=` to threads, the changeset and the review path, so lines agree.
- To show your own view without changing the other viewers', pass `&view=` and leave `PUT /api/view` alone. `difftate <view>` sends `PUT /api/view`.

### 3.4 Viewed files

**What it is.** A **viewed file** is a file of the changeset that the reviewer marked as read. It stays viewed in every view, across reloads and commits, until the file's diff changes; then the mark is cleared.

**Calls.**

- `GET /api/viewed` sends nothing. Returns `{"files": [file]}`.
- `PUT /api/viewed` sends `{"file", "viewed": true|false}` (`viewed` defaults to true). Returns `{"files": [file]}`, the list after the change.

**Rules.**

- Read the list when you poll: a mark goes away on its own when the file changes.
- 404 for a file that isn't in the changeset; 409 while another branch is checked out.

### 3.5 Review mode: live, batched, submit

**What it is.** The **review mode** says how the reviewer's comments go to the coding agent. **Live**: each comment is dispatched as soon as it is written. **Batched**: each comment is held until the reviewer **submits** the review; then every held comment goes to the coding agent in one run. The reviewer can also submit one thread's held comments alone: the review stays batched and the others stay held. A submit sends what was held when it was made, and nothing else. A thread with a held comment has `held: true`, and so has the comment; its thread state is `held`, or `working` when a run has the thread (the run's reply doesn't answer the held comment), or `queued` or `waiting` when a comment submitted before still waits for a run (that one goes, the held one doesn't). A comment on a resolved or dismissed thread is neither listed nor sent, and is held again when the thread is opened. difftate gives no run a held thread, and refuses a run's reply to one. That is not a lock: difftate doesn't stop a coding agent from reading the review's files, and one with no sandbox can also call the review API. Changing a review from batched to live submits it too.

**What a review starts in.** A folder's first review is live. When the folder moves to another review (another branch or base, or a new commit on a detached HEAD or on the base branch), one whose mode the reviewer never chose takes the mode of the review left, and one they chose keeps its own. It never takes another folder's. A mode taken that way sends nothing: a review with a held comment stays batched. A review another served folder is showing keeps its own mode.

**Calls.**

- `GET /api/mode` sends nothing. Returns `{"mode": "live"|"batched", "held": [ids of the threads with a held comment, oldest first]}`.
- `PUT /api/mode` sends `{"mode": "live"|"batched"}`. Returns `{"mode", "held", "submitted"}`: `submitted` are the ids a change to live submitted (`[]` for none).
- `POST /api/submit` sends `{}`. Returns `{"mode", "held", "submitted"}`: the threads whose held comments it sent, the ones `held` listed (`[]` when none was held; then no run starts).
- `POST /api/submit` with `{"thread": "<thread id>"}` submits that thread's held comments alone. Returns the same: `submitted` is that one id, and `held` the ones still held. Refused, with nothing submitted: 409 when the thread has no held comment (another viewer submitted it, say), 404 when the review has no such thread, 400 for a `null` or blank `thread`.

**Rules.**

- **A viewer that starts threads in batched mode offers submit.** Without it, held comments never reach the coding agent.
- Offer to submit one thread only while its `held` is true, and ask for no confirmation. A new comment on it is held again.
- A reply can arrive in a batched review with no submit, and look wrong. Say why, in both cases. A reply whose `via` is `"session"` is from an agent session outside a run, which may reply to a held thread and so answer its comment: say so in the reply's head ("Coding agent · from your agent session"), in a live review too. A run may still be working on what was sent before, live or by a submit: while `runsInFlight` (`GET /api/done`, see 3.6) isn't 0 in a batched review, say that ("The coding agent is working on what was sent before. New comments are held until you submit."). A live review shows no such line.
- Mark each held comment, and say on a thread that has one and isn't `held` that it does: its state alone doesn't.
- While a run is busy, a submitted thread is `queued` and goes in a later run; one the run has stays `working` and goes in the next.
- Leave `thread` out only to submit every held comment: check that you have an id before you send one.
- Show the mode and how many threads are held, so the reviewer knows comments are waiting.
- `GET /api/review` carries `mode` and `held` too: one poll is enough.
- When its `id` changes, the review under the viewer is another one: show its mode, which may differ. The browser viewer also says so in a message.

### 3.6 Done

**What it is.** **Done** says a reviewer has finished the review at one commit, whether they went through the code or skipped it. A new commit on the branch, or the reviewer undoing it, makes the review not done again. Only a reviewer marks it. It gates nothing.

**Calls.**

- `GET /api/done` sends nothing. Returns `{"done", "time", "commit", "lastMark", "head", "openThreads", "runsInFlight"}`: `time` and `commit` are the mark that made it Done (null when it isn't); `lastMark` is `{"kind": "done"|"undone"|"cleared", "time", "commit"}` or null; `head` is the commit the branch is at; `openThreads` and `runsInFlight` count the open threads, and those with a run queued or working.
- `PUT /api/done` sends `{"done": true|false}`. Returns the same as `GET /api/done`.

**Rules.**

- Read it again after a commit: `lastMark.kind` `"cleared"` means a new commit made the review not done.
- Show `openThreads` and `runsInFlight` beside the Done control, so the reviewer sees what is still open.
- 409 while another branch is checked out.

### 3.7 The coding agent that replies

**What it is.** The **coding agent** (such as Claude Code or OpenCode) answers threads in **runs**, and its answers come back as replies (`author: "agent"`, `kind: "reply"`), with difftate's **progress notes** on each thread while a run works. Which one replies comes from the machine's **agent list** (`agents.toml` in the difftate folder): the review's **agent override**, else the repository's agent, else the machine's default.

**Calls.**

- `GET /api/agent` sends nothing. Returns `{"agent", "source", "names"}`: the agent that replies, where that comes from (`"review"`: the override; `"repository"`; `"machine"`: the default) and the names on the agent list.
- `PUT /api/agent` sends `{"agent": "<a name on the list>"}`, or `{"agent": null}` to clear the override. Returns the same as `GET /api/agent`.

**Rules.**

- Replies and notes arrive in `GET /api/threads`: poll it. A progress note's `body` changes while its run works; show its latest text.
- A name that isn't on the list gets 400, naming the list. A run in flight keeps its agent: the next run uses the new one.

### 3.8 Export

**What it is.** An **export** is a copy of the review for an agent session that the reviewer starts: its commit messages, every thread in full with its thread status and thread state, which threads need an answer, and how to reply. It says nothing about what to do, and exporting changes no thread.

**Calls.**

- `GET /api/export` sends nothing; optional `&reply_folder=<folder>`, `&reply_name=<name>` and `&thread=<id>`. Returns the export as text (`text/plain`). With `reply_folder` (use `folder` from `GET /api/review`), the reply command in it names that folder. With `reply_name` (an agent name, checked like a reviewer name), the reply command signs each reply with it (`dt-reply --by`). With `thread` (a thread's `id` or its first 8 characters), the export holds that thread alone, with the same intro, commit messages and reply lines: 404 for a thread the review does not have, 400 for a blank one. A viewer can offer it on each thread (**Copy for agent**).

**Rules.**

- Offer it as text to copy into an agent session (or to a file the reviewer picks). It needs no coding agent and writes nothing.

### 3.9 Time per file

**What it is.** The reviewer's **focus** is the file they have open in your viewer now, or none: idle, away from the viewer, or reading threads rather than a file. Each change is kept in the review and its review history, so difftate can tell the reviewer how long they spent on each file. It is optional, and only the reviewer's viewer sends it.

**Calls.**

- `PUT /api/focus` sends `{"file": "<path>"}`, or `{"file": null}` for none (optional `reviewer`). Returns `{"file", "time"}`.
- `GET /api/feedback` sends nothing. Returns where the time went: `{"branch", "base", "recorded", "minutes", "idleMinutes", "estimateMinutes", "files"}`. `recorded` is false when no viewer has sent a focus yet (no time recorded). `minutes` is the time on files, `idleMinutes` the idle time left out of it, `estimateMinutes` the review path's (null without one). `files` has each changed file in the review path's reading order (a stop, then its side files), then the rest: `{"file", "minutes", "stop", "sideFileOf", "depth", "estimate", "key", "stopMinutes", "mark"}`. A stop's `estimate` covers its side files, so compare it with `stopMinutes`, the time on the stop's file and its side files. `mark` is `"most over"` or `"most under"` for the stops furthest from their estimate, else null. Whole minutes throughout. `difftate feedback` prints the same as a table.

**Rules.**

- Send it when the open file changes, not on every move: the file whose diff is at the reading position, or the file of the window the reviewer is in.
- Send `{"file": null}` when the reviewer leaves the viewer (its window loses the focus or is hidden), when they read threads rather than a file, and after 3 minutes with no key, scroll or click. Send the file again on the next one.
- Send them one at a time, in order: the newest one counts, from every viewer on the review.
- The time on a file runs from its focus to the next one. A stretch longer than 20 minutes is left out as unknown (a viewer that closed without sending none), so send none when the reviewer leaves.
- 400 for a file that isn't in the changeset; 409 for a file while another branch is checked out (`{"file": null}` is still kept).

### 3.10 Desk check

**What it is.** A **desk check** proves each **acceptance criterion** (AC) of the change after it is built. A separate agent writes it in `desk-check.md` at the folder's top, never committed, naming the branch and commit it checked: one entry per AC, with its **source** (the ticket line it comes from), its AC number and **scenarios** (`ac`), its **proofs** and its **result**: `VERIFIED`, `FAILED` or `OPEN`. Each proof has a **verdict**: `PASS`, `FAIL`, `QUESTION`, `NOT RUN` (its text says why), `MODEL-OK` or `MODEL-DOUBT` (a model read the code; no check ran). An entry is **Stale** when its code changed after the checked commit: its result may no longer hold. The format is in `docs/desk-check-format.md`, in the folder `difftate` runs from.

**Calls.**

- `GET /api/desk-check` sends nothing. Returns `{"deskCheck": null, "problem": null}` when there is no `desk-check.md`, and `{"deskCheck": null, "problem": "<why, with its line>"}` when it is out of shape. A `desk-check.md` the watcher can't open gets 502 with the reason. Else:

```json
{"problem": null, "deskCheck": {
  "branch": "feature/magic-link", "commit": "3f2a9c1", "report": "/tmp/desk-checks/42/report.html",
  "commitsBehind": 2, "checkedOut": "feature/magic-link", "anotherBranch": false, "trackedByGit": false,
  "items": [{"number": 1, "title": "Magic link logs the user in", "source": "\"A user can log in …\" (ticket, acceptance 1)",
             "result": "VERIFIED", "stale": true,
             "proofs": [{"verdict": "PASS", "text": "`tests/test_magic_link.py`, 4 tests"}],
             "code": [{"file": "src/auth/magic_link.py", "ranges": [[10, 48], [90, 90]]}],
             "thumbnail": "/tmp/desk-checks/42/login.png", "ac": {"number": 1, "scenarios": ["S1", "S2"]}}]}}
```

- A thread on an AC is a thread (see 3.1) with `"anchor": null` and an **AC anchor**, `acAnchor`: a copy of what the reviewer saw, the entry's checked `commit` (the desk check's `commit`), its `title`, `source` and `result`, and the `proof` asked about (`{"verdict", "text"}` as `proofs` has it), or `null` for the whole entry. `POST /api/threads` sends `{"anchor": null, "acAnchor": {"commit", "title", "source", "result", "proof"}, "body"}`; an AC anchor with a blank `title` or `result` gets 403, one missing them or with a value that isn't text gets 400. Threads come back with it from `GET /api/threads`.

```json
"acAnchor": {"commit": "3f2a9c1", "title": "Magic link logs the user in", "source": "\"A user can log in …\" (ticket, acceptance 1)",
                "result": "VERIFIED", "proof": {"verdict": "PASS", "text": "`tests/test_magic_link.py`, 4 tests"},
                "media": null, "box": null, "picture": null, "frame": null}
```
- A **marked picture** is an entry's picture with a box the reviewer drew on it, sent with the question so the coding agent sees the spot. Draw the box on the picture (a `thumbnail`, or an image a proof's `text` links to), make a PNG of the picture with the box drawn on it, and send it in base64 as `picture`, with the AC anchor's `media` (`{"path"}`, the path exactly as `desk-check.md` writes it) and `box` (`{"x", "y", "w", "h"}`, whole numbers in pixels of the media; `w` and `h` at least 1): `{"anchor": null, "acAnchor": {…, "media": {"path": "/tmp/desk-checks/42/login.png"}, "box": {"x": 120, "y": 40, "w": 200, "h": 60}}, "picture": "iVBORw0KGgo…", "body"}`. The three go together. difftate keeps the picture by its sha256, which the listing gives as `picture`. Refused with 403: media `desk-check.md` doesn't name now, a picture that isn't a PNG or is over 5 MB, `media` or `box` without the others, a box past the picture's edges or with `w` or `h` below 1, media that is a video; 400: a `picture` that isn't base64, a `media` or `box` that isn't that shape; 413: a request over 8 MB.
- On a video (a `thumbnail` or a proof's video link), the question is on a **frame**: one paused frame, or a range of frames. Send `frame` (`{"start", "end"}`, seconds from the video's start; one frame is `start` equal to `end`) with `media` and `picture`; the `box` may be `null` (things move in a range). The `picture` is one frame of the video as a PNG: the frame the box is drawn on, or the start frame when there is no box. difftate takes no frames from the video itself; the coding agent may. Refused with 403: a `frame` on a picture, a video without a `frame`, an `end` before the `start` or a `start` below 0; 400: a `frame` that isn't that shape. Show a thread's `frame` as `m:ss.ss`, or `m:ss.ss–m:ss.ss` for a range.
- `GET /api/threads/<id>/picture` sends nothing. Returns the thread's marked picture (`image/png`), after `desk-check.md` or its media are gone too, and when the thread is outdated. 404 for a thread with none.
- `GET /api/desk-check/media` with `?path=<path>` sends nothing. Returns the picture or video at `<path>` (`image/png`, `image/jpeg`, `image/gif`, `video/webm` or `video/mp4`), when the `desk-check.md` there now names it: a `thumbnail`, or a link in a proof's `text`. Send the path exactly as `desk-check.md` writes it, URL-encoded. Anything else gets 404: a path it doesn't name, another type, a file whose first bytes are not its type, a symlink, or a path with `..`.

**Rules.**

- Read it again when you poll: the desk check may be rewritten at any time.
- Show problems first: `FAILED`, `OPEN` and Stale entries, then each `VERIFIED` entry folded to one line. Show a Stale entry's result crossed out.
- Call an entry `AC <ac.number>`; with `ac` null (no `AC:` line), `Entry <number>`. Show its `scenarios` with it.
- Show `"verified at <commit>, <commitsBehind> commits behind"` above the entries. `commitsBehind` is `null` when git doesn't know the commit: then every entry is Stale; say the commit is unknown.
- With `anotherBranch` true, say "this desk check is for another branch (<branch>)" and hide the results: `checkedOut` is the branch checked out now.
- With `trackedByGit` true, warn that `desk-check.md` is committed or added to git: it should never be.
- `source`, `report` and `thumbnail` may be `""` or `null`: show nothing for them. A proof's `text` is markdown.
- `code` names the files an entry is about, with new-file `ranges` as in the review path (`[]`: the whole file); an entry can open that code. `[]` for none.
- List each file of the changeset in the view shown that no entry's `code` names under "Not in the ACs", after the entries: a change no AC asked for. List none with no desk check, one out of shape, or one for another branch.
- Find an AC thread's entry by its `title`, and its proof by its `text` with each markdown link's target removed (`[video](a.webm)` compares as `[video]`): a desk check rerun writes its media to new paths. An AC thread is `outdated` when `desk-check.md` no longer has that entry or proof, or is gone; difftate works it out at each listing. Show an outdated one with its `acAnchor`, the copy of what the reviewer saw. A Stale entry doesn't make its threads outdated.
- Draw an AC thread's `box` on its media where the media is shown (a box on the thumbnail), and show its marked picture with the thread's comments.
- The viewer reads `desk-check.md` and its media through these calls only, and never writes them. Media need the token like every call: a browser page fetches them and shows what it got.

### 3.11 Share

**What it is.** **Sharing** gives a review's open threads to another reviewer of the same branch, as a file: the reviewers' comments with their reviewer names, and the code they are on. Replies, notes, resolved and dismissed threads, and threads on the desk check with their marked pictures are left out. It is not an export, which is for an agent session. **Importing** adds such a file to a reviewer's own batched review: only the threads and comments it doesn't have yet, held until the reviewer submits them.

**Calls.**

- `GET /api/share` sends nothing. Returns `{"shared", "leftOut"}`. `shared` is the whole content of the file, as JSON: `{"version", "branch", "threads"}`. `leftOut` counts what isn't in it: `{"resolved", "dismissed", "deskCheck", "replies", "notes"}` (threads, then the replies and notes of the open threads in it). What an import would refuse gets 409, with the reason: a thread on a file outside the repository (the error names it), or more than 4 MiB of open threads.
- `POST /api/import` sends `{"shared"}`, the content of such a file, and adds it to a batched review. Returns `{"threads", "comments", "reviewers", "closed", "outdated"}`: the numbers of new threads and of comments added (0 when the review has them all), the reviewer names they are from, how many of the comments are on a resolved or dismissed thread, and how many of the new threads are outdated. A file that can't be read in full, or of a newer format, gets 400; a live review, a file for another branch, and ids that clash get 409; one larger than 4 MiB gets 413. Nothing is added then.

**Rules.**

- Write `shared` to the file unchanged: another difftate reads it. The browser viewer's **⋯ → Share** and `difftate share <file>` do this, so a viewer need not offer it.
- Comments are in it as written: let the reviewer choose where the file goes. Sharing changes no thread.
- The browser viewer's **⋯ → Import** and `difftate import <file>` import, so a viewer need not offer it either. Every viewer shows what was imported: the threads are `held`, and each comment's `by` ends with "(imported)". Show the name whole: it tells the reviewer to read the comment before they submit it. A comment imported on a resolved or dismissed thread is not held and no submit sends it: it is held once the thread is open again. On a thread a run works on it is held, and a submit of all takes it. An imported thread's anchor has a null `commit`, and its `snapshot` may be null.

### Calls that are not a capability

- `POST /api/launch` sends `{}`. Returns `{"url"}`: a link that opens the browser viewer on the folder's review, with a single-use code. Your viewer can offer "open in the browser" with it.
- `POST /api/stop` sends `{}` and names no folder. Returns `{"stopping": true}`, then the watcher stops (`difftate stop` sends it). A viewer leaves it to the reviewer's terminal.

## 4. Start here

Threads, review mode with submit, and the review path make a useful first viewer. Build `GET /api/review`, then the changeset (`GET /api/changeset`, 3.3: the diff your viewer shows, and each anchor's `version`), then threads (list, place, start one on a line, comment, resolve), then the review mode and submit (3.5: the demo review is batched, and without submit its comments never reach the coding agent), then the review path. Check them against the demo review (section 5) before you add more.

When the reviewer named no capabilities, build the rest of section 3 after that, in its order. Leave one out only when the reviewer says so.

## 5. Checking your viewer

Run `difftate demo`. It makes a throwaway **demo review**, with one example of each capability, in a folder of its own in the temporary folder: a git repository, a difftate folder and a watcher of its own. The reviewer's own `~/.difftate` is never read or written. It prints the folder, the line that opens an editor on it with its difftate folder (`DIFFTATE_HOME=…`), and the line that removes it. Running it again makes a fresh one.

An editor that runs as one long-lived process (a JetBrains IDE, VS Code) gets `DIFFTATE_HOME` only from the process that started it: one opened from the Dock has none, and a second launch is handed to the running one. Quit it, then start it from a terminal with the variable set.

Open your editor in the demo's repository with that `DIFFTATE_HOME`, and check each capability:

- **Threads**: five threads.
  - On one line of `greet.py` (`word = GREETINGS.get(…)`), open, `held`.
  - On a range of lines in `languages.py` (`GREETINGS = {` to `}`), open, `held`.
  - In `test_greet.py`, with a reply from the coding agent: `replied`.
  - On `greet.py`'s import line, `resolved` (state null).
  - On `greet.py`'s `return` line, **outdated**, `held`: a later commit changed that code, so it keeps its own code and lines.
- **Review path**: stop 1, `greet.py` lines 4–6, a key stop (★), with the side file `languages.py` and a question that points to the path section "The fallback"; stop 1.1, `test_greet.py`; stop 2, `README.md`; the skipped file `greetings.lock` ("generated").
- **Views**: the branch `demo-languages` against `main`, two commits. All changes show five files; `HEAD~1` shows only the second commit's change to `greet.py`.
- **Viewed files**: `README.md` is viewed (and stop 2 says so).
- **Review mode**: batched. A new comment makes its thread `held`; submit sends the held threads.
- **Done**: not Done. Marking it shows `done: true` at the branch's commit.
- **The coding agent that replies**: the agent list names one agent, `demo`, whose command does nothing. A submitted run starts and ends with no reply, so its threads become `failed` with a progress note.
- **Export**: the export lists the five threads and the two commit messages.
- **Time per file**: focus went to `greet.py`, `languages.py`, `test_greet.py` and `README.md`, then none. `GET /api/feedback` is recorded, against the path's estimate of 15 minutes, with `languages.py` under stop 1; each file has 0 minutes, as the demo reported them all at once.
- **Share**: `GET /api/share` gives the four open threads, with one comment each, and leaves out one resolved thread and one reply. To see an import, run `difftate share <file>` in the demo's repository, with a file outside the demo. Then run `difftate demo` again, which makes a fresh one, and `difftate import <file>` in its repository: four new threads, `held`, from "Demo reviewer (imported)", one of them outdated. Run both with the demo's `DIFFTATE_HOME`.

What the demo doesn't show: no file is **not on the path** (the review path names every changed file), no general thread, no dismissed thread, no `waitingForRun`, no warning, no imported comment, no agent override, and no review path run. Make them yourself if your viewer shows them: for `waitingForRun`, set the mode to live (`PUT /api/mode`), post a comment, and at once `git checkout main` in the demo repository; it lasts until the demo's run ends, about 2 seconds; a general thread or a dismissed one through the API; a new file in the demo's repository that the review path doesn't name; for a failed review path run, remove `review-path.md` and `POST /api/review-path` (the demo's agent writes nothing); for a warning, name a file twice in the demo's `review-path.md`.

## 6. Working examples

Two clients of this API ship with difftate, in the folder `difftate` runs from (`bin/difftate` there; on GitHub, `TripathyM/difftate`):

- The Neovim viewer's API client, `lua/difftate/api.lua`: finding the watcher, the token through `curl -K -`, naming the folder. The rest of `lua/difftate/` places threads, the review path and the other capabilities in Neovim.
- The browser viewer, `lib/difftate/adapters/inbound/review_api/web/`: every capability, polling every 1.5 s, in tabs: Desk check (with a `desk-check.md`), Conversation and Files changed. It signs in with a cookie instead of the token; your viewer uses the token. `main.js` starts it. `poll.js` holds the calls of one poll, and `actions.js` the calls that change something. What each part shows is made by a module that draws nothing (`page.js` for the whole page, from `files_changed.js`, `conversation.js`, `threads.js`, `file_tree.js` and `diff_rows.js`), and the `draw_*.js` modules draw it. `diff.js` reads the unified diff; `review_path.js` orders the files by the review path and builds a stop; `claims.js` builds the Desk check tab.
