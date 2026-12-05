# The desk check format: `desk-check.md`

A **desk check** (GLOSSARY.md, Desk check) proves each **acceptance criterion** (AC) of a change after it is built. A separate agent, not the coding agent, runs it and writes it in `desk-check.md`: one entry per AC, with its source, its scenarios, its proofs and its result. difftate shows it to the reviewer before the code (`GET /api/desk-check`, viewer guide 3.9), with the changed files no entry names.

difftate owns this format and how a desk check is shown. The desk check tools make the evidence. difftate ships no desk check skill and runs no desk check.

## Where it lives

- `desk-check.md` sits at the top of the checked-out folder, next to `review-path.md`. Never commit it: a viewer warns when git tracks it.
- Media (screenshots, videos) and the full report stay outside the repository, named by path.
- difftate reads the file again at each request: rewrite it at any time.
- The maker of `desk-check.md` vouches that the media it names hold no private data. difftate serves only the files `desk-check.md` names (`GET /api/desk-check/media`): a `Thumbnail:` or a markdown link in a proof, exactly as written, absolute or from the folder's top. It serves only png, jpg, gif, webm and mp4 files, known by the end of their name and by their first bytes, that are regular files and no symlink, on a path with no `..`.
- A reviewer may draw a box on a picture `desk-check.md` names (a `Thumbnail:` or a proof's image link) and ask about it: the browser sends a PNG of the picture with the box drawn on it, a **marked picture** (GLOSSARY.md). difftate takes one only with an AC anchor whose media path the current `desk-check.md` names, only as a PNG (by its first bytes) of at most 5 MB, and keeps it at `~/.difftate/pictures/<sha256>.png`, never in a repository, for good, like the review history. The thread keeps the hash only, with the media path and the box. On a video, the reviewer pauses it on a frame, or marks a range of frames, and may draw a box: the thread keeps the frame time (`{start, end}` in seconds) and the marked picture is one frame of the video. difftate takes no frames from a video: the run and `dt-export` name the video and the time for an agent that can. The coding agent's run and `dt-export` name the file for the agent to open (a run may read that folder and nothing else of `~/.difftate`); `GET /api/threads/<id>/picture` serves it, behind the token.

## Example

```markdown
# Desk check

Branch: feature/magic-link
Commit: 3f2a9c1
Report: /tmp/desk-checks/42/report.html
Desk check: 1 VERIFIED, 1 OPEN, 1 FAILED

## Magic link logs the user in
AC: 1 (S1, S2)
Source: "A user can log in with a link sent by email" (ticket, acceptance 1)
Result: VERIFIED
Code: `src/auth/magic_link.py:10-48,90`, `src/auth/routes.py`
Thumbnail: /tmp/desk-checks/42/login.png

- PASS: `tests/test_magic_link.py`, 4 tests
- PASS: the e2e login flow, [video](/tmp/desk-checks/42/login.webm)
- MODEL-OK: the expiry check reads right

## An expired link shows an error
AC: 2 (S3)
Source: "An expired link says so" (ticket, acceptance 2)
Result: OPEN

- NOT RUN: the e2e expiry case, as the e2e setup can't move the clock
- QUESTION: should an expired link send a new one?

## Each link works once
AC: 3
Source: "A link can't be used twice" (ticket, acceptance 3)
Result: FAILED
Code: `src/auth/magic_link.py:50-60`

- FAIL: the second use logs in again
- MODEL-DOUBT: the token is never marked used
```

`tests/test_core_claims.py` reads this example.

## The grammar

**Before the first entry** (text there that is none of these lines is ignored: a `# Desk check` title, or a summary line such as `Desk check: 3 VERIFIED, 1 FAILED, 1 OPEN`):

- `Branch: <branch>`: the branch the desk check checked. Required.
- `Commit: <sha>`: the commit it checked, its sha full or short (at least 4 characters), never a branch name or `HEAD`. Required.
- `Report: <path>`: the desk check's full report. Optional.

**An entry** is a `## <title>` heading, one per AC. Entries are numbered 1, 2, 3 in file order: do not number the titles. Under the heading, in any order:

- `AC: <n>` or `AC: <n> (<scenario>, <scenario>)`: the AC's number in the spec, and the scenarios its proofs cover (`AC: 2 (S1, S3)`). `<n>` is a whole number; a scenario is a name with no space, comma or bracket, such as `S1`. One per entry. Optional: an entry with none (an old file, or a behaviour no AC asked for) shows its place in the file instead.
- `Result: <result>`: `VERIFIED`, `FAILED` or `OPEN`. Required.
- `Source: <text>`: where the AC comes from, such as the ticket line, quoted. Optional, but write it: it is how the reviewer checks "is this what I asked for?".
- `Code: <files>`: the files the AC is about, each in backticks, with optional new-file line ranges as in the review path (`` `src/a.py:10-48,90` ``). Several `Code:` lines add up. Optional. A changed file no `Code:` line names is listed under **Not in the ACs**.
- `Thumbnail: <path>`: the one picture (png, jpg, gif) or video (webm, mp4) the viewer shows for the entry. Optional.
- One list item per **proof**: `- <VERDICT>: <text>`. The text is markdown: link other media and logs there (`[video](/tmp/run/login.webm)`).

A heading inside a fenced code block is text. Other text under an entry is ignored.

**A behaviour no AC asked for** is an entry like any other, titled `Not in the ACs: <behaviour>`, with no `AC:` line, `Result: OPEN` and a `QUESTION` proof: the person makes it an AC or calls it unwanted.

**What the viewer calls an entry**: `AC <n>` from its `AC:` line (`AC 2 · <title>`); with no `AC:` line, `Entry <place>`.

**Verdicts.** Plain pass or fail would make "not run" and "a model thinks so" look like proof:

| Verdict | Means |
|---|---|
| `PASS` | A check ran and passed: a test, an e2e run, a measurement. |
| `FAIL` | A check ran and failed. |
| `QUESTION` | Something the desk check can't decide: the reviewer decides. |
| `NOT RUN` | A check that should run but didn't. The text says why; it is required. |
| `MODEL-OK` | A model read the code and thinks it is right. No check ran. |
| `MODEL-DOUBT` | A model read the code and doubts it. No check ran. |

**Results.** `VERIFIED`: the proofs show the AC holds. `FAILED`: a proof shows it does not. `OPEN`: neither yet.

## Out of shape

These make the file unusable; `GET /api/desk-check` answers `"deskCheck": null` with the problem and its line:

- no `Branch:` or no `Commit:` line before the first entry, or a `Commit:` that is no sha;
- an entry with no `Result:`, or a result that is not one of the three;
- an `AC:` line that is not `<n>` or `<n> (<scenario>, …)`, or a second one in the same entry;
- a `Code:` line with no file in backticks;
- a list item under an entry with a verdict that is not one of the six;
- `NOT RUN` with no reason.

## Stale

An entry is **Stale** when its code changed after the checked commit: its result may no longer hold. The changed files are `git diff --name-only <commit>..HEAD` (commits only, not uncommitted changes). A file moved counts under its old name and its new one.

- An entry with `Code:` lines is Stale when one of their files changed.
- An entry with none is Stale when any file that is not a test changed. A test is a file in a `test`, `tests`, `spec`, `specs` or `__tests__` folder, or one named `test_*`, `*_test.*`, `*.test.*`, `*_spec.*` or `*.spec.*`.
- When git doesn't know the commit (it was rebased away, say), every entry is Stale.

The viewer also says how many commits HEAD is past the checked commit, and when the checked-out branch is not the one `desk-check.md` names.

## Summary

Above the entries, the viewer shows one line with how many entries are VERIFIED, FAILED, OPEN and Stale, each counted once: `3 VERIFIED · 1 FAILED · 1 OPEN · 1 Stale`. VERIFIED counts the entries that hold (VERIFIED and not Stale), Stale the VERIFIED entries that are Stale; FAILED and OPEN count by result, Stale or not. Counts of 0 are shown. difftate makes the counts, not the `Desk check:` line before the first entry, which it ignores. There is no summary when there is no `desk-check.md`, when it can't be read, or when it is for another branch.

A whole-review export (`dt-export`, `GET /api/export`) holds the same line in a `## Desk check` part, with the file and the verified commit: `desk-check.md, verified at abc1234, 2 commits behind: 3 VERIFIED · 1 FAILED · 1 OPEN · 1 Stale`. When there are no counts it says why: the file can't be read (and the problem), or it is for another branch.

## Not in the ACs

At the end of the Desk check tab, the viewer lists each file Files changed shows (the changeset in the view shown) that no entry names in a `Code:` line, under "Not in the ACs"; each opens the file in Files changed. Nothing is listed when every changed file is named, when there is no `desk-check.md` or it can't be read, or when it is for another branch.
