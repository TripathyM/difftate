"""Seam 1, the running watcher: `difftate --review-path` starts a run that writes
the review path when the branch has none (GLOSSARY.md, Review path run).

The fake agent writes the text a test gives it (tests/fake_agent.py) to the file
the prompt names; difftate checks it and puts it at the top of the folder.
"""
import json
import os
import subprocess
import sys
import time
import unittest
import urllib.error
from types import SimpleNamespace

from test_watcher import ROOT, Harness, alive, git, wait_for

sys.path.insert(0, os.path.join(ROOT, "lib"))
from difftate.adapters.inbound.cli.watcher import FolderEntry  # noqa: E402
from difftate.core.review.model import Conflict  # noqa: E402

PATH = "---\nbranch: feature\ncreatedAt: 2026-12-28T10:00:00Z\n---\n\nWritten without a ticket: from the code only.\n\n" \
       "## 1 `app.py` ★\nDepth: read, 5 min\n\n### What is new?\nAn f-string.\n"


class WritingTheReviewPath(Harness, unittest.TestCase):
    def agent_writes(self, text):
        os.makedirs(self.agent_dir, exist_ok=True)
        with open(os.path.join(self.agent_dir, "review_path"), "w") as f:
            f.write(text)

    def ask_for_it(self, *args):
        """`difftate --review-path`: what it printed."""
        run = self.difftate(*self.agent_args_for_difftate(), "--review-path", *args)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr + self.terminal())
        self.read_running_files()
        return run.stdout

    def path(self):
        return self.api("GET", "/api/review-path")

    def on_disk(self):
        try:
            return self.read("review-path.md")
        except FileNotFoundError:
            return None

    def run_state(self):
        return (self.path()["run"] or {}).get("state")

    def failed(self):
        """Why the run failed, once it has."""
        wait_for("the run to fail", lambda: self.run_state() == "failed")
        return self.path()["run"]["why"]

    def test_the_review_opens_at_once_and_a_run_writes_the_path_which_the_viewers_then_get(self):
        self.agent_writes(PATH)

        said = self.ask_for_it()

        self.assertIn("the review of feature against main", said)
        self.assertIn("Review path: fake is writing it", said)
        wait_for("a step", lambda: (self.path()["run"] or {}).get("step"))
        self.assertEqual(self.path(), {"path": None, "run": {"state": "writing", "agent": "fake",
                                                             "step": "Read app.py", "why": ""}})
        self.release_agent()
        wait_for("the path", lambda: self.path()["path"])
        self.assertIsNone(self.path()["run"])
        self.assertEqual(self.on_disk(), PATH)
        self.assertEqual([s["file"] for s in self.path()["path"]["stops"]], ["app.py"])

    def test_the_prompt_holds_the_bundled_skill_and_says_which_branch_base_and_file(self):
        self.ask_for_it("--base", "main")
        prompt = wait_for("the prompt", self.prompts)[0]

        self.assertIn("**Account for every changed file.**", prompt)
        self.assertNotIn("name: write-review-path", prompt)
        self.assertIn("branch: feature\n", prompt)
        self.assertIn("The base is `main`", prompt)
        self.assertRegex(prompt, r"(?m)^Write the review path to this file: /.+/review-path\.md$")

    def test_the_file_is_excluded_from_git_so_it_is_not_in_its_own_review(self):
        self.agent_writes(PATH)
        self.release_agent()
        self.ask_for_it()
        wait_for("the path", lambda: self.path()["path"])

        self.assertEqual(self.path()["path"]["not_on_the_path"], [])
        self.assertNotIn("review-path.md", self.api("GET", "/api/changeset")["diff"])
        with open(os.path.join(self.repo, ".git", "info", "exclude")) as f:
            self.assertEqual(f.read().splitlines().count("review-path.md"), 1)

    def test_a_path_that_is_there_starts_no_run(self):
        self.write("review-path.md", PATH)

        self.assertIn("Review path: it is there", self.ask_for_it())
        self.assertEqual((self.path()["run"], self.prompts()), (None, []))

    def test_a_path_that_is_out_of_date_broken_or_another_branchs_is_written_again(self):
        for old in (PATH.replace("app.py", "gone.py"), "## Oops\n", PATH.replace("feature", "other")):
            with self.subTest(old=old):
                self.write("review-path.md", old)
                self.agent_writes(PATH)
                self.release_agent()
                self.ask_for_it()
                wait_for("the new path", lambda: self.on_disk() == PATH)
                wait_for("the run to end", lambda: self.path()["run"] is None)

    def test_a_second_ask_during_the_run_starts_no_second_one(self):
        self.ask_for_it()

        self.assertIn("Review path: fake is writing it already", self.ask_for_it())
        time.sleep(0.5)
        self.assertEqual(len(self.prompts()), 1)

    def test_difftate_stop_stops_the_run(self):
        self.ask_for_it()
        pid = wait_for("the agent", self.agent_pid)
        with open(os.path.join(self.agent_dir, "run_dir")) as f:
            run_dir = f.read()
        self.assertTrue(os.path.isdir(run_dir))

        self.assertEqual(self.difftate("stop").returncode, 0)

        wait_for("the agent to end", lambda: not alive(pid))
        self.assertFalse(os.path.exists(run_dir), "what it wrote is dropped")
        self.assertIsNone(self.on_disk())

    def agent_pid(self):
        try:
            with open(os.path.join(self.agent_dir, "pid")) as f:
                return int(f.read() or 0)
        except FileNotFoundError:
            return 0

    def test_a_path_for_another_branch_or_broken_or_none_is_a_failed_run_that_leaves_the_review_usable(self):
        self.release_agent()
        for text, why in ((PATH.replace("feature", "other"), "it is for branch `other`, not `feature`"),
                          (PATH.replace("branch: feature\n", ""), "it names no branch"),
                          (PATH + "\n## Oops\n", "is not a stop"),
                          ("---\nbranch: feature\n---\nHello\n", "it names no file"),
                          (None, "wrote no review path")):
            with self.subTest(why=why):
                if text is None:
                    os.remove(os.path.join(self.agent_dir, "review_path"))
                else:
                    self.agent_writes(text)
                self.ask_for_it()
                self.assertIn(why, self.failed())
                self.assertIsNone(self.on_disk())
        tid = self.open_thread("Why an f-string?")["id"]
        wait_for("a reply", lambda: self.state(tid) == "replied")

    def test_what_the_agent_says_went_wrong_is_why_it_failed(self):
        self.agent_writes(PATH)
        self.release_agent()
        with open(os.path.join(self.agent_dir, "error"), "w") as f:
            f.write("You are out of credits")
        self.ask_for_it()

        self.assertEqual(self.failed(), "You are out of credits")
        self.assertIsNone(self.on_disk())

    def test_with_no_agent_that_can_reply_the_review_opens_and_it_says_why(self):
        self.agent_cmd = "/no/such/agent"

        said = self.ask_for_it()

        self.assertIn("Review path: not written: command '/no/such/agent' not found", said)
        self.assertIn("command '/no/such/agent' not found", self.failed())

    def test_a_failure_is_forgotten_once_a_path_is_there(self):
        self.release_agent()
        self.ask_for_it()
        self.failed()

        self.write("review-path.md", PATH)

        self.assertIsNone(self.path()["run"])

    def test_in_a_batched_review_held_comments_stay_held_and_no_thread_gets_a_note_or_a_reply(self):
        self.start_watcher()
        self.api("PUT", "/api/mode", {"mode": "batched"})
        tid = self.open_thread("Held")["id"]
        self.agent_writes(PATH)
        self.release_agent()

        self.ask_for_it()
        wait_for("the path", lambda: self.path()["path"])

        self.assertEqual((self.state(tid), self.bodies(tid)), ("held", ["Held"]))
        self.assertNotIn("Held", self.prompts()[0])

    def test_a_comment_is_answered_while_the_path_is_written(self):
        self.ask_for_it()
        wait_for("the path run", self.prompts)

        tid = self.open_thread("Why an f-string?")["id"]
        wait_for("the thread's run", lambda: len(self.prompts()) == 2)

        self.assertEqual((self.state(tid), self.run_state()), ("working", "writing"))
        self.release_agent()
        wait_for("a reply", lambda: self.state(tid) == "replied")

    def test_the_run_may_write_nothing_in_the_checkout_and_its_sandbox_is_on(self):
        self.ask_for_it()
        wait_for("the agent", self.prompts)
        filesystem, denied = self.run_settings()
        args = self.agent_args()
        sandbox = json.loads(args[args.index("--settings") + 1])["sandbox"]

        repo = os.path.realpath(self.repo)
        self.assertEqual((sandbox["enabled"], sandbox["allowUnsandboxedCommands"]), (True, False))
        self.assertIn(repo, filesystem["denyWrite"])
        self.assertIn(f"Edit(/{repo}/**)", denied)
        self.assertEqual(len(filesystem["allowWrite"]), 1)
        self.assertEqual(args[args.index("--add-dir") + 1], filesystem["allowWrite"][0])

    def test_in_a_worktree_it_may_not_write_the_repositorys_git_folder(self):
        folder = self.add_worktree("wt")
        self.write_agent_list()
        self.assertEqual(self.difftate("--review-path", folder=folder).returncode, 0)
        wait_for("the agent", self.prompts)

        self.assertIn(os.path.realpath(os.path.join(self.repo, ".git")), self.run_settings()[0]["denyWrite"])

    def test_another_branch_checked_out_stops_the_run_and_its_review_says_nothing_of_it(self):
        self.agent_writes(PATH)
        self.ask_for_it()
        pid = wait_for("the agent", self.agent_pid)

        git(self.repo, self.env, "checkout", "-q", "-b", "other")

        wait_for("the agent to end", lambda: not alive(pid))
        wait_for("the other review", lambda: self.api("GET", "/api/review")["branch"] == "other")
        self.assertEqual(self.path(), {"path": None, "run": None})
        git(self.repo, self.env, "checkout", "-q", "feature")
        wait_for("the review again", lambda: self.api("GET", "/api/review")["branch"] == "feature")
        self.assertIn("another branch or base", self.failed())
        self.assertIsNone(self.on_disk())

    def test_another_branch_checked_out_stops_it_while_a_run_on_threads_keeps_the_review_shown(self):
        self.start_watcher()
        tid = self.open_thread("Why?")["id"]
        wait_for("the thread's run", lambda: self.state(tid) == "working" and len(self.prompts()) == 1)
        self.api("POST", "/api/review-path")
        wait_for("the path run", lambda: len(self.prompts()) == 2)

        git(self.repo, self.env, "checkout", "-q", "-b", "other")

        self.assertIn("another branch or base", self.failed())
        self.assertEqual(self.api("GET", "/api/review")["branch"], "feature")
        with self.assertRaises(urllib.error.HTTPError) as refused:
            self.api("POST", "/api/review-path")
        with refused.exception as e:
            self.assertEqual(e.code, 409)

    def test_a_path_written_by_hand_is_excluded_from_git_when_asked_for(self):
        self.write("review-path.md", PATH)

        self.assertIn("it is there", self.ask_for_it())

        self.assertNotIn("review-path.md", subprocess.run(["git", "-C", self.repo, "status", "--short"], env=self.env,
                                                          capture_output=True, text=True).stdout)

    def test_a_review_with_no_changes_starts_no_run(self):
        git(self.repo, self.env, "checkout", "-q", "app.py")

        self.assertIn("Review path: no changes", self.ask_for_it())
        self.assertEqual(self.prompts(), [])

    def test_without_the_flag_no_run_starts(self):
        self.start_watcher()
        time.sleep(0.6)

        self.assertEqual((self.prompts(), self.path()), ([], {"path": None, "run": None}))

    def test_it_works_with_every_open_value(self):
        for where in ("nvim", "both", "none"):
            with self.subTest(where=where):
                self.assertIn("Review path: fake is writing it", self.ask_for_it("--open", where))


class AFolderNoLongerServed(unittest.TestCase):
    def test_a_request_that_waited_while_its_runs_were_stopped_starts_no_new_one(self):
        started = []
        entry = FolderEntry(None, SimpleNamespace(root="/repo", reviews="/repo/.git/difftate"), "main", None, None)
        entry.loop = SimpleNamespace(stop=lambda say: None, busy=lambda: True,
                                     write_review_path=lambda: started.append(1))
        entry.stop()

        with self.assertRaises(Conflict):
            entry.write_review_path()
        self.assertEqual(started, [])


if __name__ == "__main__":
    unittest.main()
