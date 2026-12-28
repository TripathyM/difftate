"""The Changes context's driven ports: reading the code, and placing the review path.

A code reader hands back plain data and decides nothing: whether a thread
moved with its code or is outdated is decided in model.py. The git adapter
(adapters/outbound/git) plugs git in; tests use a fake code reader. Both run
one contract (tests/test_code_reader_contract.py).

A file is named by an id: where the code reader keeps that version of it
(the git adapter: its blob). The same file with the same text has the same
id, so a file that is its snapshot has the snapshot's id.
"""
from __future__ import annotations

from typing import BinaryIO, Collection, Dict, List, Optional, Protocol, Sequence

from .model import Changeset, ChangesSince, FileInView, Hunk, LinesOfFile, Snapshot


class ForReadingTheCode(Protocol):
    # ── For a new thread ─────────────────────────────────────────────────────
    def snapshot(self, file: str, side: str, view: str, start_line: int, end_line: int) -> Snapshot:
        """<file> on <side> ("old" or "new") of <view> ("" for all changes) as it
        is now, kept so a thread can move with its code later, and the code on
        lines <start_line>..<end_line> in it. Raises the core's CouldNotRead
        when the code can't be read."""
        ...

    def keep(self, file_ids: Collection[str]) -> None:
        """Keep the files <file_ids> for as long as the review lasts: every
        snapshot its threads had. Only ever adds: a file it was asked to keep
        before stays kept, asked for again or not. Raises the core's
        CouldNotRead when they can't be kept."""
        ...

    # ── For moving threads with their code ───────────────────────────────────
    def versions(self, files: Sequence[FileInView]) -> Dict[FileInView, Optional[str]]:
        """{each of <files>: its id now, or None when it isn't there}. A file
        that can't be read now is left out, so nothing is decided on it."""
        ...

    def hunks(self, from_id: str, to_id: str) -> Optional[List[Hunk]]:
        """The diff from one file to another, with no context lines, in order.
        None when <from_id> is gone (a snapshot lost to git gc, say). Raises
        the core's CouldNotRead when the diff can't be read."""
        ...

    def code_on_lines(self, file_id: str, start_line: int, end_line: int) -> Optional[str]:
        """The code on lines <start_line>..<end_line> of a file; None when it
        has no such lines (or there is no such file)."""
        ...

    def code_on_lines_of(self, places: Collection[LinesOfFile]) -> Dict[LinesOfFile, Optional[str]]:
        """The same for many <places> at once, each file read once: {each of
        them: its code, or None}."""
        ...

    # ── The checked-out branch ───────────────────────────────────────────────
    def on_branch(self) -> bool:
        """Whether the review's branch is checked out now. When it isn't, the
        files on disk are another branch's."""
        ...

    def checked_out_branch(self) -> Optional[str]:
        """What a review of the checkout now would be of: the checked-out
        branch, or the commit standing in for it. None when it can't be said."""
        ...

    def branch_name(self) -> Optional[str]:
        """The name of the review's branch, whichever is checked out. A review
        of a commit (of the base branch itself) has the base branch's name
        while that is checked out, and its commit's id, which is no branch's
        name, while another branch is; None on a detached HEAD."""
        ...

    def head_commit(self) -> Optional[str]:
        """The commit the review's branch is at now, whichever branch is checked
        out (a review of the base branch itself is of one commit). None when the
        repository has no such branch: after a merge and a delete, say."""
        ...

    # ── The changeset ────────────────────────────────────────────────────────
    def has_view(self, view: str) -> bool:
        """Whether <view> is a view here: "" (all changes), staged, unstaged, or
        a commit this checkout has."""
        ...

    def changeset(self, view: str) -> Changeset:
        """The review's changeset in <view> ("" for all changes), with the
        versions it shows of each file: each one it names can be read later
        (code_on_lines, hunks), even once the file changed again. Raises the
        core's NotFound when <view> is no view (it names no commit), and
        CouldNotRead when the changeset can't be read."""
        ...

    def diff_hashes(self) -> Dict[str, str]:
        """{file: the hash of its diff in the changeset (all changes) now}, for
        every file in it. A commit doesn't change a file's diff hash; any edit
        to the file does. Raises the core's CouldNotRead when the changeset
        can't be read."""
        ...

    # ── The review's commits ─────────────────────────────────────────────────
    def commit_messages(self) -> List[str]:
        """The message (subject, then body, with no blank lines around it) of
        each commit from the base to the review's branch, oldest first,
        whatever the view; a commit with an empty message says nothing, so it
        is left out. Empty when
        there are none: no commit yet, or a review on the base branch itself.
        Raises the core's CouldNotRead when they can't be read."""
        ...

    # ── The review path ──────────────────────────────────────────────────────
    def review_path_text(self) -> Optional[str]:
        """The text of review-path.md at the top of the checked-out folder, as
        it is now (the coding agent writes it there, outside the changeset);
        None when there is no such file. Read each time it is asked. Raises the
        core's CouldNotRead when it is there but can't be read."""
        ...

    # ── The claims ───────────────────────────────────────────────────────────
    def claims_text(self) -> Optional[str]:
        """The text of desk-check.md at the top of the checked-out folder, as it is
        now (a verifier writes it there, never committed); None when there is
        no such file. Read each time it is asked. Raises the core's
        CouldNotRead when it is there but can't be read."""
        ...

    def claims_tracked(self) -> bool:
        """Whether git tracks desk-check.md: it was committed or added by mistake."""
        ...

    def open_media(self, path: str) -> Optional[BinaryIO]:
        """The file at <path>, one that desk-check.md names (absolute, or from the
        top of the checked-out folder), open for reading; None when it is no
        regular file there."""
        ...

    def changes_since(self, commit: str) -> Optional[ChangesSince]:
        """What changed from <commit> to the checked-out HEAD (committed
        changes only); None when the repository has no such commit."""
        ...


class ForPlacingTheReviewPath(Protocol):
    def exclude(self) -> None:
        """Keep the folder's review-path.md out of the changeset and of any
        commit, whoever writes it. Raises the core's CouldNotRead when it can't."""
        ...

    def place(self, text: str) -> None:
        """Make <text> the review-path.md at the top of the checked-out folder,
        in one step (a reader never sees half of it), out of the changeset and
        of any commit. Raises the core's CouldNotRead when it can't."""
        ...
