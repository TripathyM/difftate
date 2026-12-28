# difftate

A review loop: a reviewer comments on lines of a changeset, and a coding agent replies in the same thread, with the decisions recorded in the review's commits.

## Language

### Review

**Review**:
The review of one branch in one repository, against its base, like a pull request: its threads, and where each one stands. Commits don't end it, and every view shows the same review.
_Avoid_: session (that word belongs to the coding agent), diff, pull request

**View**:
The part of a review's changes that the reviewer looks at: all of them, one commit, the last few commits, or only the staged or unstaged changes. A thread written in any view belongs to the review. A thread whose code the view doesn't show is listed, but not placed on a line.
_Avoid_: range, filter, review (a view is not a separate review)

**Review history**:
The record of every thread, comment and reply, every Done mark, viewed mark and focus, from every review on this machine. It is never deleted, and outlives the repositories it came from.
_Avoid_: log, archive

**Outdated**:
A thread whose anchor no longer points at what it was written on: the anchored code changed, or the anchored AC entry or proof is no longer in `desk-check.md`. It stays in the review, and shows the code or the copy of the entry it was written on.

**Viewed file**:
A file of the changeset that the reviewer marked as read. It stays viewed in every view, across reloads and commits, until the file's diff changes; then the mark is cleared.
_Avoid_: seen, reviewed, read

**Focus**:
The file the reviewer has open in a viewer now, or none: idle, away from the viewer, or reading threads. A viewer reports each change; difftate keeps each one in the review and the review history, and reads the time per file from them. The review keeps no current file.
_Avoid_: current file, active file, presence

**Feedback**:
Where the reviewer's time went in a review, read from its focus when asked: each changed file's minutes beside the review path's estimate (a stop's covers its side files), and the idle time, left out. Across the last 7 days' reviews in the review history, it is the reviewer's habits: the read and skim stops' time against their estimates, and the kinds of files with no time and no comment. Facts only: nothing reads the code or the comments.
_Avoid_: report, stats, analytics

**Review mode**:
How a review sends the reviewer's comments to the coding agent: live or batched. Each review has one. While the reviewer hasn't chosen it, a review takes the mode of the review its folder showed before it, never another folder's; a folder's first review is live. A mode taken that way is **carried**. It sends nothing: a review with a held comment stays batched.
_Avoid_: setting, flag

**Live**:
The review mode in which each comment is dispatched as soon as the reviewer writes it.

**Batched**:
The review mode in which each new comment is held until the reviewer submits, like a pending review on a pull request.
_Avoid_: draft, pending

**Held comment**:
A reviewer's comment in a batched review that waits for a submit: no run has been sent it, and no submit covers it. No run is shown it. A thread a run is working on, or one that still waits with a comment submitted before, keeps that state and says it has a held comment. On a resolved or dismissed thread it is neither listed nor sent, and it is held again when the thread is opened.

**Submit**:
The reviewer sends a batched review's held comments to the coding agent, as one run: all of them, or one thread's alone, which leaves the others held. A submit sends what was held when it was made, and nothing else: what is sent can't be taken back. Changing a review from batched to live submits them all.
_Avoid_: publish, send, finish

**Done**:
A reviewer has finished a review at one commit, whether they went through the code or skipped it. A new commit on the branch, or the reviewer undoing it, makes the review not done again. Only a reviewer marks it. Each Done keeps the text of the review path as it was then (none, with no file) in the review and its review history.
_Avoid_: approved (it gates nothing), finished, closed, reviewed

**Thread**:
A conversation about one anchor, or about the changeset as a whole (a general thread).
_Avoid_: comment (a thread holds comments), issue

**Anchor**:
Where a thread is attached. A thread has one of two kinds:
- **Code anchor**: a file, a side, a line range, and the code on those lines when the thread was opened. When only the line numbers of its code change, the anchor moves with it; when the code itself changes, the thread is outdated.
- **AC anchor** (`acAnchor`): an entry of the desk check, and optionally one of its proofs, with a copy of what the reviewer saw. How the thread finds its entry again is in ADR 0012.
_Avoid_: location, position, follow (that is what the Watcher does with the branch)

**Side**:
The version of a file that an anchor points into: old (before the change) or new (after it).

**Reviewer**:
Whoever writes comments that the coding agent must answer: the user, or a separate reviewing agent. It is the role the rules check.
_Avoid_: user (as a role)

**Reviewer name**:
Which reviewer wrote a comment or changed a thread status, such as `security-bot`: the name the reviewer gives, or the user's git name when they give none. A comment written before reviewer names has none.
_Avoid_: author (that is the role: reviewer, coding agent or difftate), user name

**Agent name**:
Which coding agent wrote a reply. For a run, it is the name in the agent list. For an exported session, it is the name given to `dt-export --name`. A reply written before agent names has none. It is always shown after its role ("agent opus"), as a reviewer name is ("reviewer security-bot").
_Avoid_: author (that is the role), signature, session name

