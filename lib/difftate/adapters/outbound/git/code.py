"""The code reader on git, for the review of a branch against its base.

When a thread is written, its anchor gets a snapshot: the whole file on that
side of the view it was written in, written to git's object database (in all
changes, the file on disk for the new side, uncommitted too; the file where
the branch left the base for the old side). A file's id is its blob. Later,
the core diffs the snapshot against that file now (hunks, with `git diff
-U0` on the two blobs) and decides whether the thread moved with its code or
is outdated (core/changes/model.py).

The changeset names the versions a viewer shows: the blobs of its diff, each
one written to the object database, so a thread written on a version the
viewer showed moves with its code from there, even when the file changed
after the viewer showed it. A viewer polls the changeset, then the viewed
files: their diff hashes come from the same diff of all changes, while it is
the poll lasts and the files it names haven't changed, so a poll runs one git
diff.

Nothing in git refers to a blob written that way, so git gc prunes it in time
(gc.pruneExpire, two weeks by default). The snapshots the core keeps stay
reachable from a ref of difftate's own, refs/difftate/<review id>: a tree
whose entries are the snapshot blobs, each named by its id. It only grows,
so every snapshot of the review stays for its review history; only a review
that is gone loses its ref (forget_kept_snapshots). A tree, not a commit, so
there is nothing to sign and `git log --all` doesn't show it. A plain `git
push` sends only refs/heads and refs/tags, never this ref.
"""
from __future__ import annotations

import io
import os
import re
import stat
import subprocess
import tempfile
import time
from dataclasses import replace
from typing import BinaryIO, Callable, Collection, NamedTuple, Dict, FrozenSet, Iterable, Iterator, List, Optional, Sequence, Set, Tuple

from ....core.changes.model import Changeset, ChangesSince, FileInView, Hunk, LinesOfFile, Snapshot, Versions
from ....core.review.model import CouldNotRead, NotFound
from . import repository
from .diff_hashes import blob_ids, diff_hashes, paths

OBJECT_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")  # a full object id (SHA-1 or SHA-256)
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)
REVIEW_PATH = "review-path.md"  # the review path, at the top of the checked-out folder
CLAIMS = "desk-check.md"  # the desk check, at the top of the checked-out folder
SNAPSHOT_REFS = "refs/difftate/"  # + a review's id: the ref that keeps its snapshots
# How long the diff of all changes read for a changeset serves its diff hashes
# too: a viewer's poll asks for both within it (the Neovim viewer's poll, lua/difftate/init.lua)
ONE_POLL = 1.0  # seconds


class DiffRead(NamedTuple):
    """A diff of all changes as read: <at> the clock's time, with the index
    and each file it names as they were on disk then (<on_disk>)."""
    diff: str
    at: float
    on_disk: Tuple[Optional[tuple], ...]


def forget_kept_snapshots(cwd: str, reviews: Iterable[str]) -> None:
    """Drop the ref of every review that isn't one of <reviews> (their ids):
    the snapshots of a review that is gone can go. A ref git can't drop now
    is dropped next time."""
    names = repository.git(cwd, "for-each-ref", "--format=%(refname)", SNAPSHOT_REFS)
    still = {SNAPSHOT_REFS + r for r in reviews}
    for ref in (names or "").split():
        if ref not in still:
            repository.git(cwd, "update-ref", "-d", ref)


