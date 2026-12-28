"""Fakes at the core's driven ports, for the use-case tests.

The memory store (an adapter) keeps the review. These stand in for git, the
review history, the coding agent, the reporter and the clock.
"""
import difflib
import io
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))

from difftate.core.changes.model import Changeset, Hunk, Snapshot, Versions  # noqa: E402
from difftate.core.dispatch.model import CouldNotStart, Exited  # noqa: E402
from difftate.core.review.model import CouldNotRead, NotFound  # noqa: E402


class FakeCode:
    """The code reader, over files in memory, on the review of "feature"
    against "main". <files> are the files on disk ({file: text}): the new side
    of every view. <base> are the files where the branch left the base: the
    old side (default: <files> themselves, the same on every side). <views>
    give the new side of a view where it isn't the files on disk ({view: {file:
    text}}, as the staged view is the index); every other view shows all
    changes. A file's id is made from its name and text, so a file that is its
    snapshot has the snapshot's id.

    <commit> is the commit the review's branch is at (None: the repository has
    no such branch, as after a merge and a delete).

    <diff_hashes> are each file's diff hash in the changeset (default: made
    from each file that differs from the base). <on_branch> is whether the
    review's branch is checked out ("other" is, when it isn't). <messages>
    are the review's commit messages, oldest first. <review_path> is the text
    of review-path.md in the checked-out folder (None: there is none); a test
    sets it again to rewrite the file. <claims> is the text of desk-check.md the
    same way, <claims_tracked> whether git tracks it, and <since> what changed
    since a commit ({commit: ChangesSince}; a commit not in it is unknown).
    <media> are the files outside the repository a desk-check.md may name
    ({path: bytes}).
    <checked_out_as> is the name of the branch checked out while the review's
    branch is. <branch> is the name of the review's branch (None: the review
    has no branch name, as on a detached HEAD).
    """

    def __init__(self, files, commit="commit-1", diff_hashes=None, on_branch=True, base=None, views=None,
                 messages=None, review_path=None, claims=None, claims_tracked=False, since=None, media=None, branch=None):
        self.branch = branch
        self.files = files
        self.media = dict(media or {})
        self.review_path = review_path
        self.claims = claims
        self.tracked = claims_tracked
        self.since = dict(since or {})
        self.checked_out_as = "feature"
        self.messages = list(messages or [])
        self.base = files if base is None else base
        self.views = views or {}
        self.commit = commit
        self.hashes = None if diff_hashes is None else dict(diff_hashes)
        self.checked_out = on_branch
        self.reads = 0  # how many times the code was read
        self._kept = {}  # id: text, for every id given out
        self.asked_to_keep = None  # the ids it was last asked to keep
        self._kept_for_good = set()  # every id it was ever asked to keep

    def _id(self, file, text):
        if text is None:
            return None
        file_id = f"{file}@{hashlib.sha1(text.encode()).hexdigest()[:8]}"
        self._kept[file_id] = text
        return file_id

    def _text(self, file, side, view=""):
        if side == "old":
            return self.base.get(file)
        return self.views.get(view, self.files).get(file)

    def snapshot(self, file, side, view, start_line, end_line):
        self.reads += 1
        file_id = self._id(file, self._text(file, side, view))
        if file_id is None:
            return Snapshot(None, self.commit, None)
        return Snapshot(file_id, self.commit, self.code_on_lines(file_id, start_line, end_line))

    def keep(self, file_ids):
        self.asked_to_keep = set(file_ids)
        self._kept_for_good |= self.asked_to_keep

    def collect_garbage(self):
        """What git gc --prune=now does: lose every file it was never asked to keep."""
        self._kept = {i: text for i, text in self._kept.items() if i in self._kept_for_good}

    def versions(self, files):
        self.reads += 1
        return {f: self._id(f.file, self._text(f.file, f.side, f.view)) for f in files}

    def hunks(self, from_id, to_id):
        if from_id not in self._kept:
            return None
        old, new = self._kept[from_id].splitlines(), self._kept[to_id].splitlines()
        found = []
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
            if op != "equal":  # as git numbers them: a count of 0 starts at the line before
                found.append(Hunk(i1 + (i2 > i1), i2 - i1, j1 + (j2 > j1), j2 - j1))
        return found

    def code_on_lines(self, file_id, start_line, end_line):
        lines = self._kept.get(file_id, "").splitlines()
        return "\n".join(lines[start_line - 1:end_line]) if end_line <= len(lines) else None

    def code_on_lines_of(self, places):
        return {place: self.code_on_lines(*place) for place in places}

    def on_branch(self):
        return self.checked_out

    def checked_out_branch(self):
        return self.checked_out_as if self.checked_out else "other"

    def head_commit(self):
        return self.commit

    def branch_name(self):
        return self.branch

    def commit_messages(self):
        return list(self.messages)

    def review_path_text(self):
        return self.review_path

    def claims_text(self):
        return self.claims

    def claims_tracked(self):
        return self.tracked

    def open_media(self, path):
        return io.BytesIO(self.media[path]) if path in self.media else None

    def changes_since(self, commit):
        return self.since.get(commit)

    def has_view(self, view):
        return view in ("", "staged", "unstaged", "HEAD", self.commit)

    def changeset(self, view):
        if not self.has_view(view):
            raise NotFound(f"no view '{view}'")
        diff = "".join(f"diff --git a/{f} b/{f}\n" + "".join(difflib.unified_diff(
            (self.base.get(f) or "").splitlines(True), (self._text(f, "new", view) or "").splitlines(True),
            f"a/{f}", f"b/{f}")) for f in self._changed(view))
        versions = {f: Versions(self._id(f, self.base.get(f)), self._id(f, self._text(f, "new", view)))
                    for f in self._changed(view)}
        return Changeset(view, "main", "base-commit", diff, versions)

    def _changed(self, view=""):
        new = self.views.get(view, self.files)
        return sorted(f for f in set(self.base) | set(new) if self.base.get(f) != new.get(f))

    def diff_hashes(self):
        self.reads += 1
        if self.hashes is not None:
            return dict(self.hashes)
        return {f: hashlib.sha1(f"{self.base.get(f)}\0{self.files.get(f)}".encode()).hexdigest()
                for f in self._changed()}


