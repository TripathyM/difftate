"""Seam: what a run of the coding agent may not touch in the difftate folder
of the machine (main.run_off_limits): it may read the marked pictures, and
nothing else there.

The difftate folder is temporary: never the user's ~/.difftate.
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))

from difftate.main import run_off_limits  # noqa: E402


def covered(path, paths):
    """Whether <path> is one of <paths> or inside one."""
    return any(path == p or path.startswith(p.rstrip("/") + "/") for p in paths)


class TheRunsOffLimits(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="difftate-home-test-")
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.folder = os.path.join(self.home, "repo", ".git", "difftate")
        for name in ("token", "log", "folders.json"):
            with open(os.path.join(self.home, name), "w") as f:
                f.write("x")
        os.makedirs(os.path.join(self.home, "history"))
        with open(os.path.join(self.home, "history", "2026-12.jsonl"), "w") as f:
            f.write("{}\n")
        self.pictures = os.path.join(self.home, "pictures")

    def test_a_run_may_read_the_pictures_and_not_the_token_the_history_or_any_other_entry(self):
        limits = run_off_limits(self.folder, self.home)

        for secret in ("token", "log", "folders.json", "history", os.path.join("history", "2026-12.jsonl")):
            self.assertTrue(covered(os.path.join(self.home, secret), limits.secrets), secret)
        self.assertFalse(covered(os.path.join(self.pictures, "ab" * 32 + ".png"), limits.secrets))
        self.assertTrue(covered(self.pictures, limits.keep_out), "a run never writes a picture")
        self.assertTrue(covered(self.folder, limits.keep_out))

    def test_the_pictures_folder_is_made_first_so_the_list_is_never_empty_or_the_whole_folder_by_chance(self):
        limits = run_off_limits(self.folder, self.home)

        self.assertTrue(os.path.isdir(self.pictures))
        self.assertNotIn(self.home, limits.secrets)

    def test_a_difftate_folder_that_cant_be_listed_is_off_limits_whole(self):
        with mock.patch("os.listdir", side_effect=PermissionError("no")):
            limits = run_off_limits(self.folder, self.home)

        self.assertIn(self.home, limits.secrets)
        self.assertTrue(covered(os.path.join(self.home, "token"), limits.secrets))


if __name__ == "__main__":
    unittest.main()