**Comment**:
A reviewer's message in a thread.
_Avoid_: reply (that is the coding agent's), message

**Reply**:
The coding agent's answer in a thread.
_Avoid_: response, comment

**Note**:
A message that difftate itself writes in a thread to show progress: a queued note or a progress note. A note never answers anything.
_Avoid_: status comment, system comment

**Thread status**:
Open, resolved or dismissed. Only a reviewer changes it.
_Avoid_: state (that is where the thread stands in the loop)

**Thread state**:
Where an open thread stands in the loop: **held** (it has a held comment, no run has it and nothing submitted in it still waits; no run sees the thread until the reviewer submits), **waiting** (it has a reviewer's comment that no run has been sent yet), **queued** (waiting while a run handles other threads), **working** (a run has it), **replied** (the coding agent spoke last) or **failed** (its run ended with no reply to it).
_Avoid_: pending, status

### Changes

**Base**:
The branch a review compares against, such as `main`.
_Avoid_: ref, target

**Changeset**:
The changes from the base to the files on disk.
_Avoid_: patch, diff (fine in speech; the model's word is changeset)

### Dispatch

**Dispatch**:
Sending the waiting threads to the coding agent, as one run.

**Run**:
One time the coding agent works on a set of threads. It ends replied or failed. A **review path run** is the one other kind: it works on no thread.
_Avoid_: job, call

**Step**:
One action the coding agent takes during a run, such as reading a file or running a command.
_Avoid_: tool, tool call

**Queued note**:
The note on a thread that became waiting while a run was busy with other threads. While its thread is held, it says that instead.

**Progress note**:
The note a run keeps on each of its threads: its steps while it works, then one line that says it finished or failed.
_Avoid_: status comment, checklist

**Watcher**:
The one difftate process on a machine. For each checked-out folder it is asked about (a repository itself, or one of its worktrees), it opens the review of the branch checked out there, watches its threads, and dispatches runs in that folder. It follows each folder's branch: between runs, it moves to that branch's review.
_Avoid_: server, daemon, watcher of a folder

### Coding agent

**Coding agent**:
The agent that replies to threads and changes the code, such as Claude Code or OpenCode: in a run, or in an agent session the reviewer started with an export. It need not be the agent that wrote the code: it learns the decisions behind the code from the review's commit messages.
_Avoid_: agent (alone: a reviewing agent is an agent too), implementer, tool, bot, AI, model

**Agent list**:
The machine's list of coding agents that can reply, in `agents.toml` in the difftate folder: each a name, the coding agent (Claude Code or OpenCode), the command (a program, never a shell alias) with the environment it needs, and an optional model, plus the default, which a list of one agent need not name. It is the only thing that says which coding agents can reply: with none, nothing replies. The repository's agent (`difftate agent <name>`, in its git config) is one of them; a run uses the review's agent override, else the repository's, else the default, as they are when it starts.
_Avoid_: agents file, config (alone)

**Agent override**:
The agent from the agent list a reviewer chose for one review, from any viewer; they can clear it. It is a review event, kept in the review and its review history like the review mode, and only a reviewer sets it. A run in flight keeps its agent: the next run uses the override.
_Avoid_: agent setting (that is the repository's), account switch

**Agent session**:
The coding agent's conversation: during one run, which it starts fresh with the review's threads and commit messages (a review path run: with how to write the path) and ends with; or one the reviewer runs, given an export.
_Avoid_: session (alone), conversation

**Export**:
A copy of a review for an agent session that the reviewer starts: its commit messages, every thread in full with its thread status and thread state, which threads need an answer (open ones no reply answers yet), and how to reply. It says nothing about what to do: the reviewer says that in the session. An export can hold one thread alone (the intro, the commit messages, that thread in full and how to reply), for a session about that thread. Exporting changes no thread.
_Avoid_: handoff, dump, snapshot, share (that is for another reviewer)

### Sharing

**Share**:
A reviewer writes a review's open threads to a file for another reviewer of the same branch: the reviewers' comments with their reviewer names, and the code they are on. Replies and notes are left out. Sharing changes no thread.
_Avoid_: export (that is for an agent session), publish, sync

**Import**:
A reviewer adds the threads and comments of a shared file to their own batched review. Only what the review doesn't have yet is added, and nothing already there changes. An open thread that gets an imported comment has a held comment. While the review is batched, no run sees an imported comment until a submit names its thread. A thread whose code isn't in this checkout is outdated from the start. The reviewer name of an imported comment ends with "(imported)": the name is what the file says, not proof of who wrote it.
_Avoid_: load, merge, sync

### Review path

**Review path**:
The coding agent's reading order for a review's changed files: a tree of stops, each with questions and answers, in `review-path.md` at the worktree root. The coding agent writes it; a viewer follows it. It names the branch it was written for (`branch:`), and is the path of that branch's review only.
_Avoid_: tour, walkthrough, guide

**Review path run**:
A run of the coding agent that writes the review path instead of answering threads. The reviewer asks for it (`difftate --review-path`); none starts by itself, nor when the branch has a path that fits its changeset. It goes beside the runs on threads, is no review event, and shows where the path goes, not in a thread. difftate checks what it wrote and puts it in place. The agent session that wrote the branch writes a better path: it knows the ticket.
_Avoid_: path generation, review path job

**Overview**:
The text before the first stop in `review-path.md`: the coding agent's general note on the path, such as which stops have new behaviour, which are moves, what to skim. A viewer shows it above the stops, and nothing when there is none.
_Avoid_: intro (that is the API field's name), preamble, summary

**Stop**:
A numbered file on the review path, with its questions and optional line ranges. The numbers are the reading order.
_Avoid_: step (that is one action in a run), node

**Key stop**:
A stop marked ★: one that matters most, where the reviewer should slow down.
_Avoid_: important, starred

**Depth**:
How closely a stop is read: `read` or `skim`, written as `Depth: read, 10 min` under the stop's heading, with the agent's estimate in minutes for the stop and its side files. A key stop is always `read`. A stop with no depth line counts as `read` and has no estimate.
_Avoid_: priority, effort

**Side file**:
A file read together with its stop. It has no number of its own.
_Avoid_: child, sub-stop

**Question**:
One question on a stop, with its answer. A stop's text is its questions; the word *note* stays difftate's own message in a thread.
_Avoid_: note, summary, description

**Spec**:
A test the coding agent names under a stop (`Spec: file "test name"`) because it shows the stop's behaviour. The preview lists it; difftate does not run or open it.
_Avoid_: test case

**Path section**:
Named text after the stops (such as "State flow") that a stop can point to by name.
_Avoid_: appendix

**Skipped file**:
A changed file the review path names as not worth reading, with a reason (such as "lockfile only" or "generated"). It is on the path, listed after the stops.
_Avoid_: ignored, excluded (and not the same as skipping a whole review, which Done allows)

**Not on the path**:
The changed files the review path does not name, listed after the last stop.
_Avoid_: uncovered, missing

### Desk check

**Acceptance criterion (AC)**:
One behaviour the change should have, planned before the code (at kickoff), from the ticket or from the grill. Each has its **scenarios** (Given / When / Then), numbered S1, S2.
_Avoid_: claim, case, requirement

**Desk check**:
The check, after the build, that proves each AC, by a separate agent, not the coding agent. It writes `desk-check.md` at the worktree root, never committed: the branch and commit it checked, and one entry per AC with its `AC:` line (the AC's number and the scenarios its proofs cover), its source (the ticket line it comes from), its proofs and its result (VERIFIED, FAILED or OPEN) (`docs/desk-check-format.md`). Each proof has a verdict (PASS, FAIL, QUESTION, NOT RUN, MODEL-OK or MODEL-DOUBT). An entry is **Stale** when its code changed after the checked commit: its result may no longer hold.
_Avoid_: claims, verification, check (alone)

**Not in the ACs**:
A change no AC asked for: a changed file no entry's `Code:` line names (the viewer lists them), or a behaviour the desk check found (an entry titled `Not in the ACs: …`). The person makes it an AC or calls it unwanted; the desk check never adds an AC.
_Avoid_: not claimed, uncovered

**Marked picture**:
A desk check entry's picture with a box the reviewer drew on it, sent with their question on that entry or proof so the coding agent sees the spot. On a video, it is one frame of it (the box may be left out), and the AC anchor keeps the frame time: one paused frame, or a range of frames. The AC anchor keeps the picture's media path and the box as numbers; difftate keeps the picture itself by its hash in the difftate folder of the machine, never in a repository, for good, like the review history. It stays with its thread when the desk check's media is gone or the thread is Outdated.
_Avoid_: screenshot (the desk check's picture is the screenshot; the marked picture is the reviewer's), annotation, markup, pin

### Viewing

**Viewer**:
Where the reviewer reads a review and writes comments: a bundled viewer, or one the reviewer's own agent built for their editor. A viewer never starts the watcher.
_Avoid_: UI, frontend, client

**Bundled viewer**:
A viewer that ships with difftate: the browser and the Neovim viewer. It uses only what any other viewer can use.
_Avoid_: built-in viewer, official viewer

**Capability**:
One thing difftate can do that a viewer may use, such as threads, the review path or batched mode, with the rules that come with it. A viewer uses the capabilities it wants; none is required.
_Avoid_: feature, must

**Viewer guide**:
What a coding agent reads to build a viewer: the review API, difftate's capabilities, where to start, and how to check the work against the demo review.
_Avoid_: recipe, SDK, docs

**Demo review**:
A throwaway review with one example of each capability, to check a viewer against. It has a difftate folder and a watcher of its own, beside the machine's: none of it joins the review history, and it goes when the demo is removed.
_Avoid_: sample, fixture, test review

**Neovim viewer**:
The viewer inside the reviewer's own Neovim: the review's threads shown on the real files, which the reviewer reads, edits and moves through with their own editor.
_Avoid_: Review tab (a tab is the board's idea, not difftate's: difftate opens no host), nvim plugin