class CodeThatCantKeep(FakeCode):
    """A code reader that reads the code but can't keep a snapshot (git can't
    write the ref, say). Given <code>, it reads its files and the snapshots it
    gave out."""

    def __init__(self, files, code=None):
        super().__init__(files)
        if code is not None:
            self._kept = code._kept

    def keep(self, file_ids):
        raise CouldNotRead("could not keep the snapshots")


class UnreadableCode:
    """A code reader that can't read the code (git failed, say)."""

    def snapshot(self, file, side, view, start_line, end_line):
        raise CouldNotRead(f"could not read {file}")

    def keep(self, file_ids):
        pass

    def versions(self, files):
        return {}  # none can be read now

    def hunks(self, from_id, to_id):
        raise CouldNotRead("could not read the diff")

    def code_on_lines(self, file_id, start_line, end_line):
        return None

    def code_on_lines_of(self, places):
        return dict.fromkeys(places)

    def on_branch(self):
        return True

    def checked_out_branch(self):
        return None

    def branch_name(self):
        return None

    def head_commit(self):
        return None

    def commit_messages(self):
        raise CouldNotRead("could not read the commits")

    def has_view(self, view):
        return view == ""

    def changeset(self, view):
        raise CouldNotRead("could not read the changeset")

    def diff_hashes(self):
        raise CouldNotRead("could not read the changeset")


class FakeHistory:
    """The review history: keeps every event it is asked to record."""

    def __init__(self):
        self.recorded = []

    def record(self, events):
        self.recorded.extend(events)


class FakeClock:
    """The time, moved on by hand."""

    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now

    def wait(self, secs):
        self.now += secs


class FakeRun:
    """One run of the fake coding agent: each news() gives the next batch of
    its script. Once the script is used up, news() gives nothing until
    stop(); then it gives the replies left for after the stop, and Exited."""

    def __init__(self, script, left_on_stop=()):
        self.script = list(script)
        self.left_on_stop = list(left_on_stop)
        self.pid = 4242
        self.stopped = False
        self.over = False

    def news(self):
        if self.over:
            return []
        if self.stopped:
            self.over = True
            return self.left_on_stop + [Exited(-15)]
        batch = list(self.script.pop(0)) if self.script else []
        self.over = any(isinstance(n, Exited) for n in batch)
        return batch

    def stop(self):
        self.stopped = True


class FakeCodingAgent:
    """A coding agent whose runs give scripted news. <runs> holds one FakeRun
    per run, in order; the prompt and threads of each start are kept.
    <cant_start> is the error message of a start that fails, if any."""

    name = "fake"
    reply_command = "dt-reply"

    def __init__(self, *runs):
        self.runs = list(runs)
        self.started = []  # (prompt, thread ids)
        self.cant_start = None

    def start(self, prompt, threads):
        if self.cant_start:
            raise CouldNotStart(self.cant_start)
        self.started.append((prompt, list(threads)))
        return self.runs.pop(0) if self.runs else FakeRun([])


class FakeReporter:
    """Keeps what Dispatch reports: (what, *details)."""

    def __init__(self):
        self.reported = []

    def __getattr__(self, what):
        if what.startswith("_"):
            raise AttributeError(what)
        return lambda *details: self.reported.append((what, *details))

    def of(self, what):
        return [r[1:] for r in self.reported if r[0] == what]


class FakePictures:
    """The pictures, in memory ({name: bytes}): a marked picture is kept by
    the sha256 of its bytes, and an agent opens it at where(name)."""

    def __init__(self):
        self.kept = {}

    def keep(self, name, png):
        self.kept[name] = png

    def open(self, name):
        return io.BytesIO(self.kept[name]) if name in self.kept else None

    def where(self, name):
        return f"/pictures/{name}.png"


def png(width, height, rest=b"marked"):
    """The first bytes of a PNG <width> × <height>: its signature and its IHDR chunk, then <rest>."""
    import struct
    import zlib
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr
            + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr)) + rest)
