"""Seam: one contract for every code reader behind the port for reading the
code (ForReadingTheCode, ADR 0003).

A code reader hands the core plain data about the review's code: snapshots,
the files now, the hunks between two of them, the code on some lines, the
checked-out branch, the changeset and its diff hashes, and the media files a
desk-check.md names. It decides nothing, but that the git adapter opens no
symlink and nothing but a regular file as media (its own tests below).
The git adapter (in a temporary repository) and the fake code reader (tests)
run the same suite, on the review of the branch "feature" against "main".
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.join(ROOT, "tests"))

from core_fakes import FakeClock, FakeCode  # noqa: E402
from difftate.adapters.outbound.git import GitCodeReader, ReviewPathFile, repository, diff_hashes as diff_hashes_of, forget_kept_snapshots  # noqa: E402
from difftate.core.changes.model import FileInView, Hunk, LinesOfFile  # noqa: E402
from difftate.core.review.model import CouldNotRead, NotFound  # noqa: E402

BASE = "def greet(name):\n    return 'hi ' + name\n"
LONG = "".join(f"line_{n} = {n}\n" for n in range(1, 21))
NEW = FileInView("long.py", "new")
# An id no code reader gave: a snapshot that is gone (git gc)
LOST = "0123456789abcdef0123456789abcdef01234567"
REVIEW = "feature-1a2b3c4d"  # the review's id
POLL = 2.0  # seconds between two polls of a viewer (lua/difftate/init.lua)


class CodeReaderContract:
    """What every code reader does. A subclass sets self.code in setUp, on a
    review where the branch changed app.py from BASE and added long.py (LONG),
    and gives the helpers below."""

    def write(self, file, text):
        raise NotImplementedError

    def remove(self, file):
        raise NotImplementedError

    def commit(self, message="a commit"):
        raise NotImplementedError

    def check_out_another_branch(self):
        """Check out "other", with the same files."""
        raise NotImplementedError

    def write_review_path(self, text):
        """Write review-path.md in the checked-out folder, as the coding agent does."""
        raise NotImplementedError

    def write_claims(self, text):
        """Write desk-check.md in the checked-out folder, as a verifier does."""
        raise NotImplementedError

    def write_media(self, name, data):
        """Write a picture <name> outside the repository, as a verifier does: the path desk-check.md names it by."""
        raise NotImplementedError

    def track_claims(self):
        """Add desk-check.md to git, by mistake."""
        raise NotImplementedError

    def collect_garbage(self):
        """What git gc --prune=now does: lose every file nothing keeps."""
        raise NotImplementedError

    def now(self, place=NEW):
        return self.code.versions([place])[place]

    # ── Snapshots ────────────────────────────────────────────────────────────
    def test_a_snapshot_keeps_the_file_and_the_code_on_its_lines(self):
        snapshot = self.code.snapshot("long.py", "new", "", 12, 13)

        self.assertEqual(snapshot.code, "line_12 = 12\nline_13 = 13")
        self.assertTrue(snapshot.id)
        self.assertTrue(snapshot.commit)

    def test_a_snapshot_on_the_old_side_is_the_file_where_the_branch_left_the_base(self):
        self.assertEqual(self.code.snapshot("app.py", "old", "", 2, 2).code, "    return 'hi ' + name")

    def test_a_snapshot_of_lines_or_a_file_that_isnt_there_has_no_code(self):
        past_the_end = self.code.snapshot("long.py", "new", "", 20, 21)
        self.assertTrue(past_the_end.id)
        self.assertIsNone(past_the_end.code)

        no_file = self.code.snapshot("gone.py", "new", "", 1, 1)
        self.assertIsNone(no_file.id)
        self.assertIsNone(no_file.code)

    # ── Keeping snapshots ────────────────────────────────────────────────────
    def test_a_kept_snapshot_outlasts_garbage_collection(self):
        snapshot = self.code.snapshot("long.py", "new", "", 12, 12).id
        self.code.keep([snapshot])
        self.write("long.py", "import os\n" + LONG)

        self.collect_garbage()

        self.assertEqual(self.code.hunks(snapshot, self.now()), [Hunk(0, 0, 1, 1)])

    def test_a_snapshot_kept_once_stays_kept_when_it_isnt_asked_for_again(self):
        before = self.code.snapshot("long.py", "new", "", 12, 12).id
        self.code.keep([before])
        self.write("long.py", "import os\n" + LONG)
        after = self.code.snapshot("long.py", "new", "", 13, 13).id
        self.code.keep([after])

        self.collect_garbage()

        self.assertEqual(self.code.hunks(before, after), [Hunk(0, 0, 1, 1)])

    def test_a_snapshot_never_kept_is_lost_to_garbage_collection(self):
        snapshot = self.code.snapshot("long.py", "new", "", 12, 12).id
        self.write("long.py", "import os\n" + LONG)

        self.collect_garbage()

        self.assertIsNone(self.code.hunks(snapshot, self.now()))

    # ── The files now ────────────────────────────────────────────────────────
    def test_a_file_that_didnt_change_is_its_snapshot(self):
        snapshot = self.code.snapshot("long.py", "new", "", 12, 12)

        self.assertEqual(self.now(), snapshot.id)

    def test_an_edited_file_is_another_one_and_a_removed_file_is_none(self):
        before = self.now()
        self.write("long.py", "import os\n" + LONG)
        edited = self.now()
        self.assertNotIn(edited, (None, before))

        self.remove("long.py")
        self.assertIsNone(self.now())

    def test_each_file_asked_for_is_given(self):
        old, new = FileInView("app.py", "old"), FileInView("app.py", "new")
        self.write("long.py", "import os\n" + LONG)

        now = self.code.versions([old, new, NEW])

        self.assertEqual(set(now), {old, new, NEW})
        self.assertEqual(now[old], self.code.snapshot("app.py", "old", "", 1, 1).id)
        self.assertNotEqual(now[old], now[new])

    # ── Hunks and the code on some lines ─────────────────────────────────────
    def test_hunks_are_the_diff_with_no_context_lines(self):
        snapshot = self.code.snapshot("long.py", "new", "", 12, 12).id
        self.write("long.py", "import os\nimport re\n" + LONG.replace("line_13 = 13", "line_13 = 'thirteen'"))

        self.assertEqual(self.code.hunks(snapshot, self.now()), [Hunk(0, 0, 1, 2), Hunk(13, 1, 15, 1)])

    def test_a_file_and_itself_have_no_hunks(self):
        self.assertEqual(self.code.hunks(self.now(), self.now()), [])

    def test_a_lost_snapshot_has_no_hunks(self):
        self.assertIsNone(self.code.hunks(LOST, self.now()))

    def test_the_code_on_some_lines_of_a_file(self):
        self.assertEqual(self.code.code_on_lines(self.now(), 2, 3), "line_2 = 2\nline_3 = 3")
        self.assertIsNone(self.code.code_on_lines(self.now(), 20, 21))

    def test_the_code_on_the_lines_of_many_files_at_once(self):
        long, app = self.now(), self.now(FileInView("app.py", "old"))
        first, second, past_the_end = LinesOfFile(long, 2, 3), LinesOfFile(long, 20, 20), LinesOfFile(long, 20, 21)
        other, lost, no_id = LinesOfFile(app, 1, 1), LinesOfFile(LOST, 1, 1), LinesOfFile("--help", 1, 1)

        self.assertEqual(self.code.code_on_lines_of([first, lost, second, other, no_id, past_the_end]), {
            first: "line_2 = 2\nline_3 = 3", second: "line_20 = 20", past_the_end: None,
            other: "def greet(name):", lost: None, no_id: None})
        self.assertEqual(self.code.code_on_lines_of([]), {})

    # ── The checked-out branch ───────────────────────────────────────────────
    def test_the_reviews_branch_is_checked_out_until_another_one_is(self):
        self.assertTrue(self.code.on_branch())
        self.assertEqual(self.code.checked_out_branch(), "feature")

        self.check_out_another_branch()

        self.assertFalse(self.code.on_branch())
        self.assertEqual(self.code.checked_out_branch(), "other")

    def test_the_reviews_branch_has_its_name_while_another_one_is_checked_out_too(self):
        self.assertEqual(self.code.branch_name(), "feature")

        self.check_out_another_branch()

        self.assertEqual(self.code.branch_name(), "feature")

    def test_the_head_commit_is_the_one_the_reviews_branch_is_at_and_a_commit_moves_it(self):
        first = self.code.head_commit()
        self.assertTrue(first)

        self.commit("a new commit")

        second = self.code.head_commit()
        self.assertTrue(second)
        self.assertNotEqual(second, first)

    def test_the_head_commit_is_the_reviews_branchs_while_another_branch_is_checked_out(self):
        head = self.code.head_commit()

        self.check_out_another_branch()

        self.assertEqual(self.code.head_commit(), head)

    # ── The changeset and its diff hashes ────────────────────────────────────
    def test_the_changeset_has_each_changed_file(self):
        changeset = self.code.changeset("")

        self.assertEqual((changeset.view, changeset.base), ("", "main"))
        self.assertTrue(changeset.commit)
        self.assertIn("long.py", changeset.diff)
        self.assertIn("app.py", changeset.diff)

    def test_each_version_the_changeset_shows_can_be_read_after_the_file_changes_again(self):
        self.write("app.py", BASE.replace("'hi ' + name", "'hey ' + name"))  # on disk, never read before
        versions = self.code.changeset("").versions
        self.write("app.py", BASE)

        self.assertEqual(set(versions), {"app.py", "long.py"})
        self.assertEqual(self.code.code_on_lines(versions["app.py"].new, 2, 2), "    return 'hey ' + name")
        self.assertEqual(self.code.code_on_lines(versions["app.py"].old, 2, 2), "    return 'hi ' + name")
        self.assertEqual(self.code.code_on_lines(versions["long.py"].new, 20, 20), "line_20 = 20")
        self.assertIsNone(versions["long.py"].old, "a new file has no old side")

    def test_a_view_is_all_changes_staged_unstaged_or_a_commit_here(self):
        self.assertEqual([v for v in ("", "staged", "unstaged", "HEAD", "no-such-commit", "--help")
                          if self.code.has_view(v)], ["", "staged", "unstaged", "HEAD"])

    def test_a_view_that_names_no_commit_is_not_found(self):
        with self.assertRaises(NotFound):
            self.code.changeset("no-such-commit")

    def test_each_changed_file_has_a_diff_hash_that_an_edit_changes_and_a_commit_doesnt(self):
        hashes = self.code.diff_hashes()
        self.assertEqual(set(hashes), {"app.py", "long.py"})

        self.commit()
        self.assertEqual(self.code.diff_hashes(), hashes)

        self.write("long.py", LONG.replace("line_3 = 3", "line_3 = 'three'"))
        after = self.code.diff_hashes()
        self.assertNotEqual(after["long.py"], hashes["long.py"])
        self.assertEqual(after["app.py"], hashes["app.py"])

    # ── The review's commit messages ─────────────────────────────────────────
    def test_a_branch_with_no_commits_yet_has_no_commit_messages(self):
        self.assertEqual(self.code.commit_messages(), [])

    def test_the_commit_messages_are_each_commit_from_the_base_to_the_branch_oldest_first(self):
        self.commit("Greet with an f-string\n\nChose an f-string over +: it reads better.")
        self.write("long.py", LONG.replace("line_3 = 3", "line_3 = 'three'"))
        self.commit("Spell out three")

        self.assertEqual(self.code.commit_messages(), [
            "Greet with an f-string\n\nChose an f-string over +: it reads better.",
            "Spell out three",
        ])

    # ── The review path ──────────────────────────────────────────────────────
    def test_with_no_review_path_md_there_is_no_review_path_text(self):
        self.assertIsNone(self.code.review_path_text())

    def test_the_review_path_text_is_the_file_as_it_is_each_time_it_is_asked(self):
        self.write_review_path("## 1 `app.py`\n")
        self.assertEqual(self.code.review_path_text(), "## 1 `app.py`\n")

        self.write_review_path("## 1 `long.py`\n")

        self.assertEqual(self.code.review_path_text(), "## 1 `long.py`\n")

    # ── The claims ───────────────────────────────────────────────────────────
    def test_with_no_claims_md_there_is_no_claims_text(self):
        self.assertIsNone(self.code.claims_text())

    def test_the_claims_text_is_the_file_as_it_is_each_time_it_is_asked(self):
        self.write_claims("Branch: feature\n")
        self.assertEqual(self.code.claims_text(), "Branch: feature\n")

        self.write_claims("Branch: other\n")

        self.assertEqual(self.code.claims_text(), "Branch: other\n")

    def test_claims_md_is_untracked_until_it_is_added_to_git(self):
        self.write_claims("Branch: feature\n")
        self.assertFalse(self.code.claims_tracked())

        self.track_claims()

        self.assertTrue(self.code.claims_tracked())

    def test_media_is_the_file_at_its_path_open_for_reading(self):
        path = self.write_media("login.png", b"\x89PNG picture")

        with self.code.open_media(path) as f:
            self.assertEqual(f.read(), b"\x89PNG picture")

    def test_media_that_is_not_there_is_none(self):
        path = self.write_media("login.png", b"\x89PNG picture")

        self.assertIsNone(self.code.open_media(path.replace("login.png", "other.png")))


class TheFakeCodeReader(CodeReaderContract, unittest.TestCase):
    def setUp(self):
        self.code = FakeCode({"app.py": BASE.replace("'hi ' + name", "f'hello {name}'"), "long.py": LONG},
                             base={"app.py": BASE}, branch="feature")

    def write(self, file, text):
        self.code.files[file] = text

    def remove(self, file):
        del self.code.files[file]

    def commit(self, message="a commit"):
        self.code.commit = self.code.commit + "+"
        self.code.messages.append(message)

    def check_out_another_branch(self):
        self.code.checked_out = False

    def write_review_path(self, text):
        self.code.review_path = text

    def write_claims(self, text):
        self.code.claims = text

    def track_claims(self):
        self.code.tracked = True

    def write_media(self, name, data):
        self.code.media["/runs/" + name] = data
        return "/runs/" + name

    def collect_garbage(self):
        self.code.collect_garbage()


class InAGitRepository:
    """The review in a temporary git repository, read by the git adapter."""

    def setUp(self):
        tmp = tempfile.mkdtemp(prefix="difftate-git-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        self.repo = os.path.join(tmp, "repo")
        os.makedirs(self.repo)
        with open(os.path.join(tmp, ".gitconfig"), "w") as f:
            f.write("[user]\n\tname = Test\n\temail = test@example.com\n")
        # Git reads its config from here only: no signing, no hooks
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(HOME=tmp, GIT_CONFIG_NOSYSTEM="1", XDG_CONFIG_HOME=os.path.join(tmp, "xdg"))
        self.git("init", "-q", "-b", "main")
        self.write("app.py", BASE)
        self.commit()
        self.git("checkout", "-q", "-b", "feature")
        self.write("app.py", BASE.replace("'hi ' + name", "f'hello {name}'"))
        self.write("long.py", LONG)
        # The adapter runs git as difftate does, with the process's environment
        patched = mock.patch.dict(os.environ, self.env, clear=True)
        patched.start()
        self.addCleanup(patched.stop)
        self.code = GitCodeReader(self.repo, "main", "feature", REVIEW)

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True, env=self.env)

    def output(self, *args):
        """git's output, stripped."""
        return subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True, text=True,
                              env=self.env).stdout.strip()

    def write(self, file, text):
        with open(os.path.join(self.repo, file), "w") as f:
            f.write(text)

    def remove(self, file):
        os.remove(os.path.join(self.repo, file))

    def commit(self, message="a commit"):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def check_out_another_branch(self):
        self.git("checkout", "-q", "-b", "other")

    def write_review_path(self, text):
        self.write("review-path.md", text)

    def write_claims(self, text):
        self.write("desk-check.md", text)

    def track_claims(self):
        self.git("add", "desk-check.md")

    def write_media(self, name, data):
        runs = os.path.join(os.path.dirname(self.repo), "runs")
        os.makedirs(runs, exist_ok=True)
        with open(os.path.join(runs, name), "wb") as f:
            f.write(data)
        return os.path.join(runs, name)

    def collect_garbage(self):
        self.git("gc", "-q", "--prune=now")

    def git_out(self, *args, cwd=None):
        return subprocess.run(["git", "-C", cwd or self.repo, *args], check=True, capture_output=True, text=True,
                              env=self.env).stdout.split()