class GitCodeReader:
    """Reads the code of the review <review_id> of <branch> against <base>,
    in the repository at <cwd>. It plugs into ForReadingTheCode."""

    def __init__(self, cwd: str, base: str, branch: str, review_id: str,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.cwd = cwd
        self.clock = clock
        self.base = base
        self.branch = branch
        self.top = repository.git(cwd, "rev-parse", "--show-toplevel") or cwd
        self.ref = SNAPSHOT_REFS + review_id
        self._kept: Optional[Tuple[FrozenSet[str], str]] = None  # what it last kept, and the ref's tree then
        self._hashed: Dict[str, Tuple[tuple, str]] = {}  # path: (its stat, its blob)
        self._diffs: Dict[Tuple[str, str], Tuple[Hunk, ...]] = {}  # (blob, blob): hunks
        self._stored: Set[str] = set()  # blobs known to be in git's object database
        git_dir = repository.git(cwd, "rev-parse", "--absolute-git-dir")
        self._index_file = os.path.join(git_dir, "index") if git_dir else None
        # The last diff of all changes read: when, and the index and the files it names then
        self._all_changes: Optional[DiffRead] = None

    def _run(self, *args: str, stdin: Optional[str] = None) -> Tuple[int, str]:
        # Files in any encoding: only the line structure matters here
        r = subprocess.run(["git", "-C", self.top, *args], capture_output=True, text=True, errors="replace",
                           input=stdin)
        return r.returncode, r.stdout

    # ── Where each version of a file is ──────────────────────────────────────
    def _blob_on_disk(self, file: str) -> Optional[str]:
        """The file on disk, written to git's object database: its blob, or None
        when there is no such file. Raises CouldNotRead when git fails."""
        path = os.path.join(self.top, file)
        if not os.path.realpath(path).startswith(os.path.realpath(self.top) + os.sep):
            return None  # not a file of this repository
        try:
            st = os.stat(path)
        except (FileNotFoundError, NotADirectoryError):
            return None
        except OSError as e:
            raise CouldNotRead(str(e))
        if stat.S_ISDIR(st.st_mode):
            return None  # a folder is there now, not the file
        key = (st.st_ino, st.st_size, st.st_mtime_ns)
        if self._hashed.get(path, (None,))[0] == key:
            return self._hashed[path][1]
        code, out = self._run("hash-object", "-w", "--", path)
        if code != 0:
            if not os.path.exists(path):
                return None
            raise CouldNotRead(f"could not read {file}")
        self._hashed[path] = (key, out.strip())
        return out.strip()

    def _branch_left_base(self) -> str:
        code, out = self._run("merge-base", self.base, "HEAD")
        if code != 0:
            raise CouldNotRead("no merge base")
        return out.strip()

    def _blob_at(self, commit: str, file: str) -> Optional[str]:
        """The file's blob in <commit> ("" for the index)."""
        code, out = self._run("rev-parse", "--verify", "--quiet", f"{commit}:{file}")
        return out.strip() if code == 0 else None

    def _in_view(self, file: str, side: str, view: str, left: Optional[str] = None) -> Optional[str]:
        """The file's blob on <side> of <view> (None when it isn't there): all
        changes compare where the branch left the base (<left>, found when not
        given) with the files on disk; a commit, that commit with them; staged,
        HEAD with the index; unstaged, the index with the files on disk."""
        if side == "new":
            return self._blob_at("", file) if view == "staged" else self._blob_on_disk(file)
        if not view:
            return self._blob_at(left or self._branch_left_base(), file)
        return self._blob_at({"staged": "HEAD", "unstaged": ""}.get(view, view), file)

    # ── The port ─────────────────────────────────────────────────────────────
    def snapshot(self, file: str, side: str, view: str, start_line: int, end_line: int) -> Snapshot:
        blob = self._in_view(file, side, view)
        commit = repository.head(self.cwd) or ""
        if blob is None:
            return Snapshot(None, commit, None)
        return Snapshot(blob, commit, self.code_on_lines(blob, start_line, end_line))

    def keep(self, file_ids: Collection[str]) -> None:
        wanted = frozenset(file_ids)
        tree = self._ref_now()
        # Every poll asks: git writes only when there is a snapshot the ref may not hold
        if self._kept is not None and wanted <= self._kept[0] and tree == self._kept[1]:
            return
        kept = self._added(tree, wanted)
        if kept is None:
            raise CouldNotRead("could not keep the snapshots")
        self._kept = kept

    def _ref_now(self) -> str:
        """The tree the review's ref names now; "" when there is no ref."""
        return self._run("rev-parse", "--verify", "--quiet", self.ref)[1].strip()

    def _added(self, tree: str, file_ids: FrozenSet[str]) -> Optional[Tuple[FrozenSet[str], str]]:
        """Point the review's ref at a tree of the blobs in <tree> (the ref's
        now, "" for none) and <file_ids>: those blobs and the new tree ("" when
        there are none, and no ref), or None when git fails. A snapshot
        already lost to git gc is left out: a tree may not name a missing blob."""
        held = set()
        if tree:
            code, out = self._run("ls-tree", tree)  # <mode> <type> <id>\t<name>, a line each
            if code != 0:
                return None
            held = {row.split()[2] for row in out.splitlines()}
        new = sorted(file_ids - held)
        code, out = self._run("cat-file", "--batch-check=%(objectname) %(objecttype)",
                              stdin="".join(f"{i}\n" for i in new))
        if code != 0:
            return None
        blobs = held | {row.split()[0] for row in out.splitlines() if row.endswith(" blob")}
        if blobs == held:
            return frozenset(file_ids | held), tree
        code, made = self._run("mktree", stdin="".join(f"100644 blob {b}\t{b}\n" for b in sorted(blobs)))
        # Only over the tree read above: another writer's tree is read and added to next time
        if code != 0 or self._run("update-ref", self.ref, made.strip(), tree)[0] != 0:
            return None
        return frozenset(file_ids | blobs), made.strip()

    def versions(self, files: Sequence[FileInView]) -> Dict[FileInView, Optional[str]]:
        # Where the branch left the base, once for every file that needs it
        left = None
        if any(f.side == "old" and not f.view for f in files):
            try:
                left = self._branch_left_base()
            except CouldNotRead:
                pass
        found: Dict[FileInView, Optional[str]] = {}
        for f in files:
            if f.side == "old" and not f.view and left is None:
                continue
            try:
                found[f] = self._in_view(f.file, f.side, f.view, left)
            except CouldNotRead:
                continue
        return found

    def hunks(self, from_id: str, to_id: str) -> Optional[List[Hunk]]:
        # An id may come from a viewer: anything but a blob id is no file, never an option to git
        if not (OBJECT_ID.fullmatch(from_id) and OBJECT_ID.fullmatch(to_id)):
            return None
        if (from_id, to_id) not in self._diffs:
            code, out = self._run("diff", "--no-color", "--no-ext-diff", "-U0", from_id, to_id)
            if code != 0:
                if self._run("cat-file", "-e", from_id)[0] != 0:
                    return None  # the snapshot is gone (git gc): nothing to diff from
                raise CouldNotRead("git diff failed")
            self._diffs[(from_id, to_id)] = tuple(
                Hunk(int(m[1]), 1 if m[2] is None else int(m[2]), int(m[3]), 1 if m[4] is None else int(m[4]))
                for m in HUNK.finditer(out))
        return list(self._diffs[(from_id, to_id)])

    def code_on_lines(self, file_id: str, start_line: int, end_line: int) -> Optional[str]:
        place = LinesOfFile(file_id, start_line, end_line)
        return self.code_on_lines_of([place])[place]

    def code_on_lines_of(self, places: Collection[LinesOfFile]) -> Dict[LinesOfFile, Optional[str]]:
        found: Dict[LinesOfFile, Optional[str]] = dict.fromkeys(places)
        in_file: Dict[str, List[LinesOfFile]] = {}
        for place in found:
            if OBJECT_ID.fullmatch(place.file_id):  # else an id a viewer sent that is no blob id
                in_file.setdefault(place.file_id, []).append(place)
        for file_id, text in self._texts(list(in_file)):
            lines = text.split("\n")
            if text.endswith("\n"):
                lines.pop()
            for place in in_file[file_id]:
                if place.end_line <= len(lines):
                    found[place] = "\n".join(lines[place.start_line - 1:place.end_line])
        return found

    def _texts(self, blobs: Sequence[str]) -> Iterator[Tuple[str, str]]:
        """Each of <blobs> that git has, with its text: one git process for all,
        one text in memory at a time."""
        if not blobs:
            return
        with tempfile.TemporaryFile() as asked:  # not a pipe: git answers before it has read them all
            asked.write("".join(f"{b}\n" for b in blobs).encode())
            asked.seek(0)
            with subprocess.Popen(["git", "-C", self.top, "cat-file", "--batch"], stdin=asked,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as git:
                assert git.stdout is not None
                for blob in blobs:
                    header = git.stdout.readline().split()  # <id> <type> <size>, or <id> missing
                    if len(header) != 3:
                        continue
                    content = git.stdout.read(int(header[2]))
                    git.stdout.readline()  # the newline after it
                    if header[1] == b"blob":
                        # Any encoding and any line ending, as _run reads git's output
                        yield blob, io.TextIOWrapper(io.BytesIO(content), errors="replace").read()

    def on_branch(self) -> bool:
        return self.checked_out_branch() == self.branch

    def checked_out_branch(self) -> Optional[str]:
        return repository.review_branch(self.cwd, self.base)

    def branch_name(self) -> Optional[str]:
        # A review of a commit (review_branch) has the commit's full id for its branch
        if not OBJECT_ID.fullmatch(self.branch):
            return self.branch
        name = repository.git(self.cwd, "symbolic-ref", "--quiet", "--short", "HEAD")
        if not name:
            return None
        # With another branch checked out, the file there is that branch's: the commit id matches no name
        on_base = OBJECT_ID.fullmatch(self.checked_out_branch() or "")
        return name if on_base else self.branch

    def head_commit(self) -> Optional[str]:
        # The branch's own commit, not HEAD's: the same while another branch is checked out. A review
        # of the base branch itself has a commit for its branch (review_branch)
        for name in (f"refs/heads/{self.branch}", self.branch):
            code, out = self._run("rev-parse", "--verify", "--quiet", f"{name}^{{commit}}")
            if code == 0 and out.strip():
                return out.strip()
        return None

    # ── The review's commits ─────────────────────────────────────────────────
    def commit_messages(self) -> List[str]:
        # The branch's commits, not HEAD's: the same while another branch is checked out
        code, out = self._run("log", "-z", "--reverse", "--format=%B", f"{self.base}..{self.branch}", "--")
        if code != 0:
            raise CouldNotRead("could not read the review's commits")
        return [m.strip() for m in out.split("\0") if m.strip()]

    # ── The review path ──────────────────────────────────────────────────────
    def review_path_text(self) -> Optional[str]:
        return self._top_file(REVIEW_PATH)

    def _top_file(self, name: str) -> Optional[str]:
        """The text of <name> at the top of the checked-out folder; None when there is none."""
        try:
            with open(os.path.join(self.top, name), encoding="utf-8", errors="replace") as f:
                return f.read()
        except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
            return None
        except OSError as e:
            raise CouldNotRead(f"could not read {name}: {e.strerror or e}")

    # ── The claims ───────────────────────────────────────────────────────────
    def claims_text(self) -> Optional[str]:
        return self._top_file(CLAIMS)

    def claims_tracked(self) -> bool:
        return self._run("ls-files", "--error-unmatch", "--", CLAIMS)[0] == 0

    def open_media(self, path: str) -> Optional[BinaryIO]:
        # O_NOFOLLOW: the file itself must be no link (its name could be a picture's, its target a key);
        # the folders on the way may be (/tmp is one on macOS). O_NONBLOCK: a named pipe doesn't hang.
        try:
            fd = os.open(os.path.join(self.top, path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except (OSError, ValueError):  # ValueError: a NUL in the path
            return None
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            return None
        return os.fdopen(fd, "rb")

    def changes_since(self, commit: str) -> Optional[ChangesSince]:
        # A file moved is changed under both names: a claim may name the old one
        if commit.startswith("-"):
            return None  # an option, not a commit
        code, out = self._run("rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}")
        if code != 0 or not out.strip():
            return None
        full = out.strip()
        diffed, files = self._run("diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", f"{full}..HEAD", "--")
        counted, commits = self._run("rev-list", "--count", f"{full}..HEAD", "--")
        if diffed != 0 or counted != 0:
            return None
        return ChangesSince(tuple(f for f in files.split("\0") if f), int(commits.strip()))

    def has_view(self, view: str) -> bool:
        try:
            repository.need_view(self.cwd, view)
        except NotFound:
            return False
        return True

    def changeset(self, view: str) -> Changeset:
        started = time.time_ns()
        c = repository.changeset(self.cwd, self.base, view)
        if not c.view:
            self._remember(c.diff, started)
        return replace(c, versions=self._stored_versions(blob_ids(c.diff), on_disk=c.view != "staged"))

    def _stored_versions(self, blobs: Dict[str, Tuple[Optional[str], Optional[str]]],
                  on_disk: bool) -> Dict[str, Versions]:
        """The versions the diff names (<blobs>), each one in git's object
        database, so a thread written on it can be read later. git diff names
        a file on disk (the new side, <on_disk>) by the blob it would be, but
        doesn't write it: it is written here. A version that can't be (the
        file changed since the diff, or git failed) is None."""
        named = {b for pair in blobs.values() for b in pair if b and b not in self._stored}
        if named:
            code, out = self._run("cat-file", "--batch-check=%(objectname) %(objecttype)",
                                  stdin="".join(f"{b}\n" for b in sorted(named)))
            if code == 0:
                self._stored |= {row.split()[0] for row in out.splitlines() if row.endswith(" blob")}
        unwritten = sorted(f for f, (_, new) in blobs.items() if on_disk and new and new not in self._stored)
        if unwritten:
            code, out = self._run("hash-object", "-w", "--stdin-paths", stdin="".join(f"{f}\n" for f in unwritten))
            # One file git can't write (removed since the diff, say) fails them all: then one by one
            written = out.split() if code == 0 else [self._run("hash-object", "-w", "--", f)[1].strip()
                                                       for f in unwritten]
            # The blob the file on disk is now: the diff's when it didn't change since
            self._stored |= {w for f, w in zip(unwritten, written) if w == blobs[f][1]}
        return {f: Versions(*(b if b in self._stored else None for b in pair)) for f, pair in blobs.items()}

    def diff_hashes(self) -> Dict[str, str]:
        return diff_hashes(self._all_changes_now())

    def _all_changes_now(self) -> str:
        """The diff of all changes: the one last read, in the same poll (ONE_POLL)
        and while the index and every file it names are as they were then; else
        a new one. A file it doesn't name may have changed since: the next poll
        reads it."""
        last = self._all_changes
        if last is None or self.clock() - last.at >= ONE_POLL or self._as_on_disk(last.diff) != last.on_disk:
            started = time.time_ns()
            diff = repository.changeset(self.cwd, self.base).diff
            self._remember(diff, started)
            return diff
        return last.diff

    def _remember(self, diff: str, started: int) -> None:
        """Keep <diff>, which git began to read at <started> (time.time_ns), for
        the rest of the poll. Not when the index or a file it names was written
        since: git may have read it before that, so the file on disk may not be
        the one in <diff>."""
        on_disk = self._as_on_disk(diff)
        written_since = any(st is not None and st[2] >= started for st in on_disk)
        self._all_changes = None if written_since else DiffRead(diff, self.clock(), on_disk)

    def _as_on_disk(self, diff: str) -> Tuple[Optional[tuple], ...]:
        """The index and each file <diff> names, as they are on disk now: what
        os.stat says of them (None for no file)."""
        def stat(path: str) -> Optional[tuple]:
            try:
                st = os.stat(path)
            except OSError:
                return None
            return st.st_ino, st.st_size, st.st_mtime_ns, st.st_mode
        files = [os.path.join(self.top, f) for f in paths(diff)]
        return tuple(stat(p) for p in ([self._index_file] if self._index_file else []) + files)
