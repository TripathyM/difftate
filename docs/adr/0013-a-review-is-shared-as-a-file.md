---
status: accepted
---

# A review is shared as a file, and what is imported is held

Two reviewers of one branch, each with their own difftate, had no way to see each other's comments. A reviewer now shares a review's open threads as a file and sends it however they like; the other imports it into their own review. There is no shared server: the watcher stays on this machine, with its one token (ADR 0008). An imported comment can become an instruction to a coding agent that edits files, and its reviewer name is only what the file says. So imported threads are held, import refuses a live review, and every imported name ends with "(imported)". Nothing from a file reaches a coding agent until the reviewer submits it, one thread alone or all of them.

Decided while grilling (2026-12-23); specs #382 and #383. The number skips 0012, which the claims pilot uses on its own branch.

## Considered options

- **A shared server, or live collaboration.** Both reviewers would see one review, but difftate would need accounts, a network address and a way to settle conflicts.
- **A separate "imported" thread state**, which Submit skips until the reviewer accepts each thread. Safer against submitting everything unread, but it adds a state and an action to every viewer.
- **Switching a live review to batched on import.** One step less, but import would change how the review works without being asked.
- **Sharing the coding agent's replies too.** They describe the sharer's checkout, and an imported reply could make a thread look answered.
- **A signature on the file.** It would prove who sent it, not that the comments are safe to act on, and both sides would have to manage keys.

## Consequences

- Import goes through the watcher, so the store keeps one writer (ADR 0006).
- The file keeps each thread's and comment's id. Importing again adds only what is missing, and replies can come back later on the same ids.
- The file has a format version. Import refuses a newer one, a file for another branch and a file it can't read in full; nothing is imported then.
- The file needs no copy of the reviewed files. A snapshot's id is git's own id for the content, so a checkout that has that version can move the thread to its lines. One that doesn't compares the shared code with the same lines; when they differ, the thread is outdated from the start.
- A plain Submit, or a change to live, sends the held imported comments with the reviewer's own.
- A submit sends the comments that are held as it is made, the reviewer's own and imported alike, and no others (changed by #396; before, a submit of all also covered the reviewer's own comments on closed threads). A comment on a resolved or dismissed thread isn't held, so no submit takes it and no run's prompt shows it; it is held again when the thread is opened. A thread a run has can hold a comment: it is listed as held, so a submit takes it. The "submitted" event names the comments it sent; one written before names none, and is read by the old rule. In a live review nothing is held: opening a thread again sends the comment, an imported one only when its thread is open.
- The file holds code and the comments as written. It holds no folder paths of difftate's, but a comment may quote one.
