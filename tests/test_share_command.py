"""Seam: `difftate share <file>`, the command that writes a review's open
threads to a file for another reviewer (GLOSSARY.md, Share; ADR 0013).

Each test runs the real command in a temporary git repository on the branch
"feature", beside the real watcher when the test starts one. Most reviews here
are batched, so their threads are held and no run starts. HOME and
DIFFTATE_HOME point into the temporary folder.
"""
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_watcher import Harness, git, wait_for  # noqa: E402

CODE = "    return f'hello {name}'"


class TheShareCommand(Harness, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.file = os.path.join(self.tmp, "review.json")

    def a_batched_review(self):
        self.start_watcher()
        self.api("PUT", "/api/mode", {"mode": "batched"})

    def shared(self):
        with open(self.file, encoding="utf-8") as f:
            return json.load(f)

    def share(self, *args, **kwargs):
        """The command's result: (exit code, what it printed)."""
        run = self.difftate("share", *(args or (self.file,)), **kwargs)
        self.assertEqual(run.stderr, "")
        return run.returncode, run.stdout

    # ── What it writes ───────────────────────────────────────────────────────
    def test_it_writes_each_open_thread_with_its_anchor_and_its_reviewers_comments(self):
        self.a_batched_review()
        thread = self.open_thread("Why an f-string? See /work/notes.")
        second = self.api("POST", f"/api/threads/{thread['id']}/comments",
                          {"body": "Naïve about None ✗", "reviewer": "security-bot"})
        general = self.api("POST", "/api/threads", {"body": "Split this up?"})

        code, out = self.share()

        self.assertEqual(code, 0, out)
        blob = subprocess.run(["git", "hash-object", "app.py"], cwd=self.repo, env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()
        first = thread["comments"][0]
        self.assertEqual(self.shared(), {"version": 1, "branch": "feature", "threads": [
            {"id": thread["id"],
             "anchor": {"file": "app.py", "side": "new", "startLine": 2, "endLine": 2, "code": CODE,
                        "snapshot": blob, "view": ""},
             "comments": [{"id": first["id"], "body": "Why an f-string? See /work/notes.", "time": first["time"],
                           "reviewer": "Test"},
                          {"id": second["id"], "body": "Naïve about None ✗", "time": second["time"],
                           "reviewer": "security-bot"}]},
            {"id": general["id"], "anchor": None,
             "comments": [{"id": general["comments"][0]["id"], "body": "Split this up?",
                           "time": general["comments"][0]["time"], "reviewer": "Test"}]}]})
        self.assertIn(f"Wrote 2 open threads (3 comments) of the review of feature to {self.file}\n", out)

    def test_an_outdated_thread_goes_with_the_code_and_snapshot_it_was_written_on(self):
        self.a_batched_review()
        thread = self.open_thread("Why an f-string?")
        self.write("app.py", "def greet(name):\n    return name\n")
        wait_for("the thread to be outdated", lambda: self.thread(thread["id"])["outdated"])

        self.assertEqual(self.share()[0], 0)

        anchor = self.shared()["threads"][0]["anchor"]
        self.assertEqual((anchor["code"], anchor["snapshot"]), (CODE, thread["anchor"]["snapshot"]))

    def test_an_anchor_on_the_old_side_says_in_which_view(self):
        git(self.repo, self.env, "commit", "-aqm", "Use an f-string")
        self.write("app.py", "def greet(name):\n    return name\n")
        self.a_batched_review()
        self.api("POST", "/api/threads", {
            "anchor": {"file": "app.py", "side": "old", "startLine": 2, "endLine": 2, "code": CODE},
            "body": "This was better", "view": "HEAD"})

        self.assertEqual(self.share()[0], 0)

        anchor = self.shared()["threads"][0]["anchor"]
        self.assertEqual((anchor["side"], anchor["view"], anchor["code"]), ("old", "HEAD", CODE))

    def test_it_leaves_out_resolved_and_dismissed_threads_replies_and_notes_and_says_how_many(self):
        self.release_agent()
        self.start_watcher()  # live: the fake agent replies, so there is a note too
        answered = self.open_thread("Why an f-string?")["id"]
        wait_for("the replied state", lambda: self.state(answered) == "replied")
        self.api("PUT", "/api/mode", {"mode": "batched"})
        for status in ("resolved", "resolved", "dismissed"):
            tid = self.open_thread(f"To be {status}")["id"]
            self.api("PATCH", f"/api/threads/{tid}/status", {"status": status})

        code, out = self.share()

        self.assertEqual(code, 0, out)
        [thread] = self.shared()["threads"]
        self.assertEqual((thread["id"], [c["body"] for c in thread["comments"]]), (answered, ["Why an f-string?"]))
        self.assertIn("Wrote 1 open thread (1 comment) of", out)
        self.assertIn("Left out: 2 resolved threads, 1 dismissed thread, 0 desk check threads; in the open threads, "
                      "1 reply and 1 note\n", out)

    def test_it_shares_a_live_review_and_a_relative_path_is_in_the_folder_it_runs_in(self):
        self.start_watcher()
        os.makedirs(os.path.join(self.repo, "sub"))
        self.open_thread("Why an f-string?")

        code, out = self.share("mine.json", folder=os.path.join(self.repo, "sub"))

        self.assertEqual(code, 0, out)
        self.file = os.path.join(self.repo, "sub", "mine.json")
        self.assertEqual(len(self.shared()["threads"]), 1)

    def test_in_a_worktree_it_shares_that_worktrees_review(self):
        self.a_batched_review()
        self.open_thread("Why an f-string?")

        code, out = self.share(folder=self.add_worktree("other"))

        self.assertEqual(code, 0, out)
        self.assertEqual(self.shared(), {"version": 1, "branch": "other", "threads": []})
        self.assertIn("Wrote 0 open threads (0 comments) of the review of other", out)

    def test_the_file_has_no_commit_message_and_no_folder_path_of_difftates(self):
        git(self.repo, self.env, "commit", "-aqm", "Greet with an f-string")
        self.a_batched_review()
        self.open_thread("Why an f-string?")

        self.assertEqual(self.share()[0], 0)

        with open(self.file, encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("Greet with", text)
        self.assertNotIn(os.path.basename(self.tmp), text)

    def test_it_changes_no_thread_and_writes_no_event(self):
        self.a_batched_review()
        tid = self.open_thread("Why an f-string?")["id"]
        reviews = os.path.join(self.repo, ".git", "difftate", "reviews")
        [review] = os.listdir(reviews)
        events = os.path.join(".git", "difftate", "reviews", review, "events.jsonl")
        thread, before = self.thread(tid), self.read(events)

        self.assertEqual(self.share()[0], 0)

        self.assertEqual((self.thread(tid), self.read(events)), (thread, before))

    # ── When it can't ────────────────────────────────────────────────────────
    def test_with_no_running_watcher_it_says_so_and_writes_no_file(self):
        code, out = self.share()

        self.assertEqual((code, out), (1, "No difftate is running: run `difftate` in a terminal\n"))
        self.assertFalse(os.path.exists(self.file))

    def test_it_never_writes_over_a_file(self):
        self.a_batched_review()
        before = self.read("app.py")

        code, out = self.share("app.py")

        self.assertEqual(code, 1)
        self.assertIn("app.py is already there", out)
        self.assertEqual(self.read("app.py"), before)

    def test_a_file_it_cannot_write_and_a_folder_with_no_review_are_errors(self):
        self.a_batched_review()

        code, out = self.share(os.path.join(self.tmp, "nope", "review.json"))
        self.assertEqual(code, 1)
        self.assertIn("could not write", out)

        code, out = self.share(folder=self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("is not a checked-out folder of a git repository", out)
        self.assertFalse(os.path.exists(self.file))

    def test_inside_a_run_it_is_refused_as_the_file_would_show_held_threads(self):
        self.a_batched_review()
        self.open_thread("Why an f-string?")
        self.env["DT_RUN_DIR"] = self.tmp
        self.addCleanup(self.env.pop, "DT_RUN_DIR")

        code, out = self.share()

        self.assertEqual(code, 1)
        self.assertIn("a run can't share the review", out)
        self.assertFalse(os.path.exists(self.file))

    def test_it_needs_one_file_and_help_says_what_it_does(self):
        for args in ((), ("one", "two"), ("--nope",), ("",)):
            run = self.difftate("share", *args)
            self.assertEqual(run.returncode, 1, args)
            self.assertIn("difftate share <file>", run.stdout)
        code, out = self.share("--help")
        self.assertEqual(code, 0)
        self.assertIn("Comments go in as written", out)


if __name__ == "__main__":
    unittest.main()