class TheGitAdapter(InAGitRepository, CodeReaderContract, unittest.TestCase):
    def test_the_changes_since_a_commit_are_the_files_its_commits_to_head_changed_and_how_many(self):
        self.commit("on feature")
        verified = self.output("rev-parse", "HEAD")
        self.write("long.py", LONG + "more = 1\n")
        self.commit("one")
        self.write("new.py", "n = 1\n")
        self.commit("two")
        self.write("app.py", "uncommitted\n")

        since = self.code.changes_since(verified[:7])

        self.assertEqual((sorted(since.files), since.commits), (["long.py", "new.py"], 2))

    def test_a_file_moved_since_a_commit_is_changed_under_its_old_name_and_its_new_one(self):
        self.commit("on feature")
        verified = self.output("rev-parse", "HEAD")
        self.git("mv", "long.py", "moved.py")
        self.commit("move")

        self.assertEqual(sorted(self.code.changes_since(verified).files), ["long.py", "moved.py"])

    def test_the_changes_since_a_commit_git_does_not_know_are_none(self):
        self.commit("on feature")

        self.assertIsNone(self.code.changes_since("0123456"))
        self.assertIsNone(self.code.changes_since("--all"))

    def test_media_named_from_the_top_of_the_checked_out_folder_is_read_there(self):
        os.makedirs(os.path.join(self.repo, "shots"))
        with open(os.path.join(self.repo, "shots", "login.png"), "wb") as f:
            f.write(b"\x89PNG in the folder")

        with self.code.open_media("shots/login.png") as f:
            self.assertEqual(f.read(), b"\x89PNG in the folder")

    def test_media_at_a_path_no_file_can_have_is_none(self):
        self.assertIsNone(self.code.open_media("/runs/login\x00.png"))

    def test_media_that_is_a_symlink_is_none(self):
        # login.png -> the user's key: the link's name is a picture's, the file is not
        secret = self.write_media("secret.key", b"private")
        link = secret.replace("secret.key", "login.png")
        os.symlink(secret, link)

        self.assertIsNone(self.code.open_media(link))

    def test_media_in_a_symlinked_folder_is_read(self):
        # As /tmp is a link to /private/tmp on macOS: only the file itself must be no link
        path = self.write_media("login.png", b"\x89PNG picture")
        linked = os.path.join(os.path.dirname(self.repo), "linked-runs")
        os.symlink(os.path.dirname(path), linked)

        with self.code.open_media(os.path.join(linked, "login.png")) as f:
            self.assertEqual(f.read(), b"\x89PNG picture")

    def test_media_that_is_no_regular_file_is_none(self):
        # A folder or a named pipe with a picture's name; reading a pipe would hang the request
        folder = self.write_media("login.png", b"").replace("login.png", "folder.png")
        os.makedirs(folder)
        pipe = folder.replace("folder.png", "pipe.png")
        os.mkfifo(pipe)

        self.assertEqual((self.code.open_media(folder), self.code.open_media(pipe)), (None, None))

    def test_the_claims_are_read_at_the_top_of_the_checked_out_folder(self):
        os.makedirs(os.path.join(self.repo, "sub"))
        self.write("sub/desk-check.md", "Branch: sub\n")
        self.write_claims("Branch: top\n")

        code = GitCodeReader(os.path.join(self.repo, "sub"), "main", "feature", REVIEW)

        self.assertEqual(code.claims_text(), "Branch: top\n")

    def test_a_review_of_a_commit_has_the_name_of_the_branch_it_was_checked_out_on_and_none_detached(self):
        # On the base branch and on a detached HEAD the review is of the commit (review_branch)
        self.commit()
        self.git("checkout", "-q", "main")
        code = GitCodeReader(self.repo, "main", self.output("rev-parse", "HEAD"), REVIEW)

        self.assertEqual(code.branch_name(), "main")
        self.write("app.py", BASE + "\n# more\n")
        self.commit("main moved on")  # as after a run that committed: still the base branch's

        self.assertEqual(code.branch_name(), "main")

        self.git("checkout", "-q", "feature")  # another branch: no `branch:` line names a commit

        self.assertEqual(code.branch_name(), code.branch)

        self.git("checkout", "-q", "--detach")

        self.assertIsNone(code.branch_name())

    def test_a_folder_where_the_file_was_and_a_file_where_its_folder_was_mean_it_is_gone(self):
        os.makedirs(os.path.join(self.repo, "folder"))
        folder, inside_a_file = FileInView("folder", "new"), FileInView("long.py/old.py", "new")

        self.assertEqual(self.code.versions([folder, inside_a_file]), {folder: None, inside_a_file: None})

    def test_the_code_on_many_lines_is_read_with_one_git_process(self):
        places, popen, started = [LinesOfFile(self.now(), n, n) for n in range(1, 21)], subprocess.Popen, []

        def counting(*args, **kwargs):
            started.append(args)
            return popen(*args, **kwargs)
        with mock.patch("subprocess.Popen", counting):
            self.assertEqual(len(self.code.code_on_lines_of(places)), 20)

        self.assertEqual(len(started), 1)

    def test_the_code_on_lines_reads_a_commit_as_no_file_and_the_next_file_all_the_same(self):
        self.write("crlf.py", "a = 1\r\nb = 2\r\n")
        commit, crlf = LinesOfFile(self.output("rev-parse", "HEAD"), 1, 1), LinesOfFile(self.now(FileInView("crlf.py", "new")), 2, 2)

        self.assertEqual(self.code.code_on_lines_of([commit, crlf]), {commit: None, crlf: "b = 2"})

    def test_the_review_path_is_read_at_the_top_of_the_checked_out_folder(self):
        os.makedirs(os.path.join(self.repo, "sub"))
        self.write("sub/review-path.md", "## 1 `long.py`\n")
        self.write_review_path("## 1 `app.py`\n")

        code = GitCodeReader(os.path.join(self.repo, "sub"), "main", "feature", REVIEW)

        self.assertEqual(code.review_path_text(), "## 1 `app.py`\n")

    def test_the_head_commit_is_the_branchs_commit_even_when_another_branch_has_moved_on(self):
        self.commit("on feature")
        feature = self.output("rev-parse", "feature")
        self.check_out_another_branch()
        self.write("other.py", "x = 1\n")
        self.commit("on other")

        self.assertEqual(self.code.head_commit(), feature)
        self.assertNotEqual(self.code.head_commit(), self.output("rev-parse", "HEAD"))

    def test_a_branch_the_repository_does_not_have_has_no_head_commit(self):
        gone = GitCodeReader(self.repo, "main", "merged-and-deleted", REVIEW)

        self.assertIsNone(gone.head_commit())

    def test_a_review_of_a_commit_on_the_base_branch_is_at_that_commit(self):
        self.commit()
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "feature")
        head = self.output("rev-parse", "HEAD")

        self.assertEqual(GitCodeReader(self.repo, "main", head, REVIEW).head_commit(), head)

    def test_a_review_on_the_base_branch_itself_has_no_commit_messages(self):
        self.commit()
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "feature")
        code = GitCodeReader(self.repo, "main", self.output("rev-parse", "HEAD"), REVIEW)

        self.assertEqual(code.commit_messages(), [])

    def test_an_id_a_viewer_sent_that_is_no_blob_id_is_no_file_and_never_an_option_to_git(self):
        out = os.path.join(self.repo, "written")
        for sent in (f"--output={out}", "HEAD", "-p"):
            with self.subTest(sent=sent):
                self.assertIsNone(self.code.code_on_lines(sent, 1, 1))
                self.assertIsNone(self.code.hunks(sent, self.now()))
                self.assertIsNone(self.code.hunks(self.now(), sent))
        self.assertFalse(os.path.exists(out))

    def test_a_submodule_in_the_changeset_has_no_version_and_leaves_the_others_theirs(self):
        # A submodule's side is a commit, not a file: git can't write it from the folder on disk
        os.makedirs(os.path.join(self.repo, "sub"))
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.output('rev-parse', 'HEAD')},sub")

        versions = self.code.changeset("").versions

        self.assertNotIn("sub", versions)
        self.assertEqual(self.code.code_on_lines(versions["long.py"].new, 20, 20), "line_20 = 20")


