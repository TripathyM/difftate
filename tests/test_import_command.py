"""Seam: `difftate import <file>`, the command that adds another reviewer's
shared file to this folder's review (GLOSSARY.md, Import; ADR 0013).

Each test runs the real commands beside the real watcher. Ann reviews her own
clone of the repository, on the same branch "feature", and `difftate share`
writes the file; the repository of the harness imports it. HOME and
DIFFTATE_HOME point into the temporary folder.
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_watcher import Harness, git, wait_for  # noqa: E402

OLD, CODE = "    return 'hi ' + name", "    return f'hello {name}'"
HELD = "All are held: read them before you submit. None goes to the coding agent until then.\n"


class TheImportCommand(Harness, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.file = os.path.join(self.tmp, "ann.json")
        git(self.repo, self.env, "commit", "-aqm", "Greet with an f-string")
        self.ann = os.path.join(self.tmp, "ann")
        git(self.tmp, self.env, "clone", "-q", "-b", "feature", self.repo, self.ann)
        git(self.ann, self.env, "remote", "set-head", "origin", "main")  # the base, as on a Git host

    # ── Helpers ──────────────────────────────────────────────────────────────
    def batched(self):
        self.start_watcher()
        for folder in (self.repo, self.ann):
            self.api("PUT", "/api/mode", {"mode": "batched"}, folder=folder)

    def ann_writes(self, text, path="app.py"):
        with open(os.path.join(self.ann, path), "w") as f:
            f.write(text)

    def ann_says(self, body, line=2, code=CODE, side="new", file="app.py", **payload):
        """Ann opens a thread in her clone: its id."""
        anchor = {"file": file, "side": side, "startLine": line, "endLine": line, "code": code}
        return self.api("POST", "/api/threads", dict({"anchor": anchor, "body": body, "reviewer": "Ann"}, **payload),
                        folder=self.ann)["id"]

    def ann_shares(self):
        if os.path.exists(self.file):
            os.remove(self.file)
        run = self.difftate("share", self.file, folder=self.ann)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def do_import(self, *args, **kwargs):
        """The command's result: (exit code, what it printed)."""
        run = self.difftate("import", *(args or (self.file,)), **kwargs)
        self.assertEqual(run.stderr, "")
        return run.returncode, run.stdout

    def shared(self):
        with open(self.file, encoding="utf-8") as f:
            return json.load(f)

    def a_file(self, shared):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(shared if isinstance(shared, str) else json.dumps(shared))

    def assert_refused(self, says, *args, **kwargs):
        code, out = self.do_import(*args, **kwargs)
        self.assertEqual(code, 1, out)
        self.assertIn(says, out)
        self.assertEqual(self.api("GET", "/api/threads"), [])
        return out

    # ── What it adds ─────────────────────────────────────────────────────────
    def test_it_adds_the_shared_threads_held_with_their_ids_and_starts_no_run(self):
        self.batched()
        on_line, general = self.ann_says("Why an f-string?"), self.api(
            "POST", "/api/threads", {"body": "Split this up?", "reviewer": "Bob"}, folder=self.ann)["id"]
        self.api("POST", f"/api/threads/{on_line}/comments", {"body": "And None?", "reviewer": "Ann"}, folder=self.ann)
        self.ann_shares()

        code, out = self.do_import()

        self.assertEqual((code, out), (0, f"Imported 3 comments from Ann (imported), Bob (imported): 2 new threads\n{HELD}"))
        self.assertEqual([(t["id"], t["state"], t["outdated"], [(c["body"], c["by"]) for c in t["comments"]])
                          for t in self.api("GET", "/api/threads")],
                         [(on_line, "held", False, [("Why an f-string?", "Ann (imported)"),
                                                    ("And None?", "Ann (imported)")]),
                          (general, "held", False, [("Split this up?", "Bob (imported)")])])
        self.assertEqual([c["id"] for c in self.thread(on_line)["comments"]],
                         [c["id"] for c in self.shared()["threads"][0]["comments"]])
        self.assertEqual(self.dispatches(), 0)

        self.release_agent()
        self.api("POST", "/api/submit", {"thread": on_line})
        wait_for("the reply", lambda: self.state(on_line) == "replied")
        self.assertIn("reviewer Ann (imported) (new): Why an f-string?", self.prompts()[0])
        self.assertNotIn("Split this up?", self.prompts()[0])

    def test_importing_again_adds_nothing_and_a_newer_file_only_what_is_new(self):
        self.batched()
        tid = self.ann_says("Why an f-string?")
        self.ann_shares()
        self.do_import()
        before = self.api("GET", "/api/threads")

        code, out = self.do_import()

        self.assertEqual((code, out), (0, f"Nothing to import: the review has every comment in {self.file} already\n"))
        self.assertEqual(self.api("GET", "/api/threads"), before)

        self.api("PATCH", f"/api/threads/{tid}/status", {"status": "resolved"})
        self.api("POST", f"/api/threads/{tid}/comments", {"body": "Still there", "reviewer": "Ann"}, folder=self.ann)
        self.ann_shares()
        code, out = self.do_import()

        self.assertEqual((code, out), (0, "Imported 1 comment from Ann (imported): no new thread\n"
                                          f"{HELD}1 comment is on a resolved or dismissed thread, which stays so. "
                                          "To send it, open that thread, then submit it.\n"))
        thread = self.thread(tid)
        self.assertEqual((thread["status"], [c["body"] for c in thread["comments"]]),
                         ("resolved", ["Why an f-string?", "Still there"]))

    def test_an_answer_to_my_own_shared_comment_comes_back_on_my_thread(self):
        self.batched()
        mine = self.open_thread("Why an f-string?")["id"]
        self.assertEqual(self.difftate("share", self.file).returncode, 0)
        self.assertEqual(self.do_import(folder=self.ann)[0], 0)
        self.api("POST", f"/api/threads/{mine}/comments", {"body": "It is faster", "reviewer": "Ann"}, folder=self.ann)
        self.ann_shares()

        self.assertEqual(self.do_import()[0], 0)

        self.assertEqual([(c["body"], c["by"]) for c in self.thread(mine)["comments"]],
                         [("Why an f-string?", "Test"), ("It is faster", "Ann (imported)")])

    def test_what_was_imported_is_there_after_the_watcher_restarts(self):
        self.batched()
        self.ann_writes(f"def greet(name):\n{CODE}  # \u2028\n")
        self.ann_says("Odd\u2028text", code=f"{CODE}  # \u2028")
        self.ann_shares()
        self.do_import()
        before = self.api("GET", "/api/threads")

        self.assertEqual(self.difftate("restart").returncode, 0)
        self.read_running_files()

        self.assertEqual(self.api("GET", "/api/threads"), before)
        self.assertEqual(len(before), 1)

    def test_odd_text_the_sharers_difftate_took_reaches_the_coding_agent_too(self):
        """A NUL can be in a comment and in code, not in a command's argument, which the prompt is."""
        self.batched()
        self.ann_writes(f"def greet(name):\n{CODE}  # \0\n")
        tid = self.ann_says("Odd\0text", code=f"{CODE}  # \0", reviewer="Ann\tLee")
        self.ann_shares()
        self.assertEqual(self.do_import()[0], 0)
        [comment] = self.thread(tid)["comments"]
        self.assertEqual((comment["body"], comment["by"]), ("Odd\0text", "Ann Lee (imported)"))

        self.release_agent()
        self.api("POST", "/api/submit", {})

        wait_for("the reply", lambda: self.state(tid) == "replied")
        self.assertIn("reviewer Ann Lee (imported) (new): Odd\ufffdtext", self.prompts()[0])

    # ── Where a thread goes ──────────────────────────────────────────────────
    def test_it_moves_to_its_codes_lines_where_this_checkout_has_the_reviewed_version(self):
        self.batched()
        tid = self.ann_says("Why an f-string?")
        self.ann_shares()
        self.write("app.py", f"import os\n\n\ndef greet(name):\n{CODE}\n")

        self.assertEqual(self.do_import()[0], 0)

        thread = self.thread(tid)
        self.assertEqual((thread["outdated"], thread["anchor"]["startLine"]), (False, 5))

    def test_without_the_reviewed_version_it_is_on_its_lines_when_they_have_the_shared_code_else_outdated(self):
        self.batched()
        self.ann_writes(f"def greet(name):\n{CODE}\n\n# Ann's own, never committed\n")
        same = self.ann_says("Why an f-string?")
        differs = self.ann_says("Drop this", line=4, code="# Ann's own, never committed")
        self.ann_shares()

        code, out = self.do_import()

        self.assertEqual(code, 0)
        self.assertIn("1 new thread is outdated: its code isn't in this checkout.\n", out)
        self.assertFalse(self.thread(same)["outdated"])
        self.assertEqual((self.thread(differs)["outdated"], self.thread(differs)["anchor"]["code"]),
                         (True, "# Ann's own, never committed"))

    def test_a_thread_on_a_file_that_is_gone_is_outdated_with_the_shared_code(self):
        self.batched()
        tid = self.ann_says("Why an f-string?")
        self.ann_shares()
        os.remove(os.path.join(self.repo, "app.py"))

        self.assertEqual(self.do_import()[0], 0)

        self.assertEqual((self.thread(tid)["outdated"], self.thread(tid)["anchor"]["code"]), (True, CODE))

    def test_the_old_side_of_a_view_this_checkout_does_not_have_is_looked_for_in_all_changes(self):
        self.ann_writes("# demo\n", "README.md")
        git(self.ann, self.env, "add", ".")
        git(self.ann, self.env, "commit", "-qm", "Ann's own")
        self.batched()
        tid = self.ann_says("This was better", code=OLD, side="old", view="HEAD~2")
        self.ann_shares()  # HEAD~2 is Ann's first commit; this branch has two, so there is none here

        self.assertEqual(self.do_import()[0], 0)

        thread = self.thread(tid)
        self.assertEqual((thread["outdated"], thread["anchor"]["view"], thread["anchor"]["code"]), (False, "", OLD))

    # ── When it can't ────────────────────────────────────────────────────────
    def test_a_live_review_and_a_file_for_another_branch_are_refused_with_the_reason(self):
        self.batched()
        self.ann_says("Why an f-string?")
        self.ann_shares()
        self.api("PUT", "/api/mode", {"mode": "live"})
        self.assert_refused("Nothing was imported: the review is live")
        self.assertEqual(self.dispatches(), 0)

        self.api("PUT", "/api/mode", {"mode": "batched"})
        other = self.add_worktree("other")
        self.api("PUT", "/api/mode", {"mode": "batched"}, folder=other)
        self.assert_refused("Nothing was imported: the file is for the branch 'feature', and this review is of 'other'",
                            folder=other)

    def test_a_newer_format_and_a_file_with_one_bad_comment_import_nothing(self):
        self.batched()
        self.ann_says("Why an f-string?")
        self.ann_says("And this?")
        self.ann_shares()
        shared = self.shared()

        self.a_file(dict(shared, version=2))
        self.assert_refused("Nothing was imported: the file is from a newer difftate")

        shared["threads"][1]["comments"][0]["body"] = None
        self.a_file(shared)
        self.assert_refused("Nothing was imported: not a shared file difftate can read: thread 2, comment 1: body")

    def test_a_file_that_is_no_json_or_cannot_be_read_is_refused(self):
        self.batched()
        for text in ("", "{cut sho", "[" * 200_000):
            self.a_file(text)
            self.assert_refused(f"Nothing was imported: {self.file} is not a shared file: it is no JSON")
        with open(self.file, "wb") as f:
            f.write(b'{"version": 1, "branch": "\xff"}')
        self.assert_refused("it is no JSON")

        self.assert_refused("could not read", os.path.join(self.tmp, "nope.json"))
        self.assert_refused("could not read", self.repo)

    def test_a_large_file_is_imported_and_one_that_is_too_large_is_refused_saying_so(self):
        self.batched()
        self.ann_says("Why an f-string?")
        self.ann_shares()
        shared = self.shared()

        shared["threads"][0]["comments"][0]["body"] = "x" * (5 << 20)
        self.a_file(shared)
        self.assert_refused("Nothing was imported: request too large: at most 4 MiB")

        shared["threads"][0]["comments"][0]["body"] = "x" * (2 << 20)
        self.a_file(shared)
        self.assertEqual(self.do_import()[0], 0)

    def test_with_no_running_watcher_or_inside_a_run_it_says_so(self):
        self.a_file({"version": 1, "branch": "feature", "threads": []})
        self.assertEqual(self.do_import(), (1, "No difftate is running: run `difftate` in a terminal\n"))
        self.assertIn("is not a checked-out folder of a git repository", self.do_import(folder=self.tmp)[1])

        self.batched()
        self.env["DT_RUN_DIR"] = self.tmp
        self.addCleanup(self.env.pop, "DT_RUN_DIR")
        self.assert_refused("a run can't import")

    def test_it_needs_one_file_and_help_says_what_it_does(self):
        for args in ((), ("one", "two"), ("--nope",), ("",)):
            run = self.difftate("import", *args)
            self.assertEqual(run.returncode, 1, args)
            self.assertIn("difftate import <file>", run.stdout)
        code, out = self.do_import("--help")
        self.assertEqual(code, 0)
        self.assertIn("Read the imported comments before you submit", out)
        self.assertIn("difftate import <file>", self.difftate("--help").stdout)


if __name__ == "__main__":
    unittest.main()
