# The claims format: `claims.md`

A **claim** (GLOSSARY.md, Claim) is one behaviour the change should have, with its source, its proofs and its result. A separate verifier, not the coding agent, checks the change after the coding agent says it is done, and writes its claims in `claims.md`. difftate shows them to the reviewer before the code (`GET /api/claims`, viewer guide 3.10).

difftate owns this format and how claims are shown. The verification tools make the evidence. difftate ships no claims skill and runs no verifier.

## Where it lives

- `claims.md` sits at the top of the checked-out folder, next to `review-path.md`. Never commit it: a viewer warns when git tracks it.
- Media (screenshots, videos) and the full report stay outside the repository, named by path.
- difftate reads the file again at each request: rewrite it at any time.
- The maker of `claims.md` vouches that the media it names hold no private data. difftate serves only the files `claims.md` names (`GET /api/claims/media`): a `Thumbnail:` or a markdown link in a proof, exactly as written, absolute or from the folder's top. It serves only png, jpg, gif, webm and mp4 files, known by the end of their name and by their first bytes, that are regular files and no symlink, on a path with no `..`.
- A reviewer may draw a box on a picture `claims.md` names (a `Thumbnail:` or a proof's image link) and ask about it: the browser sends a PNG of the picture with the box drawn on it, a **marked picture** (GLOSSARY.md). difftate takes one only with a claim anchor whose media path the current `claims.md` names, only as a PNG (by its first bytes) of at most 5 MB, and keeps it at `~/.difftate/pictures/<sha256>.png`, never in a repository, for good, like the review history. The thread keeps the hash only, with the media path and the box. On a video, the reviewer pauses it on a frame, or marks a range of frames, and may draw a box: the thread keeps the frame time (`{start, end}` in seconds) and the marked picture is one frame of the video. difftate takes no frames from a video: the run and `dt-export` name the video and the time for an agent that can. The coding agent's run and `dt-export` name the file for the agent to open (a run may read that folder and nothing else of `~/.difftate`); `GET /api/threads/<id>/picture` serves it, behind the token.

## Example

```markdown
# Claims

Branch: feature/magic-link
Commit: 3f2a9c1
Report: /tmp/verify-runs/42/report.html

## Magic link logs the user in
Source: "A user can log in with a link sent by email" (ticket, acceptance 1)
Result: VERIFIED
Code: `src/auth/magic_link.py:10-48,90`, `src/auth/routes.py`
Thumbnail: /tmp/verify-runs/42/login.png

- PASS: `tests/test_magic_link.py`, 4 tests
- PASS: the e2e login flow, [video](/tmp/verify-runs/42/login.webm)
- MODEL-OK: the expiry check reads right

## An expired link shows an error
Source: "An expired link says so" (ticket, acceptance 2)
Result: OPEN

- NOT RUN: the e2e expiry case, as the e2e setup can't move the clock
- QUESTION: should an expired link send a new one?

## Each link works once
Source: "A link can't be used twice" (ticket, acceptance 3)
Result: FAILED
Code: `src/auth/magic_link.py:50-60`

- FAIL: the second use logs in again
- MODEL-DOUBT: the token is never marked used
```

`tests/test_core_claims.py` reads this example.

## The grammar

**Before the first claim** (text there that is none of these lines is ignored, a `# Claims` title included):

- `Branch: <branch>`: the branch the verifier checked. Required.
- `Commit: <sha>`: the commit it checked, its sha full or short (at least 4 characters), never a branch name or `HEAD`. Required.
- `Report: <path>`: the verifier's full report. Optional.

**A claim** is a `## <title>` heading. Claims are numbered 1, 2, 3 in file order: do not number the titles. Under the heading, in any order:

- `Result: <result>`: `VERIFIED`, `FAILED` or `OPEN`. Required.
- `Source: <text>`: where the behaviour comes from, such as the ticket line, quoted. Optional, but write it: it is how the reviewer checks "is this what I asked for?".
- `Code: <files>`: the files the claim is about, each in backticks, with optional new-file line ranges as in the review path (`` `src/a.py:10-48,90` ``). Several `Code:` lines add up. Optional.
- `Thumbnail: <path>`: the one picture (png, jpg, gif) or video (webm, mp4) the viewer shows for the claim. Optional.
- One list item per **proof**: `- <VERDICT>: <text>`. The text is markdown: link other media and logs there (`[video](/tmp/run/login.webm)`).

A heading inside a fenced code block is text. Other text under a claim is ignored.

**Verdicts.** Plain pass or fail would make "not run" and "a model thinks so" look like proof:

| Verdict | Means |
|---|---|
| `PASS` | A check ran and passed: a test, an e2e run, a measurement. |
| `FAIL` | A check ran and failed. |
| `QUESTION` | Something the verifier can't decide: the reviewer decides. |
| `NOT RUN` | A check that should run but didn't. The text says why; it is required. |
| `MODEL-OK` | A model read the code and thinks it is right. No check ran. |
| `MODEL-DOUBT` | A model read the code and doubts it. No check ran. |

**Results.** `VERIFIED`: the proofs show the behaviour. `FAILED`: a proof shows it does not hold. `OPEN`: neither yet.

## Out of shape

These make the file unusable; `GET /api/claims` answers `"claims": null` with the problem and its line:

- no `Branch:` or no `Commit:` line before the first claim, or a `Commit:` that is no sha;
- a claim with no `Result:`, or a result that is not one of the three;
- a `Code:` line with no file in backticks;
- a list item under a claim with a verdict that is not one of the six;
- `NOT RUN` with no reason.

## Stale

A claim is **Stale** when its code changed after the verified commit: its result may no longer hold. The changed files are `git diff --name-only <commit>..HEAD` (commits only, not uncommitted changes). A file moved counts under its old name and its new one.

- A claim with `Code:` lines is Stale when one of their files changed.
- A claim with none is Stale when any file that is not a test changed. A test is a file in a `test`, `tests`, `spec`, `specs` or `__tests__` folder, or one named `test_*`, `*_test.*`, `*.test.*`, `*_spec.*` or `*.spec.*`.
- When git doesn't know the commit (it was rebased away, say), every claim is Stale.

The viewer also says how many commits HEAD is past the verified commit, and when the checked-out branch is not the one `claims.md` names.