class PlacingTheReviewPath(InAGitRepository, unittest.TestCase):
    """The review path a run wrote, put at the top of the folder (ReviewPathFile)."""

    def exclude_list(self):
        return os.path.join(self.repo, ".git", "info", "exclude")

    def test_it_is_read_back_is_not_in_the_changeset_and_is_excluded_once_after_what_was_listed(self):
        os.makedirs(os.path.dirname(self.exclude_list()), exist_ok=True)
        with open(self.exclude_list(), "w") as f:
            f.write("*.log")  # no newline at its end

        for text in ("## 1 `app.py`\n", "## 1 `long.py`\n"):
            ReviewPathFile(self.repo).place(text)
            self.assertEqual(self.code.review_path_text(), text)

        self.assertEqual(sorted(self.code.diff_hashes()), ["app.py", "long.py"])
        with open(self.exclude_list()) as f:
            self.assertEqual(f.read(), "*.log\nreview-path.md\n")

    def test_it_replaces_a_link_and_never_writes_through_it(self):
        os.symlink("app.py", os.path.join(self.repo, "review-path.md"))

        ReviewPathFile(self.repo).place("the path\n")

        self.assertEqual(self.code.review_path_text(), "the path\n")
        with open(os.path.join(self.repo, "app.py")) as f:
            self.assertIn("def greet", f.read())

    def test_one_that_cannot_be_written_says_so_and_leaves_nothing_behind(self):
        os.makedirs(os.path.join(self.repo, "review-path.md"))
        before = sorted(os.listdir(self.repo))

        with self.assertRaisesRegex(CouldNotRead, "could not write review-path.md"):
            ReviewPathFile(self.repo).place("the path\n")

        self.assertEqual(sorted(os.listdir(self.repo)), before)


