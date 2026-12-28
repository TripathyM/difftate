"""Seam: the picture files, the adapter that keeps the marked pictures
(GLOSSARY.md) in the difftate folder of the machine, by their sha256.

Every folder is temporary: never the user's ~/.difftate.
"""
import os
import shutil
import stat
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))

from difftate.adapters.outbound.picture_files import PictureFiles  # noqa: E402

NAME = "ab" * 32
PNG = b"\x89PNG\r\n\x1a\nmarked"


class ThePictureFiles(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="difftate-pictures-test-")
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.folder = os.path.join(self.home, "pictures")
        self.pictures = PictureFiles(self.folder)

    def test_a_kept_picture_opens_again_at_where_it_is_named_by_its_hash(self):
        self.pictures.keep(NAME, PNG)

        with self.pictures.open(NAME) as f:
            self.assertEqual(f.read(), PNG)
        self.assertEqual(self.pictures.where(NAME), os.path.join(self.folder, NAME + ".png"))
        self.assertEqual(os.listdir(self.folder), [NAME + ".png"])

    def test_only_the_user_reads_them(self):
        self.pictures.keep(NAME, PNG)

        self.assertEqual(stat.S_IMODE(os.stat(self.folder).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(self.pictures.where(NAME)).st_mode), 0o600)

    def test_a_name_that_is_no_sha256_is_never_a_path(self):
        for name in ("../token", "AB" * 32, "ab" * 31, "/etc/passwd", ""):
            with self.assertRaises(ValueError):
                self.pictures.keep(name, PNG)
            self.assertIsNone(self.pictures.open(name))
        self.assertFalse(os.path.exists(self.folder))

    def test_a_picture_that_isnt_kept_opens_as_none(self):
        self.assertIsNone(self.pictures.open(NAME))


if __name__ == "__main__":
    unittest.main()