class TheGitAdapterPolled(InAGitRepository, unittest.TestCase):
    """A viewer polls the changeset, then the viewed files (their diff hashes):
    the git adapter reads the changeset with one git diff for both."""

    def diffs_run(self, *reads):
        """How many times git diff compared the files with a commit or the index
        while <reads> ran (the blob-to-blob diffs of hunks aren't counted)."""
        run, runs = subprocess.run, []

        def counting(args, *a, **k):
            if "diff" in args and "-U0" not in args:
                runs.append(args)
            return run(args, *a, **k)
        with mock.patch("subprocess.run", counting):
            for read in reads:
                read()
        return len(runs)

    def setUp(self):
        super().setUp()
        self.clock = FakeClock()
        self.code = GitCodeReader(self.repo, "main", "feature", REVIEW, clock=self.clock)

    def test_one_poll_reads_the_changeset_with_one_git_diff(self):
        self.assertEqual(self.diffs_run(lambda: self.code.changeset(""), self.code.diff_hashes), 1)

    def test_an_edit_to_a_file_of_the_changeset_right_after_the_poll_changes_its_hash(self):
        hashes = diff_hashes_of(self.code.changeset("").diff)

        self.write("long.py", LONG.replace("line_3 = 3", "line_3 = 'three'"))

        self.assertNotEqual(self.code.diff_hashes()["long.py"], hashes["long.py"])

    def test_a_file_saved_while_git_diff_reads_it_is_read_again_for_its_hash(self):
        read = repository.changeset

        def saved_meanwhile(*args, **kwargs):
            changeset = read(*args, **kwargs)
            self.write("long.py", LONG.replace("line_3 = 3", "line_3 = 'three'"))  # after git read it
            return changeset
        with mock.patch.object(repository, "changeset", saved_meanwhile):
            hashes = diff_hashes_of(self.code.changeset("").diff)

        self.assertNotEqual(self.code.diff_hashes()["long.py"], hashes["long.py"])

    def test_a_file_changed_after_the_poll_is_in_the_hashes_by_the_next_one(self):
        self.code.changeset("")
        self.write("new.py", "x = 1\n")

        self.clock.wait(POLL)

        self.assertIn("new.py", self.code.diff_hashes())

    def test_a_changeset_in_another_view_is_not_the_one_the_hashes_are_of(self):
        self.assertEqual(self.diffs_run(lambda: self.code.changeset("HEAD"), self.code.diff_hashes), 2)


class TheGitAdapterInEachView(InAGitRepository, unittest.TestCase):
    """Only git has views: the fake shows all changes in every view. Each view
    compares two versions of a file: a commit, HEAD and the index (staged),
    the index and the files on disk (unstaged)."""

    def test_the_old_side_of_a_commit_view_is_that_commit_and_the_new_side_is_on_disk(self):
        self.commit()
        self.write("long.py", LONG.replace("line_3 = 3", "line_3 = 'three'"))

        self.assertEqual(self.code.snapshot("long.py", "old", "HEAD", 3, 3).code, "line_3 = 3")
        self.assertEqual(self.code.snapshot("long.py", "new", "HEAD", 3, 3).code, "line_3 = 'three'")
        self.assertIsNone(self.code.snapshot("long.py", "old", "HEAD~1", 3, 3).id, "not in the base")

    def test_staged_is_head_against_the_index_and_unstaged_the_index_against_the_files_on_disk(self):
        self.commit()
        self.write("long.py", LONG.replace("line_3 = 3", "line_3 = 'three'"))
        self.git("add", "long.py")
        self.write("long.py", LONG.replace("line_3 = 3", "line_3 = 'THREE!'"))

        def code(side, view):
            return self.code.snapshot("long.py", side, view, 3, 3).code
        self.assertEqual((code("old", "staged"), code("new", "staged")), ("line_3 = 3", "line_3 = 'three'"))
        self.assertEqual((code("old", "unstaged"), code("new", "unstaged")), ("line_3 = 'three'", "line_3 = 'THREE!'"))
        self.assertIn("+line_3 = 'three'", self.code.changeset("staged").diff)
        self.assertNotIn("THREE", self.code.changeset("staged").diff)
        self.assertIn("+line_3 = 'THREE!'", self.code.changeset("unstaged").diff)

    def test_a_same_size_edit_in_the_second_the_index_was_written_is_in_the_changeset(self):
        # Git trusts an index entry whose file times and size match, unless the
        # entry is as new as the index file itself (racily clean). A copy of the
        # index must keep its times, or git trusts the stale entry.
        self.git("config", "core.trustctime", "false")  # ctime can't be set; mtime stands for both
        self.commit()
        path = os.path.join(self.repo, "long.py")
        index_written_at = 1_700_000_000

        def write_in_that_second(text):
            self.write("long.py", text)
            os.utime(path, (index_written_at, index_written_at))
        write_in_that_second(LONG.replace("line_3 = 3", "line_3 = 'a'"))
        self.git("add", "long.py")
        os.utime(os.path.join(self.repo, self.output("rev-parse", "--git-path", "index")), (index_written_at, index_written_at))
        write_in_that_second(LONG.replace("line_3 = 3", "line_3 = 'b'"))  # the same size

        # A stale entry names the old blob in all changes, and hides the edit from unstaged
        self.assertIn(".." + self.output("hash-object", "long.py")[:7], self.code.changeset("").diff)
        self.assertIn("+line_3 = 'b'", self.code.changeset("unstaged").diff)

    def test_a_thread_on_the_old_side_of_a_commit_view_has_its_file_in_that_view(self):
        self.commit()
        snapshot = self.code.snapshot("long.py", "old", "HEAD", 12, 12)
        self.write("long.py", "import os\n" + LONG)

        old_side = FileInView("long.py", "old", "HEAD")
        self.assertEqual(self.code.versions([old_side])[old_side], snapshot.id, "an edit on disk isn't in HEAD")

    def test_where_the_branch_left_the_base_unknown_leaves_out_the_old_side_of_all_changes(self):
        code = GitCodeReader(self.repo, "no-such-base", "feature", REVIEW)
        old, new, in_head = FileInView("app.py", "old"), FileInView("app.py", "new"), FileInView("app.py", "old", "HEAD")

        self.assertEqual(set(code.versions([old, new, in_head])), {new, in_head})


class TheGitAdapterKeepingSnapshots(InAGitRepository, unittest.TestCase):
    """git keeps the snapshots reachable from a ref of difftate's own,
    refs/difftate/<review id>, so git gc can't prune them. The ref names a
    tree, not a commit: nothing to sign, and git log --all doesn't show it."""
    REF = f"refs/difftate/{REVIEW}"

    def kept(self):
        """{each object in the review's ref: its type}."""
        rows = self.git_out("ls-tree", self.REF)  # <mode> <type> <id>\t<name>, one after the other
        return {rows[i + 2]: rows[i + 1] for i in range(0, len(rows), 4)}

    def test_the_reviews_ref_holds_only_snapshot_blobs_and_never_lets_one_go(self):
        self.code.keep([])
        self.assertEqual(self.git_out("for-each-ref", "refs/difftate/"), [], "nothing to keep: no ref")
        app = self.code.snapshot("app.py", "new", "", 2, 2).id
        long = self.code.snapshot("long.py", "new", "", 12, 12).id

        self.code.keep([app])
        self.code.keep([long])
        self.assertEqual(self.kept(), {app: "blob", long: "blob"})

        self.code.keep([])
        self.assertEqual(self.kept(), {app: "blob", long: "blob"})

    def test_another_reader_of_the_same_review_adds_to_its_ref(self):
        app = self.code.snapshot("app.py", "new", "", 2, 2).id
        self.code.keep([app])
        again = GitCodeReader(self.repo, "main", "feature", REVIEW)  # the watcher started again, say
        long = again.snapshot("long.py", "new", "", 12, 12).id

        again.keep([long])

        self.assertEqual(self.kept(), {app: "blob", long: "blob"})

    def test_a_snapshot_already_lost_is_left_out(self):
        long = self.code.snapshot("long.py", "new", "", 12, 12).id

        self.code.keep([LOST, long])

        self.assertEqual(self.kept(), {long: "blob"})
        self.git("fsck", "--strict")

    def test_a_plain_git_push_doesnt_send_the_ref(self):
        remote = os.path.join(os.path.dirname(self.repo), "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", remote], check=True, capture_output=True, env=self.env)
        self.git("remote", "add", "origin", remote)
        self.commit()
        self.code.keep([self.code.snapshot("long.py", "new", "", 12, 12).id])

        self.git("push", "-q", "-u", "origin", "feature")
        self.git("push", "-q")
        self.git("push", "-q", "--all")
        self.git("push", "-q", "--tags")

        self.assertEqual([r for r in self.git_out("ls-remote", remote) if "difftate" in r], [])

    def test_a_ref_removed_by_someone_else_is_written_again(self):
        long = self.code.snapshot("long.py", "new", "", 12, 12).id
        self.code.keep([long])
        self.git("update-ref", "-d", self.REF)

        self.code.keep([long])

        self.assertEqual(self.kept(), {long: "blob"})

    def test_the_refs_of_reviews_that_are_gone_are_dropped(self):
        other = GitCodeReader(self.repo, "main", "other-branch", "other-5e6f7a8b")
        self.code.keep([self.code.snapshot("long.py", "new", "", 12, 12).id])
        other.keep([other.snapshot("app.py", "new", "", 2, 2).id])

        forget_kept_snapshots(self.repo, reviews=[REVIEW])

        self.assertEqual(self.git_out("for-each-ref", "--format=%(refname)", "refs/difftate/"), [self.REF])


if __name__ == "__main__":
    unittest.main()
