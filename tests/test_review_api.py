"""Seam: the review API, difftate's published language, over HTTP.

A scripted review goes through every route: the review, the view, the
changeset in each view, threads (opened, listed by status and in each view,
moved with their code and outdated), comments, replies and notes, thread
status, viewed files, the reviewer's focus and the feedback, the thread states a run gives, the review while another
branch is checked out, the review mode and submit, the review path, the claims, Done, the
coding agent that replies, launch and stop, and the errors the routes answer.
Each answer (status and JSON) is compared with
tests/fixtures/review_api_script.json, the current transcript (first recorded
from the review API before it ran on the new core, #66). Ids, times and hashes
are named by where they first appear, so the same review gives the same
transcript.

DT_RECORD=1 writes the current transcript again instead of comparing: only
when the published language changes on purpose. It never writes the released
one, tests/fixtures/review_api_released.json: the review API only grows (ADR
0010), so every route, status, field and value kind there, and each value of a
field with a closed set (CLOSED_SETS), must still be in the current transcript. To release an addition, copy the current transcript over
the released one in the same pull request (tests/fixtures/README.md).

The repository, the review's folder and HOME are temporary; git reads no
config but the test's own.

What a script on git can't show runs on fakes (TheReviewApiOnFakes): a code
reader or a store that fails, a final note, and requests that come at once.
"""
import base64
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from collections import namedtuple
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core_fakes import FakeCode, FakeHistory, FakePictures, UnreadableCode, png  # noqa: E402
from difftate.adapters.inbound.review_api import ReviewApi, ShownView  # noqa: E402
from difftate.adapters.outbound import git  # noqa: E402
from difftate.adapters.outbound.coding_agents.reply_channel import DT_REPLY  # noqa: E402
from difftate.adapters.outbound.history_files import HistoryFiles  # noqa: E402
from difftate.adapters.outbound.local_store import LocalStore  # noqa: E402
from difftate.adapters.outbound.memory_store import MemoryStore  # noqa: E402
from difftate.adapters.outbound.picture_files import PictureFiles  # noqa: E402
from difftate.core.changes.model import ChangesSince  # noqa: E402
from difftate.core.dispatch.review_path_run import RunStatus  # noqa: E402
from difftate.core.review.model import CouldNotRead, NotFound  # noqa: E402
from difftate.main import bind_review  # noqa: E402

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "review_api_script.json")
RELEASED = os.path.join(ROOT, "tests", "fixtures", "review_api_released.json")
LONG = "".join(f"line_{n} = {n}\n" for n in range(1, 21))
REVIEW_PATH = ("Mostly new behaviour in `app.py`; `lib.py` moved.\n\n## 1 `app.py:1-2,4` ★\nSpec: `app.test.py` \"greets\"\n\n### What is new?\nSee \"Greeting\".\n\n"
               "### Side file: `README.md:1-2`\nWhat it says.\n\n## 1.1 `lib.py`\n\n### Why?\nBecause.\n\n"
               "## Section: Greeting\nIt is an f-string.\n\n## Skipped\n- `long.py` — numbers only\n")

CLAIMS = ("Branch: feature\nCommit: <commit>\nReport: /tmp/runs/report.html\n\n"
          "## Greets in an f-string\nAC: 1 (S1, S2)\nSource: ticket line 1\nResult: VERIFIED\nCode: `app.py:1-2`\n"
          "Thumbnail: /tmp/runs/greet.png\n\n- PASS: the unit tests\n- MODEL-OK: reads right\n\n"
          "## Long numbers\nSource: ticket line 2\nResult: OPEN\n\n- NOT RUN: e2e, no browser\n")


def agent_list_functions(review, names, repository=lambda: ""):
    """The API's entry functions for a machine's agent list <names>, whose
    default is the first: who_replies and check_agent."""
    def who_replies():
        chosen = review.read_agent_override()
        return SimpleNamespace(name=chosen or repository() or names[0], names=names,
                               source="review" if chosen else "repository" if repository() else "machine")

    def check_agent(name):
        if name not in names:
            raise NotFound(f"no agent '{name}' in the agent list: {', '.join(names)}")

    return {"who_replies": who_replies, "check_agent": check_agent}


def serve(repo, folder, history):
    """The review API on the review of "feature" against "main" in <repo>, and
    what Dispatch does to that review (runs, threads moving with their code).
    The one place this test knows how the API is built: as the watcher builds
    it, over the local store, the review history files and git."""
    store = LocalStore.open(folder, "feature", "main")
    about = store.review()
    review = bind_review(store, git.GitCodeReader(repo, "main", "feature", about["id"]),
                         HistoryFiles({"review": about["id"]}, history), about,
                         pictures=PictureFiles(os.path.join(os.path.dirname(history), "watcher-home", "pictures")))
    shown = ShownView("", lambda view: git.need_view(repo, view))
    entry = SimpleNamespace(review=review, shown=shown, root=repo, shown_warnings=lambda: [],
                            **agent_list_functions(review, ["personal", "work"]))
    api = ReviewApi(lambda given, base: entry, os.path.join(os.path.dirname(history), "watcher-home"),
                    default_reviewer=git.user_name)
    api.test_folder = repo

    class Served:
        def path_run(self, outcome, status):
            """What asking for a review path gives from now on, and where its run stands."""
            entry.write_review_path, entry.review_path_run = lambda: outcome, lambda: status

        def start_run(self, thread_ids):
            review.start_run([t.thread for t in review.list_threads() if t.thread.id in thread_ids])

        def end_run(self, outcome):
            review.end_run(outcome)

        def move_with_code(self):
            review.move_with_code()

    served = Served()
    served.path_run("there", None)
    served.api = api
    return served


def answer_of(response):
    """What the API answered: its JSON, its text for a text/plain answer (the export), or for media
    (a claim's picture or video) its type and size, as text."""
    data = response.read()
    if response.headers.get_content_type() == "text/plain":
        return data.decode("utf-8")
    if response.headers.get_content_maintype() in ("image", "video"):
        return f"<{response.headers.get_content_type()}, {len(data)} bytes>"
    return json.loads(data or b"null")


def wait_until(check, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if check():
            return
        time.sleep(0.05)
    raise AssertionError("timed out")


def with_folder(path, folder):
    return path + ("&" if "?" in path else "?") + "folder=" + urllib.parse.quote(folder, safe="")


def ask(api, method, path, payload=None, token=True, body=None, folder=True):
    """Call the review API as a viewer would, about the folder it serves (<folder> False: naming none,
    or a string: that one): (status, the JSON answer, or the text of the export)."""
    if folder:
        path = with_folder(path, api.test_folder if folder is True else folder)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {api.token}"
    data = body if body is not None else (None if payload is None else json.dumps(payload).encode())
    req = urllib.request.Request(api.address().url + path, method=method, headers=headers, data=data)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, answer_of(r)
    except urllib.error.HTTPError as e:
        with e:
            return e.code, answer_of(e)


# ── Naming what differs from run to run ──────────────────────────────────────
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
HASH = re.compile(r"\b[0-9a-f]{40}\b")
TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3}Z|\+00:00)")  # +00:00: a warning's
LAUNCH = re.compile(r"127\.0\.0\.1:\d+/\?launch=[\w-]+")
INDEX = re.compile(r"^index [0-9a-f]+\.\.[0-9a-f]+", re.M)


class Names:
    """Each id and hash named by its first appearance: <id-1>, <hash-1>, …"""

    def __init__(self, paths=None):
        self.seen = {}
        self.paths = dict(paths or {})  # path: its name, for a machine's own paths in the answers

    def _name(self, kind, found):
        return self.seen.setdefault(found, f"<{kind}-{sum(1 for v in self.seen.values() if v.startswith('<' + kind)) + 1}>")

    def text(self, s):
        s = INDEX.sub("index <blob>..<blob>", s)
        s = UUID.sub(lambda m: self._name("id", m[0]), s)
        s = HASH.sub(lambda m: self._name("hash", m[0]), s)
        # The export names a thread by the first 8 characters of its id
        for found, name in list(self.seen.items()):
            if UUID.fullmatch(found):
                s = s.replace(found[:8], name[:-1] + ":8>")
        for path, name in self.paths.items():
            s = s.replace(path, name)
        s = LAUNCH.sub("127.0.0.1:<port>/?launch=<code>", s)
        return TIME.sub("<time>", s)

    def json(self, value):
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, list):
            return [self.json(v) for v in value]
        if isinstance(value, dict):
            return {self.text(k): self.json(v) for k, v in value.items()}
        return value


# ── What a transcript shows the API publishes ────────────────────────────────
# A value's kind, as JSON has them: what the failure calls it
KINDS = {dict: "an object", list: "a list", str: "a string", int: "a number", float: "a number",
         bool: "a boolean", type(None): "null"}
Kind = namedtuple("Kind", "name")
# The fields whose value is one of a closed set a viewer acts on: renaming a
# value breaks it. Every other string is free to change (a body, an error, an id)
CLOSED_SETS = {"status", "state", "mode", "side", "author", "kind", "source", "via", "result", "verdict"}
Value = namedtuple("Value", "text")
ID_IN_PATH = re.compile(r"^(/api/(?:threads|notes))/[^/]+")


def route_of(method, path):
    """The route a request asked: no query, and any id (or one that names
    nothing) as <id>."""
    return method + " " + ID_IN_PATH.sub(r"\1/<id>", path.split("?")[0])


def no_such_call(s):
    """A step that asked for a call the API doesn't have: it publishes nothing,
    and adding that call later breaks no viewer."""
    return s["status"] == 405 or (s["status"], s["answer"]) == (404, {"error": "not found"})


def facts_of(transcript):
    """Each thing a transcript shows, as a path from its route: the route, a
    status, then down an answer each value's kind and, below it, an object's
    fields, a list's items ("[]"), or a closed set's value. The same route's
    steps add up."""
    facts = set()

    def walk(value, at):
        facts.add(at)
        at += (Kind(KINDS[type(value)]),)
        facts.add(at)
        if isinstance(value, str) and at[-2] in CLOSED_SETS:
            facts.add(at + (Value(value),))
        if isinstance(value, dict):
            for field, inner in value.items():
                walk(inner, at + (field,))
        if isinstance(value, list):
            for item in value:
                walk(item, at + ("[]",))

    for s in transcript:
        if no_such_call(s):
            continue
        route = (route_of(*s["request"][:2]),)
        facts.add(route)
        walk(s["answer"], route + (s["status"],))
    return facts


def gone_since(released, current):
    """What <released> shows and <current> doesn't, one line each; only the
    outermost of what is gone (a route, not also its statuses)."""
    gone = facts_of(released) - facts_of(current)
    return sorted(gone_line(fact) for fact in gone if fact[:-1] not in gone)


def gone_line(fact):
    route, rest = fact[0], fact[1:]
    if not rest:
        return f"{route}: the route is gone"
    status, down = rest[0], rest[1:]
    if not down:
        return f"{route}: status {status} is gone"
    where = ".".join(part for part in down if isinstance(part, str)).replace(".[]", "[]")
    if isinstance(down[-1], Value):
        return f'{route} {status}: {where} is never "{down[-1].text}" now'
    if isinstance(down[-1], Kind):
        return f"{route} {status}: {where or 'the answer'} is no longer {down[-1].name}"
    return f"{route} {status}: {where} is gone"


class TheReviewApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="difftate-review-api-test-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        home = os.path.join(self.tmp, "home")
        os.makedirs(home)
        with open(os.path.join(home, ".gitconfig"), "w") as f:
            f.write("[user]\n\tname = Test\n\temail = test@example.com\n[commit]\n\tgpgsign = false\n")
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(HOME=home, XDG_CONFIG_HOME=os.path.join(home, ".config"), GIT_CONFIG_NOSYSTEM="1",
                   GIT_CONFIG_GLOBAL=os.path.join(home, ".gitconfig"))
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")
        self.write("app.py", "def greet(name):\n    return 'hi ' + name\n")
        self.write("README.md", "# demo\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "first")
        self.git("checkout", "-q", "-b", "feature")
        self.write("app.py", "def greet(name):\n    return f'hello {name}'\n")
        self.write("long.py", LONG)
        self.git("add", ".")
        self.git("commit", "-q", "-m", "second")
        # Uncommitted: README.md staged, long.py not
        self.write("README.md", "# demo\nMore.\n")
        self.git("add", "README.md")
        self.write("long.py", LONG.replace("line_18 = 18", "line_18 = 180"))

        self.served = serve(self.repo, os.path.join(self.repo, ".git", "difftate"),
                            os.path.join(self.tmp, "history"))
        self.served.api.start()
        self.addCleanup(self.served.api.stop)
        self.names = Names({DT_REPLY: "<dt-reply>", self.repo: "<repo>",
                            urllib.parse.quote(self.repo, safe=""): "<repo>"})
        self.transcript = []

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True)

    def write(self, path, text):
        with open(os.path.join(self.repo, path), "w") as f:
            f.write(text)

    def call(self, method, path, payload=None, token=True, body=None, folder=True):
        """Ask the API, and keep the answer in the transcript: the JSON."""
        status, answer = ask(self.served.api, method, path, payload, token, body, folder)
        self.transcript.append({"request": self.names.json([method, path, payload]),
                                "status": status, "answer": self.names.json(answer)})
        return answer

    def anchor(self, file, start, end=None, side="new", code=None):
        end = end or start
        if code is None:
            with open(os.path.join(self.repo, file)) as f:
                code = "\n".join(f.read().split("\n")[start - 1:end])
        return {"file": file, "side": side, "startLine": start, "endLine": end, "code": code}

    def script(self):
        """Every route, as a viewer, Dispatch and the formatter use it."""
        call = self.call
        # The review, the view and the changeset in each view
        call("GET", "/api/review")
        call("GET", "/api/view")
        for query in ("", "?view=", "?view=HEAD~1", "?view=HEAD", "?view=staged", "?view=unstaged", "?view=nope"):
            call("GET", "/api/changeset" + query)
        call("GET", "/api/threads")

        # Threads: on a line, general, in another view, on code that changed, on the old side
        on_line = call("POST", "/api/threads", {"anchor": self.anchor("app.py", 2), "body": "Why an f-string?"})["id"]
        general = call("POST", "/api/threads", {"anchor": None, "body": "Is this ready?", "author": "reviewer"})["id"]
        call("POST", "/api/threads", {"anchor": self.anchor("long.py", 18), "body": "Why 180?", "view": "unstaged"})
        call("POST", "/api/threads", {"anchor": self.anchor("app.py", 1, code="def greet(nam):"), "body": "Typo?"})
        old_side = call("POST", "/api/threads", {"anchor": self.anchor("app.py", 2, side="old",
                                                                       code="    return 'hi ' + name"),
                                                 "body": "Why was this concatenated?"})["id"]
        call("POST", "/api/threads", {"anchor": self.anchor("long.py", 5, 6), "body": "Why 5 and 6?"})
        call("POST", "/api/threads", {"anchor": {"file": "app.py", "side": "new", "startLine": 2, "endLine": 2},
                                      "body": "No code sent"})
        for refused in ({"anchor": self.anchor("app.py", 2), "body": "Mine", "author": "agent"},
                        {"anchor": None, "body": "Mine", "author": "difftate"},
                        {"anchor": {"file": "app.py", "side": "middle", "startLine": 2, "endLine": 2}, "body": "Hi"},
                        {"anchor": {"file": "app.py", "side": "new", "startLine": 3, "endLine": 2}, "body": "Hi"},
                        {"anchor": {"file": "app.py", "side": "new", "startLine": 2, "endLine": 2, "code": 5},
                         "body": "Hi"},
                        {"anchor": None}, {"anchor": None, "body": "  "}, {"anchor": None, "body": "Hi", "view": "nope"},
                        ["not", "an", "object"]):
            call("POST", "/api/threads", refused)

        # Comments, replies and notes
        call("POST", f"/api/threads/{on_line}/comments", {"body": "And the name?"})
        call("POST", f"/api/threads/{general}/comments", {"kind": "comment", "body": "Still?"})
        progress = call("POST", f"/api/threads/{on_line}/comments", {"kind": "progress", "body": "⏳ Thinking…"})["id"]
        queued = call("POST", f"/api/threads/{old_side}/comments", {"kind": "queued", "body": "🕒 Queued"})["id"]
        for refused in ({"kind": "note", "body": "Hi"}, {"kind": "comment"}, {"body": ""}):
            call("POST", f"/api/threads/{on_line}/comments", refused)
        call("POST", "/api/threads/no-such-thread/comments", {"body": "Hello?"})
        call("PATCH", f"/api/notes/{progress}", {"kind": "progress", "body": "⏳ Read app.py"})
        call("PATCH", f"/api/notes/{queued}", {"kind": "progress", "body": "⏳ Picked up"})
        first_comment = self.served_thread(on_line)["comments"][0]["id"]
        for path, refused in ((f"/api/notes/{first_comment}", {"kind": "progress", "body": "Overwritten"}),
                              (f"/api/notes/{progress}", {"kind": "reply", "body": "A reply now"}),
                              (f"/api/notes/{progress}", {"body": "No kind"}),
                              (f"/api/notes/{progress}", {"kind": "progress", "body": " "}),
                              ("/api/notes/no-such-note", {"kind": "progress", "body": "Hello?"})):
            call("PATCH", path, refused)

        # Runs: working, queued, replied and failed
        self.served.start_run([on_line])
        call("GET", "/api/threads")
        call("POST", f"/api/threads/{on_line}/comments", {"kind": "reply", "body": "It reads better."})
        call("POST", "/api/threads", {"anchor": None, "body": "Opened during a run"})
        self.served.end_run("done")
        call("GET", "/api/threads?status=open")
        self.served.start_run([general])
        self.served.end_run("failed")
        call("GET", "/api/threads")

        # A session's reply, with its agent name
        call("POST", f"/api/threads/{old_side}/comments", {"kind": "reply", "body": "It was dead code.",
                                                           "by": "security-pass"})
        # Thread status
        call("PATCH", f"/api/threads/{general}/status", {"status": "resolved"})
        call("PATCH", f"/api/threads/{old_side}/status", {"status": "dismissed", "author": "reviewer"})
        for path, refused in ((f"/api/threads/{on_line}/status", {"status": "resolved", "author": "agent"}),
                              (f"/api/threads/{on_line}/status", {"status": "closed"}),
                              (f"/api/threads/{on_line}/status", {}),
                              ("/api/threads/no-such-thread/status", {"status": "resolved"})):
            call("PATCH", path, refused)
        for query in ("?status=open", "?status=resolved", "?status=dismissed", "?status=closed"):
            call("GET", "/api/threads" + query)
        call("PATCH", f"/api/threads/{old_side}/status", {"status": "open"})

        # Each thread where its code is in each view
        for query in ("?view=", "?view=HEAD~1", "?view=HEAD", "?view=staged", "?view=unstaged",
                      "?view=staged&status=open", "?view=nope"):
            call("GET", "/api/threads" + query)

        # Viewed files
        call("GET", "/api/viewed")
        call("PUT", "/api/viewed", {"file": "long.py"})
        call("PUT", "/api/viewed", {"file": "app.py", "viewed": True})
        call("PUT", "/api/viewed", {"file": "README.md"})
        call("PUT", "/api/viewed", {"file": "README.md", "viewed": False})
        for refused in ({"file": "nope.py"}, {}, {"file": ""}, {"file": "app.py", "viewed": "yes"}):
            call("PUT", "/api/viewed", refused)
        call("GET", "/api/viewed")

        # The reviewer's focus: the file open in a viewer, or none; the feedback reads the time per file from it
        call("GET", "/api/feedback")
        call("PUT", "/api/focus", {"file": "app.py"})
        call("PUT", "/api/focus", {"file": "long.py", "reviewer": "Ada"})
        call("PUT", "/api/focus", {"file": None})
        for refused in ({"file": "nope.py"}, {}, {"file": ""}, {"file": 5}, {"file": "app.py", "reviewer": ""}):
            call("PUT", "/api/focus", refused)
        call("GET", "/api/feedback")

        # Threads move with their code, or are outdated; an edit clears a viewed mark
        self.write("long.py", "# top\n# more\n" + LONG.replace("line_18 = 18", "line_18 = 180"))
        self.served.move_with_code()
        call("GET", "/api/threads")
        call("GET", "/api/threads?view=staged")  # the lines above aren't staged: lines 7-8 are 5-6 there
        call("GET", "/api/viewed")
        self.write("long.py", "# top\n# more\n" + LONG.replace("line_18 = 18", "line_18 = 180")
                   .replace("line_5 = 5", "line_5 = 50"))
        self.served.move_with_code()
        call("GET", "/api/threads?view=unstaged")

        # The view viewers show
        call("PUT", "/api/view", {"view": "HEAD"})
        call("GET", "/api/view")
        call("GET", "/api/changeset")
        for refused in ({"view": "nope"}, {"view": 5}):
            call("PUT", "/api/view", refused)
        call("PUT", "/api/view", {})
        call("GET", "/api/view")

        # Another branch checked out: the review waits for the run, and reads none of its code
        self.git("checkout", "-q", "-b", "other")
        call("GET", "/api/review")
        call("GET", "/api/changeset")
        call("GET", "/api/threads?view=")
        call("POST", "/api/threads", {"anchor": None, "body": "On which branch?"})
        call("PUT", "/api/viewed", {"file": "app.py"})
        call("GET", "/api/viewed")
        call("PUT", "/api/focus", {"file": "app.py"})
        call("PUT", "/api/focus", {"file": None})
        call("GET", "/api/feedback")
        self.git("checkout", "-q", "feature")
        call("GET", "/api/review")

        # A thread on the version of the file the viewer showed: it moves with code that only moved since
        shown = call("GET", "/api/changeset")["versions"]["app.py"]["new"]
        self.write("app.py", "import os\n\ndef greet(name):\n    return f'hello {name}'\n")
        call("POST", "/api/threads", {"anchor": dict(self.anchor("app.py", 4), startLine=2, endLine=2,
                                                     version=shown), "body": "Shown before the import"})
        for refused in (5, ""):
            call("POST", "/api/threads", {"anchor": dict(self.anchor("app.py", 4), version=refused), "body": "Hi"})

        # The review mode: batched holds comments until submit; changing to live submits too
        call("GET", "/api/mode")
        call("PUT", "/api/mode", {"mode": "batched"})
        call("POST", "/api/threads", {"anchor": None, "body": "Held until I submit"})
        call("POST", f"/api/threads/{on_line}/comments", {"body": "A follow-up, held too"})
        call("GET", "/api/review")
        call("GET", "/api/threads?status=open")
        for path, refused in (("/api/mode", {"mode": "pending"}), ("/api/mode", {}),
                              ("/api/mode", {"mode": "live", "author": "agent"})):
            call("PUT", path, refused)
        call("POST", "/api/submit", {"author": "agent"})
        # One held thread alone: the others stay held; one that isn't held, or no thread, is refused
        call("POST", "/api/submit", {"thread": on_line})
        for refused in (on_line, "no-such-thread", "", None, 5):
            call("POST", "/api/submit", {"thread": refused})
        call("POST", "/api/submit", {})
        call("GET", "/api/threads?status=open")
        call("POST", "/api/submit")
        call("PUT", "/api/mode", {"mode": "batched"})
        call("POST", "/api/threads", {"anchor": None, "body": "Held, then live"})
        # The export: held threads by their state, the folder in the reply command when one was given
        call("GET", "/api/export")
        call("GET", f"/api/export?reply_folder={urllib.parse.quote(self.repo)}")
        call("GET", "/api/export?reply_name=security-pass")
        call("GET", "/api/export?reply_name=%20")
        # Sharing: the open threads for another reviewer, and how much was left out
        call("GET", "/api/share")
        call("POST", "/api/share", {})
        call("PUT", "/api/mode", {"mode": "live", "author": "reviewer"})
        call("GET", "/api/mode")
        call("GET", "/api/export")
        call("POST", "/api/export", {})

        # What isn't a route, a method, a token or JSON
        call("GET", "/api/nope")
        call("POST", "/api/review", {})
        call("GET", "/api/threads", token=False)
        call("POST", "/api/threads", body=b"{not json")

        # The review path: none, one with all it can say, in a view, and a broken one (a warning)
        call("GET", "/api/review-path")
        self.write("lib.py", "x = 1\n")
        self.write("notes.md", "# notes\n")
        self.write("review-path.md", REVIEW_PATH)
        call("GET", "/api/review-path")
        call("GET", "/api/review-path?view=staged")
        call("GET", "/api/review-path?view=nope")
        call("GET", "/api/feedback")
        self.write("review-path.md", "## Oops\n")
        call("GET", "/api/review")
        call("GET", "/api/review-path")

        # The run that writes it: nothing to do, writing, and one that failed
        call("POST", "/api/review-path")
        self.served.path_run("started", RunStatus("writing", "work"))
        call("POST", "/api/review-path")
        self.served.path_run("writing", RunStatus("writing", "work", "Read app.py"))
        call("POST", "/api/review-path")
        call("GET", "/api/review-path")
        self.served.path_run("failed", RunStatus("failed", "work", why="it names no file"))
        call("POST", "/api/review-path")
        call("GET", "/api/review-path")

        call("GET", "/api/feedback")  # the broken path counts as none
        os.remove(os.path.join(self.repo, "review-path.md"))

        # The claims: none, verified at the branch's commit, at a commit git doesn't know, and out of shape
        call("GET", "/api/desk-check")
        head = subprocess.run(["git", "-C", self.repo, "rev-parse", "HEAD"], check=True, capture_output=True,
                              text=True).stdout.strip()
        self.write("desk-check.md", CLAIMS.replace("<commit>", head))
        call("GET", "/api/desk-check")
        self.write("desk-check.md", CLAIMS.replace("<commit>", "0000000"))  # a commit git doesn't know: all Stale
        call("GET", "/api/desk-check")
        self.write("desk-check.md", "## No branch\n")
        call("GET", "/api/desk-check")

        # A claim's media: one desk-check.md names, one it doesn't, and one of a type that is never served
        self.write("desk-check.md", CLAIMS.replace("<commit>", head) + "- PASS: [shot](greet.png), [log](run.log)\n")
        with open(os.path.join(self.repo, "greet.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"picture")
        self.write("run.log", "a log\n")
        for path in ("greet.png", "other.png", "run.log"):
            call("GET", "/api/desk-check/media?path=" + path)
        for name in ("desk-check.md", "greet.png", "run.log"):
            os.remove(os.path.join(self.repo, name))

        # Threads on a claim and on a proof: listed with acAnchor and anchor null, still placed when a
        # rerun only writes its media to new paths, Outdated when the proof's text or the claim's title changes
        rerun = CLAIMS.replace("<commit>", head) + ("- PASS: the page [shot](/tmp/runs/<run>/greet.png)\n"
                                                    "- PASS: the e2e [video](/tmp/runs/<run>/e2e.webm)\n")
        self.write("desk-check.md", rerun.replace("<run>", "1"))
        greets = {"commit": head, "title": "Greets in an f-string", "source": "ticket line 1", "result": "VERIFIED",
                  "proof": None}
        shot = {"commit": head, "title": "Long numbers", "source": "ticket line 2", "result": "OPEN",
                "proof": {"verdict": "PASS", "text": "the page [shot](/tmp/runs/1/greet.png)"}}
        call("POST", "/api/threads", {"anchor": None, "acAnchor": greets, "body": "Is a greeting enough?"})
        call("POST", "/api/threads", {"anchor": None, "acAnchor": shot, "body": "Which page?"})
        for refused in (dict(greets, title=" "), dict(greets, result=""), {"title": "Greets in an f-string"},
                        dict(greets, proof={"verdict": "PASS"}), dict(greets, title=5)):
            call("POST", "/api/threads", {"anchor": None, "acAnchor": refused, "body": "Hi"})
        call("POST", "/api/threads", {"anchor": self.anchor("app.py", 2), "acAnchor": greets, "body": "Both?"})
        # A box on a screenshot: the thread keeps the media, the box and the marked picture's hash; the picture
        # is served behind the token. Refused: media desk-check.md doesn't name, no PNG, no box, a box out of shape,
        # a picture that isn't base64
        marked = dict(greets, media={"path": "/tmp/runs/greet.png"}, box={"x": 4, "y": 8, "w": 30, "h": 20})
        picture = base64.b64encode(png(64, 32)).decode()
        boxed = call("POST", "/api/threads", {"anchor": None, "acAnchor": marked, "picture": picture,
                                              "body": "Why this word?"})
        for refused, sent in ((dict(marked, media={"path": "/tmp/runs/other.png"}), picture),
                              (marked, base64.b64encode(b"GIF89a gif").decode()), (dict(marked, box=None), picture),
                              (dict(marked, box={"x": 0, "y": 0, "w": 0, "h": 5}), picture),
                              (dict(marked, box={"x": 40, "y": 8, "w": 30, "h": 20}), picture),
                              (dict(marked, box={"x": "4"}), picture), (dict(marked, media="/tmp/runs/greet.png"), picture),
                              (marked, "not base64!")):
            call("POST", "/api/threads", {"anchor": None, "acAnchor": refused, "picture": sent, "body": "Hi"})
        # A box on a paused video frame, and a range of frames with no box (#359): the thread keeps the frame
        # time; the picture is one frame. Refused: a frame on a picture, a video with no frame, a range that
        # ends before it starts, a frame out of shape
        on_video = dict(greets, title="Long numbers", source="ticket line 2", result="OPEN",
                        proof={"verdict": "PASS", "text": "the e2e [video](/tmp/runs/1/e2e.webm)"},
                        media={"path": "/tmp/runs/1/e2e.webm"}, box={"x": 4, "y": 8, "w": 30, "h": 20},
                        frame={"start": 3.25, "end": 3.25})
        call("POST", "/api/threads", {"anchor": None, "acAnchor": on_video, "picture": picture, "body": "What is this?"})
        call("POST", "/api/threads", {"anchor": None, "acAnchor": dict(on_video, box=None, frame={"start": 1, "end": 4.5}),
                                      "picture": picture, "body": "Why does it jump?"})
        for refused in (dict(marked, frame={"start": 1, "end": 1}), dict(on_video, frame=None),
                        dict(on_video, frame={"start": 4.5, "end": 1}), dict(on_video, frame={"start": "1"})):
            call("POST", "/api/threads", {"anchor": None, "acAnchor": refused, "picture": picture, "body": "Hi"})
        call("GET", f"/api/threads/{boxed['id']}/picture")
        call("GET", f"/api/threads/{boxed['id']}/picture", token=False)
        call("GET", "/api/threads/nope/picture")
        self.write("desk-check.md", rerun.replace("<run>", "2"))
        call("GET", "/api/threads?status=open")
        self.write("desk-check.md", rerun.replace("<run>", "2").replace("the page", "the home page")
                   .replace("## Greets in", "## Greets with"))
        call("GET", "/api/threads?status=open")
        os.remove(os.path.join(self.repo, "desk-check.md"))
        call("GET", "/api/threads?status=open")  # desk-check.md gone: every claim thread Outdated
        call("GET", f"/api/threads/{boxed['id']}/picture")  # the picture stays with an Outdated thread


        # Done
        call("GET", "/api/done")
        call("PUT", "/api/done", {"done": True})
        call("GET", "/api/done")
        call("PUT", "/api/done", {"done": False, "author": "reviewer"})
        call("PUT", "/api/done", {"done": True, "author": "agent"})
        call("PUT", "/api/done", {})
        self.git("checkout", "-q", "other")
        call("PUT", "/api/done", {"done": True})
        self.git("checkout", "-q", "feature")

        # The coding agent that replies
        call("GET", "/api/agent")
        call("PUT", "/api/agent", {"agent": "work"})
        call("PUT", "/api/agent", {"agent": None})
        for refused in ({"agent": "nope"}, {}, {"agent": "work", "author": "agent"}):
            call("PUT", "/api/agent", refused)

        # Importing another reviewer's shared file: refused while live, then added held, once
        theirs = {"version": 1, "branch": "feature", "threads": [
            {"id": "aaaaaaaa-0000-4000-8000-000000000001",
             "anchor": dict(self.anchor("app.py", 2), snapshot=None, view=""),
             "comments": [{"id": "aaaaaaaa-0000-4000-8000-000000000002", "body": "Why greet at all?",
                           "time": "2026-11-07T10:00:00.000Z", "reviewer": "Ann"}]}]}
        call("POST", "/api/import", {"shared": theirs})
        call("PUT", "/api/mode", {"mode": "batched"})
        call("POST", "/api/import", {"shared": theirs, "author": "agent"})
        call("POST", "/api/import", {"shared": dict(theirs, branch="other")})
        call("POST", "/api/import", {"shared": dict(theirs, version=2)})
        call("POST", "/api/import", {"shared": theirs})
        call("GET", "/api/mode")
        call("POST", "/api/import", {"shared": theirs})
        call("GET", "/api/import")

        # The launch link, and last, stop
        call("POST", "/api/launch", {})
        call("POST", "/api/stop", {}, folder=False)

    def test_the_scripted_review_gets_a_200_from_every_route_the_api_has(self):
        """A route the transcript lacks could be removed once released, and no check would see it."""
        with open(FIXTURE, encoding="utf-8") as f:
            answered = [(s["request"][0], s["request"][1].split("?")[0]) for s in json.load(f) if s["status"] == 200]

        lacking = [f"{method} {path.pattern}" for method, path in self.served.api.routes()
                   if not any(m == method and path.match(p) for m, p in answered)]

        self.assertEqual(lacking, [])

    def served_thread(self, tid):
        """A thread as the API lists it, outside the transcript."""
        return next(t for t in ask(self.served.api, "GET", "/api/threads")[1] if t["id"] == tid)

    def test_every_route_answers_a_scripted_review_as_it_did_before(self):
        self.script()

        if os.environ.get("DT_RECORD"):
            os.makedirs(os.path.dirname(FIXTURE), exist_ok=True)
            with open(FIXTURE, "w", encoding="utf-8") as f:
                f.write(json.dumps(self.transcript, indent=1, ensure_ascii=False) + "\n")
            self.skipTest(f"recorded {FIXTURE}")
        with open(FIXTURE, encoding="utf-8") as f:
            recorded = json.load(f)
        for n, (now, before) in enumerate(zip(self.transcript, recorded)):
            with self.subTest(step=n, request=before["request"]):
                self.assertEqual(now, before)
        self.assertEqual(len(self.transcript), len(recorded))


def step(method, path, status, answer):
    """One step of a transcript."""
    return {"request": [method, path, None], "status": status, "answer": answer}


class TheReviewApiOnlyGrows(unittest.TestCase):
    """What the released transcript shows must still be in the current one."""

    def test_todays_transcript_still_shows_everything_released(self):
        with open(FIXTURE, encoding="utf-8") as f, open(RELEASED, encoding="utf-8") as g:
            current, released = json.load(f), json.load(g)

        self.assertEqual(gone_since(released, current), [], "the review API only grows (ADR 0010)")

    def test_a_route_that_is_gone_is_named(self):
        review = step("GET", "/api/review", 200, {})
        done = step("GET", "/api/done", 200, {})

        self.assertEqual(gone_since([review, done], [review]), ["GET /api/done: the route is gone"])

    def test_a_status_that_is_gone_is_named(self):
        listed = step("GET", "/api/threads", 200, [])
        refused = step("GET", "/api/threads", 401, [])

        self.assertEqual(gone_since([listed, refused], [listed]), ["GET /api/threads: status 401 is gone"])

    def test_a_field_that_is_removed_or_renamed_is_named_down_to_where_it_is(self):
        released = [step("GET", "/api/threads", 200, [{"state": "waiting", "anchor": {"file": "app.py"}}])]

        for what, now in (("removed", [{"anchor": {"file": "app.py"}}]),
                          ("renamed", [{"phase": "waiting", "anchor": {"file": "app.py"}}])):
            with self.subTest(what):
                self.assertEqual(gone_since(released, [step("GET", "/api/threads", 200, now)]),
                                 ["GET /api/threads 200: [].state is gone"])
        self.assertEqual(gone_since(released, [step("GET", "/api/threads", 200, [{"state": "waiting", "anchor": {}}])]),
                         ["GET /api/threads 200: [].anchor.file is gone"])

    def test_a_value_of_another_kind_is_named_with_the_kind_that_is_gone(self):
        released = [step("GET", "/api/done", 200, {"openThreads": 2, "commit": None, "done": True})]

        for field, now, expected in (("openThreads", "2", "openThreads is no longer a number"),
                                     ("commit", "abc", "commit is no longer null"),
                                     ("done", 1, "done is no longer a boolean")):
            with self.subTest(field):
                answer = dict(released[0]["answer"], **{field: now})
                self.assertEqual(gone_since(released, [step("GET", "/api/done", 200, answer)]),
                                 [f"GET /api/done 200: {expected}"])
        self.assertEqual(gone_since(released, [step("GET", "/api/done", 200, ["no", "object"])]),
                         ["GET /api/done 200: the answer is no longer an object"])

    def test_a_renamed_value_of_a_field_with_a_closed_set_is_named(self):
        released = [step("GET", "/api/threads", 200, [{field: "old"}])
                    for field in ("status", "state", "mode", "side", "author", "kind", "source")]

        for was in released:
            [field] = was["answer"][0]
            with self.subTest(field):
                self.assertEqual(gone_since([was], [step("GET", "/api/threads", 200, [{field: "new"}])]),
                                 [f'GET /api/threads 200: [].{field} is never "old" now'])

    def test_free_text_may_change_and_a_closed_set_may_get_a_new_value(self):
        released = [step("GET", "/api/threads", 200, [{"status": "open", "body": "Why?", "id": "<id-1>"}])]
        now = [step("GET", "/api/threads", 200, [{"status": "open", "body": "How?", "id": "<id-2>"}]),
               step("GET", "/api/threads", 200, [{"status": "archived", "body": "", "id": "<id-3>"}])]

        self.assertEqual(gone_since(released, now), [])

    def test_what_is_extra_passes_a_route_a_status_a_field_a_kind_and_a_step(self):
        released = [step("GET", "/api/threads", 200, [{"state": "waiting"}])]
        now = [step("GET", "/api/threads", 200, [{"state": "waiting", "label": "new"}]),
               step("GET", "/api/threads", 200, [{"state": None}]),
               step("GET", "/api/threads", 400, {"error": "no"}),
               step("GET", "/api/new", 200, {})]

        self.assertEqual(gone_since(released, now), [])

    def test_an_answer_that_there_is_no_such_call_publishes_nothing_so_the_call_can_be_added(self):
        released = [step("GET", "/api/nope", 404, {"error": "not found"}),
                    step("POST", "/api/review", 405, {"error": "method not allowed"})]
        now = [step("GET", "/api/nope", 200, {}), step("POST", "/api/review", 200, {})]

        self.assertEqual(gone_since(released, now), [])
        thread = step("PATCH", "/api/threads/no-such-thread/status", 404, {"error": "no thread"})
        self.assertEqual(gone_since([thread], []), ["PATCH /api/threads/<id>/status: the route is gone"],
                         "a route's own 404, for what it doesn't find, is published")

    def test_a_route_is_the_same_whatever_id_or_query_its_steps_ask_with(self):
        released = [step("GET", "/api/threads?view=staged", 200, []),
                    step("PATCH", "/api/notes/<id-17>", 200, {}),
                    step("POST", "/api/threads/<id-1>/comments", 200, {}),
                    step("PATCH", "/api/threads/no-such-thread/status", 404, {})]
        now = [step("GET", "/api/threads", 200, []),
               step("PATCH", "/api/notes/<id-30>", 200, {}),
               step("POST", "/api/threads/<id-2>/comments", 200, {}),
               step("PATCH", "/api/threads/<id-9>/status", 404, {})]

        self.assertEqual(gone_since(released, now), [])
        self.assertEqual(gone_since(released, now[:2]), ["PATCH /api/threads/<id>/status: the route is gone",
                                                         "POST /api/threads/<id>/comments: the route is gone"])


VIEWS = ("", "HEAD", "staged", "unstaged")


def a_fake_view(view):
    """The view check, as the git adapter's need_view: NotFound for no view."""
    if view not in VIEWS:
        raise NotFound(f"no view '{view}'")
    return view


class ServedOnFakes:
    """The review API on the use cases as the watcher binds them, over the
    memory store and a fake code reader."""

    def serve(self, store=None, code=None, view="", default_reviewer=None, pictures=None):
        tmp = tempfile.mkdtemp(prefix="difftate-review-api-fakes-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        self.review = bind_review(store or MemoryStore(), code or FakeCode({"app.py": "x = 1\n"}),
                                  FakeHistory(), {"id": "r", "branch": "feature", "base": "main"}, pictures=pictures)
        self.agents = ["personal", "work"]  # the machine's agent list; its default is the first
        self.repository_agent = ""

        self.warnings = []
        entry = SimpleNamespace(review=self.review, shown=ShownView(view, a_fake_view), root=tmp,
                                shown_warnings=lambda: list(self.warnings), review_path_run=lambda: None,
                                **agent_list_functions(self.review, self.agents, lambda: self.repository_agent))

        def folders(folder, base):
            if folder != tmp:
                raise NotFound(f"{folder} is not a checked-out folder of a git repository")
            self.asked_base = base
            return entry

        self.stopped = []
        self.api = ReviewApi(folders, tmp, default_reviewer=default_reviewer, on_stop=lambda: self.stopped.append(1))
        self.api.test_folder = tmp
        self.api.start()
        self.addCleanup(self.api.stop)

    def ask(self, *args, **kwargs):
        return ask(self.api, *args, **kwargs)


class TheReviewApiOnFakes(ServedOnFakes, unittest.TestCase):
    def test_a_held_thread_on_an_ac_is_listed_with_its_anchor_and_held_and_submit_names_it(self):
        self.serve()
        self.ask("PUT", "/api/mode", {"mode": "batched"})
        anchor = {"commit": "abc1234", "title": "Greets", "source": "", "result": "OPEN", "proof": None}
        tid = self.ask("POST", "/api/threads", {"anchor": None, "acAnchor": anchor, "body": "Why?"})[1]["id"]

        [listed] = self.ask("GET", "/api/threads")[1]

        self.assertEqual((listed["held"], listed["comments"][0]["held"], listed["state"], listed["acAnchor"]["title"]),
                         (True, True, "held", "Greets"))
        self.assertEqual(self.ask("GET", "/api/mode")[1]["held"], [tid])
        self.assertEqual(self.ask("POST", "/api/submit", {})[1]["submitted"], [tid])

    def test_a_review_comes_with_its_warnings_each_with_an_id_and_a_time(self):
        self.serve()
        self.assertEqual(self.ask("GET", "/api/review")[1]["warnings"], [])
        warning = {"id": "w1", "time": "2026-01-02T03:04:05+00:00", "text": "the store was restored"}
        self.warnings.append(warning)

        self.assertEqual(self.ask("GET", "/api/review")[1]["warnings"], [warning])

    def test_every_request_must_name_its_folder(self):
        self.serve()

        for method, path in (("GET", "/api/review"), ("GET", "/api/threads"), ("PUT", "/api/view"),
                             ("POST", "/api/submit"), ("GET", "/api/export"), ("GET", "/api/share"),
                             ("POST", "/api/import")):
            with self.subTest(path=path):
                status, answer = self.ask(method, path, {} if method != "GET" else None, folder=False)
                self.assertEqual(status, 400)
                self.assertIn("folder is required", answer["error"])
        status, answer = self.ask("GET", "/api/threads?folder=", folder=False)
        self.assertEqual((status, "folder is required" in answer["error"]), (400, True), "an empty folder names none")

    def test_a_path_the_watcher_wont_serve_is_refused(self):
        self.serve()

        status, answer = self.ask("GET", "/api/threads", folder="/not/a/checkout")

        self.assertEqual(status, 400)
        self.assertIn("/not/a/checkout is not a checked-out folder", answer["error"])

    def test_a_base_the_request_names_goes_to_the_watcher_and_none_means_the_folders_own(self):
        self.serve()

        self.assertEqual(self.ask("GET", "/api/review?base=develop")[0], 200)
        self.assertEqual(self.asked_base, "develop")
        self.assertEqual(self.ask("GET", "/api/review")[0], 200)
        self.assertEqual(self.asked_base, "")

    def test_a_view_request_no_longer_opens_a_viewer(self):
        self.serve()

        status, answer = self.ask("PUT", "/api/view", {"view": "", "open": "browser"})

        self.assertEqual((status, answer), (200, {"view": ""}), "the watcher never opens a viewer: open is ignored")

    def test_stop_asks_the_watcher_to_stop_after_it_answers_and_names_no_folder(self):
        self.serve()

        self.assertEqual(self.ask("POST", "/api/stop", {}, token=False, folder=False)[0], 401)
        self.assertEqual(self.stopped, [])
        status, answer = self.ask("POST", "/api/stop", {}, folder=False)

        self.assertEqual((status, answer), (200, {"stopping": True}))
        wait_until(lambda: self.stopped)

    def test_a_launch_gives_a_link_to_the_page_naming_the_folder_with_a_single_use_code(self):
        self.serve()

        status, answer = self.ask("POST", "/api/launch", {})

        self.assertEqual(status, 200)
        self.assertRegex(answer["url"], rf"^http://127\.0\.0\.1:\d+/\?launch=[\w-]+&folder={urllib.parse.quote(self.api.test_folder, safe='')}$")

    def test_code_that_cannot_be_read_is_502(self):
        self.serve(code=UnreadableCode())
        anchor = {"file": "app.py", "side": "new", "startLine": 1, "endLine": 1}

        for method, path, payload in (("POST", "/api/threads", {"anchor": anchor, "body": "Why?"}),
                                      ("GET", "/api/changeset", None), ("GET", "/api/viewed", None),
                                      ("PUT", "/api/viewed", {"file": "app.py"})):
            with self.subTest(path=path):
                status, answer = self.ask(method, path, payload)
                self.assertEqual((status, set(answer)), (502, {"error"}))

    def test_a_change_the_store_cannot_keep_is_502(self):
        self.serve(store=StoreThatCannotWrite())

        self.assertEqual(self.ask("POST", "/api/threads", {"body": "Is this ready?"}),
                         (502, {"error": "could not write the review"}))
        self.assertEqual(self.ask("GET", "/api/threads"), (200, []))

    def test_a_final_note_is_409(self):
        self.serve()
        tid = self.ask("POST", "/api/threads", {"body": "Is this ready?"})[1]["id"]
        note = self.review.add_comment("difftate", tid, "progress", "Thinking…")
        self.review.edit_note("difftate", note.id, "progress", "✅ Done in 3s", final=True)

        self.assertEqual(self.ask("PATCH", f"/api/notes/{note.id}", {"kind": "progress", "body": "Late"}),
                         (409, {"error": f"the note {note.id} is final"}))

    def test_a_view_shown_that_is_no_view_now_is_400_not_404(self):
        self.serve(view="HEAD~3")  # its commit is gone since it was shown

        status, answer = self.ask("GET", "/api/changeset")

        self.assertEqual((status, answer), (400, {"error": "no view 'HEAD~3'"}))

    def test_comments_sent_at_once_each_keep_their_own_place(self):
        self.serve(store=SlowStore())
        tid = self.ask("POST", "/api/threads", {"body": "Is this ready?"})[1]["id"]

        def comment(n):
            self.ask("POST", f"/api/threads/{tid}/comments", {"body": f"Comment {n}"})
        senders = [threading.Thread(target=comment, args=(n,)) for n in range(8)]
        for sender in senders:
            sender.start()
        for sender in senders:
            sender.join()

        [thread] = self.review.list_threads()
        self.assertEqual(sorted(c.body for c in thread.thread.comments[1:]), [f"Comment {n}" for n in range(8)])
        self.assertEqual([c.seq for c in thread.thread.comments], list(range(1, 10)), "each its own place")


class TheDoneRoutes(ServedOnFakes, unittest.TestCase):
    """GET and PUT /api/done: whether the review is Done, and the reviewer's mark."""

    def serve(self, code=None, **kwargs):
        self.code = code or FakeCode({"app.py": "x = 1\n"}, commit="commit-1")
        super().serve(code=self.code, **kwargs)

    def test_a_review_nobody_marked_is_not_done(self):
        self.serve()

        self.assertEqual(self.ask("GET", "/api/done"), (200, {
            "done": False, "time": None, "commit": None, "lastMark": None, "head": "commit-1",
            "openThreads": 0, "runsInFlight": 0}))

    def test_the_reviewer_marks_it_done_at_the_head_commit_and_the_answer_says_so(self):
        self.serve()

        status, answer = self.ask("PUT", "/api/done", {"done": True})

        self.assertEqual(status, 200)
        mark = {"kind": "done", "time": answer["time"], "commit": "commit-1"}
        self.assertRegex(answer["time"], r"^\d{4}-\d{2}-\d{2}T")
        self.assertEqual(answer, {"done": True, "time": answer["time"], "commit": "commit-1", "lastMark": mark,
                                  "head": "commit-1", "openThreads": 0, "runsInFlight": 0})
        self.assertEqual(self.ask("GET", "/api/done"), (200, answer))

    def test_it_counts_the_open_threads_and_those_with_a_run_in_flight(self):
        self.serve()
        first = self.ask("POST", "/api/threads", {"body": "Is this ready?"})[1]["id"]
        self.ask("POST", "/api/threads", {"body": "And this?"})
        self.review.start_run([t.thread for t in self.review.list_threads() if t.thread.id == first])

        answer = self.ask("GET", "/api/done")[1]

        self.assertEqual((answer["openThreads"], answer["runsInFlight"]), (2, 2))

    def test_the_reviewer_undoes_it(self):
        self.serve()
        self.ask("PUT", "/api/done", {"done": True})

        status, answer = self.ask("PUT", "/api/done", {"done": False})

        self.assertEqual((status, answer["done"], answer["commit"], answer["lastMark"]["kind"]),
                         (200, False, None, "undone"))

    def test_a_new_commit_clears_it(self):
        self.serve()
        self.ask("PUT", "/api/done", {"done": True})
        self.code.commit = "commit-2"

        answer = self.ask("GET", "/api/done")[1]

        self.assertEqual((answer["done"], answer["head"], answer["lastMark"]["kind"], answer["lastMark"]["commit"]),
                         (False, "commit-2", "cleared", "commit-2"))

    def test_a_new_thread_does_not_clear_it(self):
        self.serve()
        self.ask("PUT", "/api/done", {"done": True})

        self.ask("POST", "/api/threads", {"body": "One more thing"})

        answer = self.ask("GET", "/api/done")[1]
        self.assertEqual((answer["done"], answer["openThreads"]), (True, 1))

    def test_only_a_reviewer_marks_or_undoes_it(self):
        self.serve()

        for author in ("agent", "difftate"):
            with self.subTest(author=author):
                status, answer = self.ask("PUT", "/api/done", {"done": True, "author": author})
                self.assertEqual((status, set(answer)), (403, {"error"}))
        self.assertFalse(self.ask("GET", "/api/done")[1]["done"])
        self.ask("PUT", "/api/done", {"done": True})
        self.assertEqual(self.ask("PUT", "/api/done", {"done": False, "author": "agent"})[0], 403)
        self.assertTrue(self.ask("GET", "/api/done")[1]["done"])

    def test_a_request_that_does_not_say_done_or_not_is_400(self):
        self.serve()

        for payload in (None, {}, {"done": "yes"}, {"done": 1}, [True]):
            with self.subTest(payload=payload):
                status, answer = self.ask("PUT", "/api/done", payload)
                self.assertEqual((status, set(answer)), (400, {"error"}))
        self.assertFalse(self.ask("GET", "/api/done")[1]["done"])

    def test_while_another_branch_is_checked_out_marking_it_is_409(self):
        self.serve()
        self.code.checked_out = False

        status, answer = self.ask("PUT", "/api/done", {"done": True})

        self.assertEqual((status, set(answer)), (409, {"error"}))

    def test_a_branch_the_repository_does_not_have_cannot_be_marked(self):
        self.serve()
        self.code.commit = None

        status, answer = self.ask("PUT", "/api/done", {"done": True})

        self.assertEqual((status, set(answer)), (502, {"error"}))

    def test_a_mark_the_store_cannot_keep_is_502(self):
        self.serve(store=StoreThatCannotWrite())

        status, answer = self.ask("PUT", "/api/done", {"done": True})

        self.assertEqual((status, answer), (502, {"error": "could not write the review"}))
        self.assertFalse(self.ask("GET", "/api/done")[1]["done"])

    def test_the_watcher_records_the_clearing_a_new_commit_makes(self):
        self.serve()
        self.ask("PUT", "/api/done", {"done": True})
        self.code.commit = "commit-2"

        self.review.clear_done()

        self.assertEqual(self.ask("GET", "/api/done")[1]["lastMark"]["kind"], "cleared")


class TheExportRoute(ServedOnFakes, unittest.TestCase):
    """GET /api/export: the review as text for an agent session the reviewer
    starts. It writes no event."""

    def a_thread(self, body="Is this ready?"):
        return self.ask("POST", "/api/threads", {"body": body})[1]["id"]

    def test_answers_the_review_as_text_with_its_commits_threads_states_and_how_to_reply(self):
        self.serve(code=FakeCode({"app.py": "x = 1\n"}, messages=["Start with x"]))
        self.ask("PUT", "/api/mode", {"mode": "batched"})
        tid = self.a_thread("Why x?")

        status, text = self.ask("GET", "/api/export")

        self.assertEqual(status, 200)
        self.assertIn("Start with x", text)
        self.assertIn(f"### Thread {tid[:8]} — general thread (not tied to a line) — open (held)\nreviewer: Why x?",
                      text)
        self.assertRegex(text, r'Reply to a thread with: \S*dt-reply <thread> "<answer>"')

    def test_names_the_folder_in_the_reply_command_when_one_is_given(self):
        self.serve()

        text = self.ask("GET", "/api/export?reply_folder=" + urllib.parse.quote("/work/my demo"))[1]

        self.assertRegex(text, r"dt-reply --folder '/work/my demo' <thread> ")

    def test_with_a_thread_answers_that_thread_alone_by_its_id_or_its_first_8_characters(self):
        self.serve(code=FakeCode({"app.py": "x = 1\n"}, messages=["Start with x"]))
        wanted, other = self.a_thread("Why x?"), self.a_thread("Why y?")

        for given in (wanted, wanted[:8]):
            status, text = self.ask("GET", f"/api/export?thread={given}&reply_folder=" + urllib.parse.quote("/work/demo"))

            self.assertEqual(status, 200)
            self.assertIn("Start with x", text)
            self.assertIn("Why x?", text)
            self.assertNotIn(f"Thread {other[:8]}", text)
            self.assertIn("dt-reply --folder /work/demo <thread> ", text)

    def test_a_thread_that_is_not_in_the_review_is_404(self):
        self.serve()
        self.a_thread()

        self.assertEqual(self.ask("GET", "/api/export?thread=deadbeef")[0], 404)

    def test_a_blank_thread_is_400_not_the_whole_review(self):
        self.serve()

        self.assertEqual(self.ask("GET", "/api/export?thread=")[0], 400)

    def test_writes_no_event_and_changes_no_thread(self):
        store = MemoryStore()
        self.serve(store=store)
        tid = self.a_thread()
        events = list(store.load())

        self.ask("GET", "/api/export")

        self.assertEqual(store.load(), events)
        self.assertEqual(self.ask("GET", "/api/threads")[1][0]["state"], "waiting")
        self.assertEqual(self.ask("GET", "/api/threads")[1][0]["id"], tid)

    def test_needs_the_token(self):
        self.serve()

        self.assertEqual(self.ask("GET", "/api/export", token=False), (401, {"error": "missing or wrong token"}))

    def test_commit_messages_that_cannot_be_read_are_502_not_an_export_without_them(self):
        class UnreadableCommits(FakeCode):
            def commit_messages(self):
                raise CouldNotRead("could not read the review's commits")

        self.serve(code=UnreadableCommits({"app.py": "x = 1\n"}))

        self.assertEqual(self.ask("GET", "/api/export"), (502, {"error": "could not read the review's commits"}))

    def test_is_for_reading_only(self):
        self.serve()

        self.assertEqual(self.ask("POST", "/api/export", {})[0], 405)


class TheReviewPathRoute(ServedOnFakes, unittest.TestCase):
    """GET /api/review-path: the review path the coding agent wrote in the
    folder (review-path.md), read each time a viewer asks."""

    PATH = "## 1 `lib.py` ★\n\n### What is new?\nA helper.\n\n### Why here?\nBoth callers live here.\n\n" \
           "### Side file: `lib.css`\nStyle.\n\n" \
           "## 1.1 `app.py`\n\n### Who calls it?\nmain.\n\n## Skipped\n- `uv.lock` — lockfile only\n"

    def test_with_no_review_path_the_path_is_null(self):
        self.serve()

        self.assertEqual(self.ask("GET", "/api/review-path"), (200, {"path": None, "run": None}))

    def test_it_answers_the_tree_of_stops_with_questions_side_files_key_viewed_marks_and_what_is_not_on_the_path(self):
        self.serve(code=FakeCode({"app.py": "x = 2\n", "lib.py": "y = 1\n", "lib.css": "a {}\n", "uv.lock": "l\n",
                                  "notes.md": "n\n"},
                                 base={"app.py": "x = 1\n"}, review_path=self.PATH))
        self.ask("PUT", "/api/viewed", {"file": "app.py"})
        self.ask("PUT", "/api/viewed", {"file": "lib.css"})

        self.assertEqual(self.ask("GET", "/api/review-path"), (200, {"path": {"stops": [
            {"number": "1", "file": "lib.py", "key": True, "viewed": False, "in_changeset": True,
             "depth": None, "minutes": None, "questions": [
                {"question": "What is new?", "answer": "A helper."},
                {"question": "Why here?", "answer": "Both callers live here."}],
             "side_files": [{"file": "lib.css", "viewed": True, "ranges": [], "text": "Style.", "in_changeset": True}],
             "ranges": [], "specs": [], "see": [],
             "children": [
                 {"number": "1.1", "file": "app.py", "key": False, "viewed": True, "in_changeset": True,
                  "depth": None, "minutes": None, "questions": [
                     {"question": "Who calls it?", "answer": "main."}], "side_files": [], "children": [],
                  "ranges": [], "specs": [], "see": []}]},
        ], "skipped": [{"file": "uv.lock", "reason": "lockfile only", "in_changeset": True}], "not_on_the_path": ["notes.md"],
            "sections": [], "intro": "", "estimate": {"minutes": 0, "noEstimate": 3}}, "run": None}))

    def test_it_answers_each_stops_depth_and_minutes_and_the_estimate_of_the_view(self):
        text = ("## 1 `lib.py` ★\nDepth: read, 10 min\n\n### Q?\nA.\n\n"
                "## 2 `app.py`\nDepth: skim, 2 min\n\n### Q?\nA.\n")
        self.serve(code=FakeCode({"app.py": "x = 2\n", "lib.py": "y = 1\n", "notes.md": "n\n"}, base={}, review_path=text,
                                 views={"HEAD": {"app.py": "x = 2\n", "notes.md": "n\n"}}))

        path = self.ask("GET", "/api/review-path")[1]["path"]
        in_view = self.ask("GET", "/api/review-path?view=HEAD")[1]["path"]

        self.assertEqual([(s["depth"], s["minutes"]) for s in path["stops"]], [("read", 10), ("skim", 2)])
        self.assertEqual(path["estimate"], {"minutes": 12, "noEstimate": 1})
        self.assertEqual(in_view["estimate"], {"minutes": 2, "noEstimate": 1})

    def test_it_answers_the_text_before_the_first_stop_as_the_intro(self):
        self.serve(code=FakeCode({"lib.py": "y = 1\n"}, base={}, review_path="Skim the move.\n\n## 1 `lib.py`\n\n### Q?\nA.\n"))

        self.assertEqual(self.ask("GET", "/api/review-path")[1]["path"]["intro"], "Skim the move.")

    def test_it_answers_ranges_specs_the_sections_a_stop_points_to_and_the_sections_text(self):
        text = ("## 1 `lib.py:3-9,20` ★\nSpec: `lib.test.py` \"adds\"\nSpec: `edge.test.py`\n\n"
                "### What is new?\nA helper, see \"State flow\".\n\n### Side file: `lib.css:2-4`\nStyle.\n\n"
                "## Section: State flow\nIt starts idle.\n\n### Then\nIt loads.\n")
        self.serve(code=FakeCode({"lib.py": "y = 1\n", "lib.css": "a {}\n"}, base={}, review_path=text))

        path = self.ask("GET", "/api/review-path")[1]["path"]

        stop = path["stops"][0]
        self.assertEqual((stop["ranges"], stop["specs"], stop["see"]), (
            [[3, 9], [20, 20]], [{"file": "lib.test.py", "name": "adds"}, {"file": "edge.test.py", "name": ""}],
            ["State flow"]))
        self.assertEqual(stop["side_files"], [{"file": "lib.css", "viewed": False, "ranges": [[2, 4]], "text": "Style.",
                                               "in_changeset": True}])
        self.assertEqual(path["sections"], [{"name": "State flow", "text": "It starts idle.\n\n### Then\nIt loads."}])

    def a_view_code(self):
        return FakeCode({"app.py": "x = 2\n", "lib.py": "y = 1\n", "lib.css": "a {}\n", "uv.lock": "l\n", "notes.md": "n\n"},
                        base={}, review_path=self.PATH, views={"HEAD": {"app.py": "x = 2\n", "notes.md": "n\n"}})

    def test_in_a_view_the_path_is_cut_down_to_its_files_numbers_kept(self):
        self.serve(code=self.a_view_code())

        status, answer = self.ask("GET", "/api/review-path?view=HEAD")

        self.assertEqual(status, 200)
        self.assertEqual([(s["number"], s["file"]) for s in answer["path"]["stops"]], [("1.1", "app.py")])
        self.assertEqual(answer["path"]["skipped"], [])
        self.assertEqual(answer["path"]["not_on_the_path"], ["notes.md"])

    def test_with_no_view_it_follows_the_view_shown(self):
        self.serve(code=self.a_view_code(), view="HEAD")

        answer = self.ask("GET", "/api/review-path")[1]

        self.assertEqual([s["file"] for s in answer["path"]["stops"]], ["app.py"])
        self.assertEqual(answer["path"]["not_on_the_path"], ["notes.md"])

    def test_a_view_given_empty_is_all_changes_whatever_view_is_shown(self):
        self.serve(code=self.a_view_code(), view="HEAD")

        answer = self.ask("GET", "/api/review-path?view=")[1]

        self.assertEqual([s["file"] for s in answer["path"]["stops"]], ["lib.py"])
        self.assertEqual(answer["path"]["not_on_the_path"], ["notes.md"])

    def test_a_view_that_is_no_view_is_a_bad_request(self):
        self.serve(code=self.a_view_code())

        self.assertEqual(self.ask("GET", "/api/review-path?view=nowhere")[0], 400)

    def test_a_rewritten_file_shows_on_the_next_request(self):
        code = FakeCode({"app.py": "x = 1\n", "lib.py": "y = 1\n", "uv.lock": "z\n"}, base={},
                        review_path=self.PATH)
        self.serve(code=code)
        self.ask("GET", "/api/review-path")

        code.review_path = "## 1 `app.py`\n\n### Only this?\nYes.\n"

        self.assertEqual([s["file"] for s in self.ask("GET", "/api/review-path")[1]["path"]["stops"]], ["app.py"])

    BROKEN = "## 1 `app.py`\n\n### Why?\nBecause.\n\n## 2 `app.py`\n\n### Why?\nBecause.\n"

    def test_a_broken_file_is_no_path_and_a_warning_about_the_review_until_it_is_fixed(self):
        code = FakeCode({"app.py": "x = 1\n"}, base={}, review_path=self.BROKEN)
        self.serve(code=code)

        self.assertEqual(self.ask("GET", "/api/review-path"), (200, {"path": None, "run": None}))
        warnings = self.ask("GET", "/api/review")[1]["warnings"]
        self.assertEqual(len(warnings), 1)
        self.assertIn("twice", warnings[0]["text"])
        self.assertIn("review-path.md", warnings[0]["text"])
        self.assertEqual(self.ask("GET", "/api/review")[1]["warnings"][0]["id"], warnings[0]["id"],
                         "the same id while it stays broken the same way: a viewer shows it once")
        code.review_path = "## 1 `app.py`\n\n### Why?\nBecause.\n"
        self.assertEqual(self.ask("GET", "/api/review")[1]["warnings"], [])
        self.assertEqual(len(self.ask("GET", "/api/review-path")[1]["path"]["stops"]), 1)

    def test_another_problem_is_another_warning_and_it_comes_after_the_others(self):
        code = FakeCode({"app.py": "x = 1\n"}, base={}, review_path=self.BROKEN)
        self.serve(code=code)
        self.warnings.append({"id": "w1", "time": "2026-01-02T03:04:05+00:00", "text": "the store was restored"})
        first = self.ask("GET", "/api/review")[1]["warnings"]
        code.review_path = "## Oops\n"

        second = self.ask("GET", "/api/review")[1]["warnings"]

        self.assertEqual([w["id"] for w in first][0], "w1")
        self.assertEqual(len(second), 2)
        self.assertNotEqual(first[1]["id"], second[1]["id"])

    def test_it_needs_the_token(self):
        self.serve()

        self.assertEqual(self.ask("GET", "/api/review-path", token=False), (401, {"error": "missing or wrong token"}))


class TheClaimsRoute(ServedOnFakes, unittest.TestCase):
    """GET /api/desk-check: the claims a verifier wrote in the folder (desk-check.md,
    docs/desk-check-format.md), read each time a viewer asks."""

    CLAIMS = ("Branch: feature\nCommit: c0ffee1\nReport: /tmp/runs/report.html\n\n"
              "## Login works\nAC: 4 (S1, S3)\nSource: ticket line 1\nResult: VERIFIED\nCode: `app.py:1-2`\nThumbnail: /tmp/runs/a.png\n\n"
              "- PASS: the unit tests\n\n"
              "## Logout works\nSource: ticket line 2\nResult: OPEN\n\n- NOT RUN: e2e, no browser\n")

    def test_with_no_claims_the_claims_are_null(self):
        self.serve()

        self.assertEqual(self.ask("GET", "/api/desk-check"), (200, {"deskCheck": None, "problem": None}))

    def test_it_answers_each_claim_with_its_proofs_code_and_stale_and_where_they_were_verified(self):
        self.serve(code=FakeCode({"app.py": "x = 1\n"}, claims=self.CLAIMS,
                                 since={"c0ffee1": ChangesSince(("lib.py",), 3)}))

        self.assertEqual(self.ask("GET", "/api/desk-check"), (200, {"problem": None, "deskCheck": {
            "branch": "feature", "commit": "c0ffee1", "report": "/tmp/runs/report.html", "commitsBehind": 3,
            "checkedOut": "feature", "anotherBranch": False, "trackedByGit": False,
            "items": [
                {"number": 1, "title": "Login works", "source": "ticket line 1", "result": "VERIFIED", "stale": False,
                 "proofs": [{"verdict": "PASS", "text": "the unit tests"}],
                 "code": [{"file": "app.py", "ranges": [[1, 2]]}], "thumbnail": "/tmp/runs/a.png",
                 "ac": {"number": 4, "scenarios": ["S1", "S3"]}},
                {"number": 2, "title": "Logout works", "source": "ticket line 2", "result": "OPEN", "stale": True,
                 "proofs": [{"verdict": "NOT RUN", "text": "e2e, no browser"}], "code": [], "thumbnail": None, "ac": None}]}}))

    def test_claims_for_another_branch_tracked_by_git_with_a_commit_git_does_not_know(self):
        code = FakeCode({"app.py": "x = 1\n"}, claims=self.CLAIMS, claims_tracked=True, on_branch=False)
        self.serve(code=code)

        claims = self.ask("GET", "/api/desk-check")[1]["deskCheck"]

        self.assertEqual({k: claims[k] for k in ("commitsBehind", "checkedOut", "anotherBranch", "trackedByGit")},
                         {"commitsBehind": None, "checkedOut": "other", "anotherBranch": True, "trackedByGit": True})
        self.assertEqual([c["stale"] for c in claims["items"]], [True, True])

    def test_a_file_out_of_shape_is_no_claims_and_the_problem_until_it_is_fixed(self):
        code = FakeCode({"app.py": "x = 1\n"}, claims="## Login works\n")
        self.serve(code=code)

        self.assertEqual(self.ask("GET", "/api/desk-check"),
                         (200, {"deskCheck": None, "problem": "desk-check.md can't be read: no Branch: line before the first AC"}))

        code.claims = self.CLAIMS

        self.assertEqual(len(self.ask("GET", "/api/desk-check")[1]["deskCheck"]["items"]), 2)

    def test_it_needs_the_token(self):
        self.serve()

        self.assertEqual(self.ask("GET", "/api/desk-check", token=False), (401, {"error": "missing or wrong token"}))


PNG = b"\x89PNG\r\n\x1a\n" + b"picture"


def ask_media(api, path, token=True):
    """GET /api/desk-check/media?path=<path> about the folder the API serves: (status, Content-Type, the bytes)."""
    url = with_folder("/api/desk-check/media?path=" + urllib.parse.quote(path, safe=""), api.test_folder)
    headers = {"Authorization": f"Bearer {api.token}"} if token else {}
    req = urllib.request.Request(api.address().url + url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.headers.get("Content-Type"), r.read()
    except urllib.error.HTTPError as e:
        with e:
            return e.code, e.headers.get("Content-Type"), e.read()


class TheClaimsMediaRoute(ServedOnFakes, unittest.TestCase):
    """GET /api/desk-check/media: a picture or video the folder's desk-check.md names,
    and nothing else (docs/desk-check-format.md). Everything refused is 404."""

    CLAIMS = ("Branch: feature\nCommit: c0ffee1\n\n"
              "## Login works\nResult: VERIFIED\nThumbnail: /runs/login.png\n\n"
              "- PASS: the e2e login flow, [video](/runs/login.webm)\n")

    def serve_media(self, media, claims=None):
        self.serve(code=FakeCode({"app.py": "x = 1\n"}, claims=claims or self.CLAIMS, media=media))

    def media(self, path, token=True):
        return ask_media(self.api, path, token)

    def test_it_serves_a_thumbnail_claims_md_names_with_its_type(self):
        self.serve_media({"/runs/login.png": PNG})

        self.assertEqual(self.media("/runs/login.png"), (200, "image/png", PNG))

    def test_it_serves_a_video_a_proof_links_to(self):
        webm = b"\x1a\x45\xdf\xa3" + b"video"
        self.serve_media({"/runs/login.webm": webm})

        self.assertEqual(self.media("/runs/login.webm"), (200, "video/webm", webm))

    def test_a_path_that_only_resembles_a_named_one_is_not_found(self):
        # Each is a real file: only the name desk-check.md writes is served
        tricks = ("/runs/../runs/login.png", "/runs/./login.png", "/runs//login.png", "runs/login.png",
                  "/runs/login.png/", " /runs/login.png", "/runs/login.png ", "/RUNS/login.png", "/runs/login.PNG",
                  "/runs/login.png%00", "/runs/login", "/runs/other.png", "", "/etc/passwd")
        self.serve_media({path: PNG for path in tricks})

        for path in tricks:
            with self.subTest(path=path):
                self.assertEqual(self.media(path)[0], 404)

    def test_a_named_file_of_another_type_is_not_found(self):
        named = ("/runs/report.html", "/runs/log.txt", "/runs/login.svg", "/runs/login.jpeg", "/runs/login",
                 "/runs/.png", "/home/me/.ssh/id_rsa", "/runs/login.png.txt")
        claims = ("Branch: feature\nCommit: c0ffee1\nReport: /runs/report.html\n\n## Login works\nResult: VERIFIED\n"
                  + "".join(f"- PASS: [proof]({path})\n" for path in named))
        self.serve_media({path: PNG for path in named}, claims)

        for path in named:
            with self.subTest(path=path):
                self.assertEqual(self.media(path)[0], 404)

    def test_a_named_path_through_a_parent_folder_is_not_found(self):
        named = ("/runs/../etc/login.png", "../login.png", "runs/../../login.png")
        claims = ("Branch: feature\nCommit: c0ffee1\n\n## Login works\nResult: VERIFIED\n"
                  + "".join(f"- PASS: [proof]({path})\n" for path in named))
        self.serve_media({path: PNG for path in named}, claims)

        for path in named:
            with self.subTest(path=path):
                self.assertEqual(self.media(path)[0], 404)

    def test_a_named_file_that_is_not_there_is_not_found(self):
        self.serve_media({})

        self.assertEqual(self.media("/runs/login.png"), (404, "application/json", b'{"error": "not found"}'))

    def test_a_named_file_whose_bytes_are_not_its_type_is_not_found(self):
        # A file that changed type: login.png rewritten as text, or as a video
        for content in (b"-----BEGIN PRIVATE KEY-----\n", b"", b"\x1a\x45\xdf\xa3video", b"<svg onload=alert(1)>"):
            with self.subTest(content=content):
                self.serve_media({"/runs/login.png": content})

                self.assertEqual(self.media("/runs/login.png")[0], 404)

    def test_each_type_is_known_by_its_first_bytes(self):
        files = {"/runs/a.png": PNG, "/runs/b.jpg": b"\xff\xd8\xffjpeg", "/runs/c.gif": b"GIF89agif",
                 "/runs/d.gif": b"GIF87agif", "/runs/e.webm": b"\x1a\x45\xdf\xa3webm",
                 "/runs/f.mp4": b"\x00\x00\x00\x18ftypmp42"}
        claims = ("Branch: feature\nCommit: c0ffee1\n\n## Login works\nResult: VERIFIED\n"
                  + "".join(f"- PASS: [proof]({path})\n" for path in files))
        self.serve_media(files, claims)

        self.assertEqual([self.media(path)[:2] for path in files],
                         [(200, "image/png"), (200, "image/jpeg"), (200, "image/gif"), (200, "image/gif"),
                          (200, "video/webm"), (200, "video/mp4")])

    def test_it_needs_the_token(self):
        self.serve_media({"/runs/login.png": PNG})

        self.assertEqual(self.media("/runs/login.png", token=False)[0], 401)

    def test_media_is_never_cached_sniffed_or_run(self):
        self.serve_media({"/runs/login.png": PNG})
        url = with_folder("/api/desk-check/media?path=/runs/login.png", self.api.test_folder)
        req = urllib.request.Request(self.api.address().url + url, headers={"Authorization": f"Bearer {self.api.token}"})

        with urllib.request.urlopen(req, timeout=10) as r:
            headers = {k: r.headers[k] for k in ("Cache-Control", "X-Content-Type-Options", "Content-Security-Policy")}

        self.assertEqual(headers, {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                   "Content-Security-Policy": "default-src 'none'; sandbox"})

    def test_with_no_claims_md_or_one_out_of_shape_nothing_is_found(self):
        code = FakeCode({"app.py": "x = 1\n"}, media={"/runs/login.png": PNG})
        self.serve(code=code)
        self.assertEqual(self.media("/runs/login.png"), (404, "application/json", b'{"error": "not found"}'))

        code.claims = "Thumbnail: /runs/login.png\n## Login works\nThumbnail: /runs/login.png\n"  # no Branch:

        self.assertEqual(self.media("/runs/login.png")[0], 404)


class TheAgentRoutes(ServedOnFakes, unittest.TestCase):
    """GET and PUT /api/agent: who replies in this review, and the reviewer's
    choice of another agent from the machine's list."""

    def test_it_names_the_agent_where_it_comes_from_and_the_list(self):
        self.serve()

        self.assertEqual(self.ask("GET", "/api/agent"),
                         (200, {"agent": "personal", "source": "machine", "names": ["personal", "work"]}))
        self.repository_agent = "work"
        self.assertEqual(self.ask("GET", "/api/agent"),
                         (200, {"agent": "work", "source": "repository", "names": ["personal", "work"]}))

    def test_a_reviewer_chooses_an_agent_for_the_review_and_clears_the_choice(self):
        self.serve()
        self.repository_agent = "work"

        self.assertEqual(self.ask("PUT", "/api/agent", {"agent": "personal"}),
                         (200, {"agent": "personal", "source": "review", "names": ["personal", "work"]}))
        self.assertEqual(self.ask("GET", "/api/agent")[1]["source"], "review")
        self.assertEqual(self.review.read_agent_override(), "personal")

        for clear in (None, ""):
            self.ask("PUT", "/api/agent", {"agent": "personal"})
            self.assertEqual(self.ask("PUT", "/api/agent", {"agent": clear}),
                             (200, {"agent": "work", "source": "repository", "names": ["personal", "work"]}))
            self.assertEqual(self.review.read_agent_override(), "")

    def test_a_name_that_is_not_on_the_list_is_400_naming_the_list_and_changes_nothing(self):
        self.serve()
        self.ask("PUT", "/api/agent", {"agent": "work"})

        status, answer = self.ask("PUT", "/api/agent", {"agent": "wrok"})

        self.assertEqual(status, 400)
        self.assertIn("no agent 'wrok'", answer["error"])
        self.assertIn("personal, work", answer["error"])
        self.assertEqual(self.review.read_agent_override(), "work")

    def test_only_a_reviewer_chooses_it(self):
        self.serve()

        for author in ("agent", "difftate"):
            with self.subTest(author=author):
                self.assertEqual(self.ask("PUT", "/api/agent", {"agent": "work", "author": author})[0], 403)
        self.assertEqual(self.review.read_agent_override(), "")

    def test_a_request_that_names_no_agent_is_400(self):
        self.serve()

        for payload in (None, {}, {"agent": 1}, {"agent": ["work"]}):
            with self.subTest(payload=payload):
                self.assertEqual(self.ask("PUT", "/api/agent", payload)[0], 400)

    def test_it_needs_the_token(self):
        self.serve()

        self.assertEqual(self.ask("GET", "/api/agent", token=False)[0], 401)
        self.assertEqual(self.ask("PUT", "/api/agent", {"agent": "work"}, token=False)[0], 401)


class TheModeRoutes(ServedOnFakes, unittest.TestCase):
    """GET and PUT /api/mode and POST /api/submit: the review mode, held
    threads, and the reviewer's submit."""

    def a_thread(self, body="Is this ready?"):
        return self.ask("POST", "/api/threads", {"body": body})[1]["id"]

    def state(self, tid):
        return next(t for t in self.ask("GET", "/api/threads")[1] if t["id"] == tid)["state"]

    def test_a_new_review_is_live_with_nothing_held(self):
        self.serve()

        self.assertEqual(self.ask("GET", "/api/mode"), (200, {"mode": "live", "held": []}))
        answer = self.ask("GET", "/api/review")[1]
        self.assertEqual((answer["mode"], answer["held"]), ("live", []))

    def test_the_review_names_the_folder_the_watcher_runs_in_so_a_viewer_can_export_it(self):
        self.serve()

        folder = self.ask("GET", "/api/review")[1]["folder"]
        status, text = self.ask("GET", f"/api/export?reply_folder={urllib.parse.quote(folder)}")
        self.assertEqual(status, 200)
        self.assertIn(f"dt-reply --folder {folder}", text)

    def test_in_a_batched_review_a_comment_is_held_and_the_review_says_which(self):
        self.serve()

        self.assertEqual(self.ask("PUT", "/api/mode", {"mode": "batched"}),
                         (200, {"mode": "batched", "held": [], "submitted": []}))
        tid = self.a_thread()

        self.assertEqual(self.state(tid), "held")
        self.assertEqual(self.ask("GET", "/api/mode"), (200, {"mode": "batched", "held": [tid]}))
        self.assertEqual(self.ask("GET", "/api/review")[1]["held"], [tid])

    def test_a_thread_and_its_comments_say_which_are_held(self):
        self.serve()
        tid = self.a_thread("Q1")
        self.ask("PUT", "/api/mode", {"mode": "batched"})

        def held():
            [thread] = self.ask("GET", "/api/threads")[1]
            return thread["held"], [c["held"] for c in thread["comments"]]
        self.assertEqual(held(), (True, [True]))
        self.ask("POST", "/api/submit", {})
        self.ask("POST", f"/api/threads/{tid}/comments", {"body": "Q2"})
        self.assertEqual(held(), (True, [False, True]))
        opened = self.ask("POST", "/api/threads", {"body": "And this?"})[1]
        self.assertEqual((opened["held"], opened["comments"][0]["held"]), (True, True))

    def test_submit_names_the_threads_it_sent_and_they_wait_for_a_run(self):
        self.serve()
        self.ask("PUT", "/api/mode", {"mode": "batched"})
        tid = self.a_thread()

        self.assertEqual(self.ask("POST", "/api/submit", {}),
                         (200, {"mode": "batched", "held": [], "submitted": [tid]}))
        self.assertEqual(self.state(tid), "waiting")

    def test_submit_with_a_thread_sends_that_one_and_the_others_stay_held(self):
        self.serve()
        self.ask("PUT", "/api/mode", {"mode": "batched"})
        first, second = self.a_thread(), self.a_thread("And this?")

        self.assertEqual(self.ask("POST", "/api/submit", {"thread": second}),
                         (200, {"mode": "batched", "held": [first], "submitted": [second]}))
        self.assertEqual((self.state(first), self.state(second)), ("held", "waiting"))

    def test_submit_with_a_thread_that_cant_be_submitted_is_refused_and_sends_none(self):
        self.serve()
        waiting = self.a_thread()
        self.assertEqual(self.ask("POST", "/api/submit", {"thread": waiting})[0], 409, "a live review holds none")
        self.ask("PUT", "/api/mode", {"mode": "batched"})
        self.ask("POST", "/api/submit", {"thread": waiting})
        held = self.a_thread("And this?")

        self.assertEqual(self.ask("POST", "/api/submit", {"thread": waiting}), (409, {
            "error": f"thread {waiting[:8]} is not held (it is waiting): only a held thread can be submitted"}))
        for thread, refused in (("no-such-thread", 404), ("", 400), (None, 400), (5, 400), ([held], 400)):
            with self.subTest(thread=thread):
                status, answer = self.ask("POST", "/api/submit", {"thread": thread})
                self.assertEqual((status, set(answer)), (refused, {"error"}))
        self.assertEqual(self.ask("POST", "/api/submit", {"thread": held, "author": "agent"})[0], 403)
        self.assertEqual(self.ask("GET", "/api/mode")[1]["held"], [held])

    def test_submit_with_nothing_held_says_it_sent_none(self):
        self.serve()
        self.ask("PUT", "/api/mode", {"mode": "batched"})

        self.assertEqual(self.ask("POST", "/api/submit"), (200, {"mode": "batched", "held": [], "submitted": []}))

    def test_changing_to_live_submits_the_held_threads(self):
        self.serve()
        self.ask("PUT", "/api/mode", {"mode": "batched"})
        tid = self.a_thread()

        self.assertEqual(self.ask("PUT", "/api/mode", {"mode": "live", "author": "reviewer"}),
                         (200, {"mode": "live", "held": [], "submitted": [tid]}))
        self.assertEqual(self.state(tid), "waiting")

    def test_only_a_reviewer_changes_the_mode_or_submits(self):
        self.serve()
        self.ask("PUT", "/api/mode", {"mode": "batched"})
        self.a_thread()

        for author in ("agent", "difftate"):
            with self.subTest(author=author):
                for method, path, payload in (("PUT", "/api/mode", {"mode": "live", "author": author}),
                                              ("POST", "/api/submit", {"author": author})):
                    status, answer = self.ask(method, path, payload)
                    self.assertEqual((status, set(answer)), (403, {"error"}), path)
        self.assertEqual(self.ask("GET", "/api/mode")[1]["mode"], "batched")
        self.assertEqual(len(self.ask("GET", "/api/mode")[1]["held"]), 1)

    def test_a_request_that_names_no_mode_is_400(self):
        self.serve()

        for payload in (None, {}, {"mode": "pending"}, {"mode": 1}, ["batched"]):
            with self.subTest(payload=payload):
                status, answer = self.ask("PUT", "/api/mode", payload)
                self.assertEqual((status, set(answer)), (400, {"error"}))
        self.assertEqual(self.ask("GET", "/api/mode")[1]["mode"], "live")

    def test_a_change_the_store_cannot_keep_is_502(self):
        self.serve(store=StoreThatCannotWrite())

        status, answer = self.ask("PUT", "/api/mode", {"mode": "batched"})

        self.assertEqual((status, answer), (502, {"error": "could not write the review"}))


class TheReviewerName(ServedOnFakes, unittest.TestCase):
    """The reviewer name the review API takes ("reviewer"), and gives back on
    each comment ("by") and on a thread's last status change ("statusBy")."""

    def serve(self, default_reviewer=lambda root: "Ada"):
        super().serve(default_reviewer=default_reviewer)

    def thread(self, tid):
        return next(t for t in self.ask("GET", "/api/threads")[1] if t["id"] == tid)

    def test_two_reviewers_comment_on_one_thread_and_the_one_who_resolves_it_is_named(self):
        self.serve()
        tid = self.ask("POST", "/api/threads", {"body": "Is this ready?", "reviewer": "security-bot"})[1]["id"]
        status, comment = self.ask("POST", f"/api/threads/{tid}/comments", {"body": "Tests?", "reviewer": "docs-bot"})
        self.assertEqual((status, comment["by"]), (200, "docs-bot"))

        status, answer = self.ask("PATCH", f"/api/threads/{tid}/status", {"status": "resolved", "reviewer": "docs-bot"})

        self.assertEqual((status, answer), (200, {"id": tid, "status": "resolved", "statusBy": "docs-bot"}))
        thread = self.thread(tid)
        self.assertEqual([(c["author"], c["by"], c["body"]) for c in thread["comments"]],
                         [("reviewer", "security-bot", "Is this ready?"), ("reviewer", "docs-bot", "Tests?")])
        self.assertEqual(thread["statusBy"], "docs-bot")

    def test_without_a_name_the_reviewer_is_the_default_reviewer(self):
        self.serve(default_reviewer=lambda root: "Ada")
        tid = self.ask("POST", "/api/threads", {"body": "Is this ready?"})[1]["id"]
        self.ask("POST", f"/api/threads/{tid}/comments", {"body": "Tests?"})
        self.ask("PATCH", f"/api/threads/{tid}/status", {"status": "dismissed"})

        thread = self.thread(tid)

        self.assertEqual([c["by"] for c in thread["comments"]], ["Ada", "Ada"])
        self.assertEqual(thread["statusBy"], "Ada")

    def test_with_no_name_and_no_default_a_comment_has_none(self):
        self.serve(default_reviewer=lambda root: None)
        tid = self.ask("POST", "/api/threads", {"body": "Is this ready?"})[1]["id"]

        thread = self.thread(tid)

        self.assertEqual(([c["by"] for c in thread["comments"]], thread["statusBy"]), ([None], None))

    def test_a_thread_written_before_reviewer_names_shows_no_name(self):
        self.serve()
        tid = self.review.open_thread("reviewer", "Written before names").thread.id
        self.review.add_comment("agent", tid, "reply", "It is ready.")

        thread = self.thread(tid)

        self.assertEqual([c["by"] for c in thread["comments"]], [None, None])
        self.assertIsNone(thread["statusBy"])

    def test_a_reply_or_note_has_no_reviewer_name_and_gets_none_by_default(self):
        self.serve()
        tid = self.ask("POST", "/api/threads", {"body": "Is this ready?"})[1]["id"]

        self.assertEqual(self.ask("POST", f"/api/threads/{tid}/comments", {"kind": "reply", "body": "Yes."})[1]["by"],
                         None)
        status, answer = self.ask("POST", f"/api/threads/{tid}/comments",
                                  {"kind": "reply", "body": "Yes.", "reviewer": "security-bot"})
        self.assertEqual((status, set(answer)), (403, {"error"}))

    def test_a_name_that_is_not_one_line_of_text_is_400(self):
        self.serve()
        tid = self.ask("POST", "/api/threads", {"body": "Is this ready?"})[1]["id"]

        for name in ("", "  ", 7, None, "two\nlines", "x" * 101):
            with self.subTest(name=name):
                for method, path, payload in (("POST", "/api/threads", {"body": "Hi"}),
                                              ("POST", f"/api/threads/{tid}/comments", {"body": "Hi"}),
                                              ("PATCH", f"/api/threads/{tid}/status", {"status": "resolved"})):
                    status, answer = self.ask(method, path, dict(payload, reviewer=name))
                    self.assertEqual((status, set(answer)), (400, {"error"}), path)
        self.assertEqual(len(self.thread(tid)["comments"]), 1)

    def test_a_name_is_kept_without_the_spaces_around_it(self):
        self.serve()

        thread = self.ask("POST", "/api/threads", {"body": "Is this ready?", "reviewer": "  security-bot "})[1]

        self.assertEqual(thread["comments"][0]["by"], "security-bot")


class TheAgentName(ServedOnFakes, unittest.TestCase):
    """The agent name a reply takes ("by"), given back on the reply as "by",
    with "via": "session": a reply through the review API comes from an agent
    session (a run has no review API, ADR 0006)."""

    def serve(self):
        super().serve(default_reviewer=lambda root: "Ada")

    def thread(self, tid):
        return next(t for t in self.ask("GET", "/api/threads")[1] if t["id"] == tid)

    def test_a_named_reply_keeps_its_agent_name_and_says_it_came_from_a_session(self):
        self.serve()
        tid = self.ask("POST", "/api/threads", {"body": "Is this ready?"})[1]["id"]

        status, reply = self.ask("POST", f"/api/threads/{tid}/comments",
                                 {"kind": "reply", "body": "Yes.", "by": "  security-pass "})

        self.assertEqual((status, reply["author"], reply["by"], reply["via"]), (200, "agent", "security-pass", "session"))
        self.assertEqual([(c["author"], c["by"], c["via"]) for c in self.thread(tid)["comments"]],
                         [("reviewer", "Ada", None), ("agent", "security-pass", "session")])

    def test_a_reply_with_no_name_has_none_and_still_says_it_came_from_a_session(self):
        self.serve()
        tid = self.ask("POST", "/api/threads", {"body": "Is this ready?"})[1]["id"]

        reply = self.ask("POST", f"/api/threads/{tid}/comments", {"kind": "reply", "body": "Yes."})[1]

        self.assertEqual((reply["by"], reply["via"]), (None, "session"))

    def test_an_agent_name_that_is_not_one_line_of_text_is_400(self):
        self.serve()
        tid = self.ask("POST", "/api/threads", {"body": "Is this ready?"})[1]["id"]

        for name in ("", "  ", 7, None, "two\nlines", "x" * 101):
            with self.subTest(name=name):
                status, answer = self.ask("POST", f"/api/threads/{tid}/comments",
                                          {"kind": "reply", "body": "Yes.", "by": name})
                self.assertEqual((status, set(answer)), (400, {"error"}))
        self.assertEqual(len(self.thread(tid)["comments"]), 1)

    def test_a_reviewers_comment_takes_its_name_as_reviewer_and_ignores_by_as_it_always_did(self):
        self.serve()
        tid = self.ask("POST", "/api/threads", {"body": "Is this ready?"})[1]["id"]

        status, answer = self.ask("POST", f"/api/threads/{tid}/comments", {"body": "Tests?", "by": "docs-bot"})

        self.assertEqual((status, answer["by"], answer["via"]), (200, "Ada", None))


class StoreThatCannotWrite(MemoryStore):
    """A store on a full disk: it keeps nothing."""

    def append(self, events):
        raise CouldNotRead("could not write the review")


class SlowStore(MemoryStore):
    """A store that takes its time to load, as a big events file does: two
    requests at once would both load before either appends."""

    def load(self):
        events = super().load()
        time.sleep(0.02)
        return events


MARKED_PNG = png(8, 8)


class TheMarkedPictureRoute(ServedOnFakes, unittest.TestCase):
    """GET /api/threads/<id>/picture: a thread's marked picture, kept by
    difftate, served like a claim's media."""

    CLAIMS = "Branch: feature\nCommit: c0ffee1\n\n## Login works\nResult: VERIFIED\nThumbnail: /runs/login.png\n"
    MARKED = {"commit": "c0ffee1", "title": "Login works", "source": "", "result": "VERIFIED", "proof": None,
              "media": {"path": "/runs/login.png"}, "box": {"x": 1, "y": 2, "w": 3, "h": 4}}

    def setUp(self):
        self.serve(code=FakeCode({"app.py": "x = 1\n"}, claims=self.CLAIMS), pictures=FakePictures())
        self.thread = self.ask("POST", "/api/threads", {"anchor": None, "acAnchor": self.MARKED, "body": "Here?",
                                                        "picture": base64.b64encode(MARKED_PNG).decode()})[1]

    def picture(self, thread_id, token=True):
        url = with_folder(f"/api/threads/{thread_id}/picture", self.api.test_folder)
        headers = {"Authorization": f"Bearer {self.api.token}"} if token else {}
        req = urllib.request.Request(self.api.address().url + url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, {k: r.headers[k] for k in ("Content-Type", "Cache-Control", "X-Content-Type-Options",
                                                             "Content-Security-Policy")}, r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, None, e.read()

    def test_it_is_the_png_the_viewer_sent_never_cached_sniffed_or_run(self):
        self.assertEqual(self.picture(self.thread["id"]),
                         (200, {"Content-Type": "image/png", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                "Content-Security-Policy": "default-src 'none'; sandbox"}, MARKED_PNG))

    def test_it_needs_the_token(self):
        self.assertEqual(self.picture(self.thread["id"], token=False)[0], 401)

    def test_a_thread_with_no_picture_has_none(self):
        general = self.ask("POST", "/api/threads", {"anchor": None, "body": "Hi"})[1]

        self.assertEqual(self.picture(general["id"])[0], 404)

    def test_a_share_leaves_a_desk_check_thread_out_and_says_so(self):
        general = self.ask("POST", "/api/threads", {"anchor": None, "body": "Hi"})[1]

        answer = self.ask("GET", "/api/share")[1]

        self.assertEqual([t["id"] for t in answer["shared"]["threads"]], [general["id"]])
        self.assertEqual(answer["leftOut"], {"resolved": 0, "dismissed": 0, "deskCheck": 1, "replies": 0, "notes": 0})

    def test_an_import_adds_nothing_to_a_desk_check_thread(self):
        """It is never shared, so a file that has its id as a general thread's isn't as share writes it."""
        self.ask("PUT", "/api/mode", {"mode": "batched"})
        comment = {"id": "00000002-0000-4000-8000-000000000000", "body": "Do this", "time": "2026-11-07T10:00:00.000Z",
                   "reviewer": "Ann"}

        status, answer = self.ask("POST", "/api/import", {"shared": {"version": 1, "branch": "feature", "threads": [
            {"id": self.thread["id"], "anchor": None, "comments": [comment]}]}})

        self.assertEqual((status, "not the same thread" in answer["error"]), (409, True), answer)

    def test_a_picture_over_5_mb_is_refused(self):
        big = base64.b64encode(MARKED_PNG + b"x" * (5 * 1024 * 1024)).decode()

        status, answer = self.ask("POST", "/api/threads", {"anchor": None, "acAnchor": self.MARKED, "body": "Big",
                                                            "picture": big})

        self.assertEqual((status, answer), (403, {"error": "a marked picture is at most 5 MB"}))

    def test_a_body_too_large_for_any_picture_is_refused_before_it_is_read(self):
        address = self.api.address()
        conn = http.client.HTTPConnection(urllib.parse.urlsplit(address.url).netloc, timeout=10)
        self.addCleanup(conn.close)
        conn.putrequest("POST", with_folder("/api/threads", self.api.test_folder))
        for name, value in (("Authorization", f"Bearer {self.api.token}"), ("Content-Type", "application/json"),
                            ("Content-Length", str(8 * 1024 * 1024 + 1))):
            conn.putheader(name, value)
        conn.endheaders()  # and no body: it is refused on its length alone

        self.assertEqual(conn.getresponse().status, 413)


class TheImportRoute(ServedOnFakes, unittest.TestCase):
    """POST /api/import: a shared file comes from another person, so every
    field is checked, and a file with anything wrong adds nothing."""

    def serve(self, mode="batched", **kwargs):
        super().serve(**kwargs)
        self.ask("PUT", "/api/mode", {"mode": mode})

    def an_id(self, n):
        return f"{n:08x}-0000-4000-8000-000000000000"

    def a_comment(self, n, **changes):
        return {"id": self.an_id(n), "body": "Why?", "time": "2026-11-07T10:00:00.000Z", "reviewer": "Ann", **changes}

    def a_thread(self, n, anchor=None, **changes):
        return {"id": self.an_id(n), "anchor": anchor, "comments": [self.a_comment(n + 1)], **changes}

    def an_anchor(self, **changes):
        return {"file": "app.py", "side": "new", "startLine": 1, "endLine": 1, "code": "x = 1",
                "snapshot": "0" * 40, "view": "", **changes}

    def a_file(self, *threads, **changes):
        return {"version": 1, "branch": "feature", "threads": list(threads), **changes}

    def post(self, shared, **payload):
        return self.ask("POST", "/api/import", {"shared": shared, **payload})

    def assert_refused(self, shared, says, status=400):
        got, answer = self.post(shared)
        self.assertEqual(got, status, answer)
        self.assertRegex(answer["error"], says)
        self.assertEqual(self.ask("GET", "/api/threads"), (200, []))

    def test_it_adds_the_threads_held_and_answers_what_it_added(self):
        self.serve()

        answer = self.post(self.a_file(self.a_thread(1, self.an_anchor()), self.a_thread(3, self.an_anchor(file="b.py")),
                                       self.a_thread(5)))

        self.assertEqual(answer, (200, {"threads": 3, "comments": 3, "reviewers": ["Ann (imported)"], "closed": 0,
                                        "outdated": 1}))
        self.assertEqual([(t["id"], t["state"], t["outdated"], t["comments"][0]["by"])
                          for t in self.ask("GET", "/api/threads")[1]],
                         [(self.an_id(1), "held", False, "Ann (imported)"), (self.an_id(3), "held", True, "Ann (imported)"),
                          (self.an_id(5), "held", False, "Ann (imported)")])

    def test_what_share_gives_can_be_imported_as_it_is(self):
        self.serve()
        self.ask("POST", "/api/threads", {"body": "Mine"})
        shared = self.ask("GET", "/api/share")[1]["shared"]
        self.assertEqual(self.post(shared)[1]["comments"], 0, "the review has them all")

        self.serve()

        self.assertEqual(self.post(shared)[1]["comments"], 1)

    def shared_and_imported(self, *threads, name=None):
        """<threads>, each opened through the API, then shared and imported into another review:
        that review's threads."""
        self.serve(default_reviewer=lambda root: name)
        for given in threads:
            self.assertEqual(self.ask("POST", "/api/threads", given)[0], 200, given)
        status, answer = self.ask("GET", "/api/share")
        self.assertEqual(status, 200, answer)
        self.serve()
        status, imported = self.post(answer["shared"])
        self.assertEqual((status, imported.get("threads")), (200, len(threads)), imported)
        return self.ask("GET", "/api/threads")[1]

    def test_text_the_api_takes_survives_a_share_and_an_import_as_written(self):
        bodies = ["a\0b", "a\tb\x1b[0m\x85\u2028\u202ec", "\0"]
        self.assertEqual([t["comments"][0]["body"] for t in self.shared_and_imported(*({"body": b} for b in bodies))], bodies)

        anchors = [{"file": file, "side": "new", "startLine": 1, "endLine": 1, "code": code}
                   for file, code in (("new.py", "x\0= 1"), ("a\tb.py", ""), ("a\nb\u2028.py", "y"), ("./a//b.py", "z"))]
        threads = self.shared_and_imported(*({"body": "Why?", "anchor": a} for a in anchors))
        self.assertEqual([(t["anchor"]["file"], t["anchor"]["code"]) for t in threads],
                         [(a["file"], a["code"]) for a in anchors])

    def test_a_name_the_api_takes_survives_as_one_line_that_shows_it_was_imported(self):
        for given, shown in (("Ann\tLee", "Ann Lee"), ("Ann\x0b\u2028Lee", "Ann Lee"), ("Ann\x01", "Ann"), ("\x01", ""),
                             ("a" * 100, "a" * 100)):
            [thread] = self.shared_and_imported({"body": "Why?", "reviewer": given})
            self.assertEqual(thread["comments"][0]["by"], f"{shown} (imported)".strip())

    def test_a_git_name_no_request_could_give_is_shortened_to_one_line(self):
        [thread] = self.shared_and_imported({"body": "Why?"}, name="Ann\n" + "a" * 300)
        name = thread["comments"][0]["by"]
        self.assertRegex(name, r"^Ann a{50,107} \(imported\)$")

    def test_share_refuses_what_an_import_would_and_says_which_thread(self):
        self.serve()
        self.ask("POST", "/api/threads", {"body": "Fine"})
        outside = self.ask("POST", "/api/threads", {"body": "Why?", "anchor": {
            "file": "../x.py", "side": "new", "startLine": 1, "endLine": 1}})[1]["id"]

        status, answer = self.ask("GET", "/api/share")

        self.assertEqual(status, 409)
        self.assertRegex(answer["error"], f"thread {outside[:8]}.*file is no path of a file in the repository")
        self.ask("PATCH", f"/api/threads/{outside}/status", {"status": "resolved"})
        self.assertEqual(self.ask("GET", "/api/share")[0], 200)

    def test_share_refuses_threads_too_large_for_an_import(self):
        self.serve()
        for _ in range(5):
            self.ask("POST", "/api/threads", {"body": "x" * 900_000})

        status, answer = self.ask("GET", "/api/share")

        self.assertEqual(status, 409)
        self.assertIn("at most 4 MiB", answer["error"])

    def test_a_newer_format_another_branch_and_a_live_review_are_refused_with_the_reason(self):
        self.serve()
        self.assert_refused({"version": 2, "whatever": True}, "newer difftate.*version 2.*reads version 1")
        self.assert_refused(self.a_file(self.a_thread(1), branch="other"), "'other'.*'feature'", 409)

        self.ask("PUT", "/api/mode", {"mode": "live"})
        self.assert_refused(self.a_file(self.a_thread(1)), "the review is live", 409)

    def test_only_a_reviewer_imports(self):
        self.serve()

        self.assertEqual(self.post(self.a_file(self.a_thread(1)), author="agent")[0], 403)

    def test_a_file_that_is_not_as_share_writes_it_is_refused_and_nothing_of_it_is_added(self):
        self.serve()
        comment, thread, anchor = self.a_comment, self.a_thread, self.an_anchor
        wrong = {
            "no object": [], "nothing": None, "no version": {"branch": "feature", "threads": []},
            "version true": self.a_file(version=True), "version 0": self.a_file(version=0),
            "version text": self.a_file(version="1"), "no branch": {"version": 1, "threads": []},
            "threads no list": self.a_file(threads={}), "no threads": {"version": 1, "branch": "feature"},
            "thread no object": self.a_file("t1"),
            **{f"thread id {i!r}": self.a_file(thread(1, id=i)) for i in (None, 5, "", "t1", "../../x", "A" * 36)},
            "no anchor key": self.a_file({k: v for k, v in thread(1).items() if k != "anchor"}),
            "anchor text": self.a_file(thread(1, "app.py:1")),
            **{f"file {f!r}": self.a_file(thread(1, anchor(file=f)))
               for f in (None, "", 5, "/etc/passwd", "../x", "a/../../x", ".git/config", "sub/.GIT/config", "a\0b")},
            **{f"side {v!r}": self.a_file(thread(1, anchor(side=v))) for v in (None, "both", ["new"])},
            **{f"lines {a!r}-{b!r}": self.a_file(thread(1, anchor(startLine=a, endLine=b)))
               for a, b in ((0, 1), (2, 1), (True, 1), ("1", 1), (1, None), (1.0, 1))},
            **{f"code {v!r}": self.a_file(thread(1, anchor(code=v))) for v in (5, ["x"], "\ud800")},
            **{f"snapshot {v!r}": self.a_file(thread(1, anchor(snapshot=v)))
               for v in (5, "", "HEAD:app.py", "--help", "0" * 40 + "\n", "0" * 39)},
            **{f"view {v!r}": self.a_file(thread(1, anchor(view=v))) for v in (None, 5, "a\0b")},
            **{f"comments {v!r}": self.a_file(thread(1, comments=v)) for v in (None, [], {}, ["x"])},
            **{f"comment id {v!r}": self.a_file(thread(1, comments=[comment(2, id=v)])) for v in (None, 5, "c1")},
            **{f"body {v!r}": self.a_file(thread(1, comments=[comment(2, body=v)]))
               for v in (None, 5, "", " \n", "\ud800")},
            **{f"time {v!r}": self.a_file(thread(1, comments=[comment(2, time=v)]))
               for v in (None, 5, "yesterday", "2026-13-07T10:00:00.000Z", "2026-11-07T10:00:00.000Z\n", "2026-11-07")},
            **{f"reviewer {v!r}": self.a_file(thread(1, comments=[comment(2, reviewer=v)]))
               for v in (5, "", " ", "\ud800")},
            "no reviewer key": self.a_file(thread(1, comments=[{k: v for k, v in comment(2).items() if k != "reviewer"}])),
        }
        for what, shared in wrong.items():
            with self.subTest(what):
                if isinstance(shared, dict) and isinstance(shared.get("threads"), list):
                    shared = dict(shared, threads=[self.a_thread(90), *shared["threads"]])
                self.assert_refused(shared, "not a shared file difftate can read: ")

        self.assertEqual(self.ask("POST", "/api/import", {})[0], 400)

    def test_the_reason_says_which_thread_and_comment_is_wrong(self):
        self.serve()
        bad = self.a_thread(3, comments=[self.a_comment(4), self.a_comment(5, body=7)])

        self.assert_refused(self.a_file(self.a_thread(1), bad), "thread 2, comment 2: body")

    def test_ids_that_clash_are_refused(self):
        self.serve()

        self.assert_refused(self.a_file(self.a_thread(1), self.a_thread(1)), "twice", 409)

    def test_a_name_cannot_hide_that_it_was_imported(self):
        """A right-to-left override would show the name's end somewhere else."""
        self.serve()

        self.post(self.a_file(self.a_thread(1, comments=[self.a_comment(2, reviewer="Ann\u202e (imported)\u202c")])))

        self.assertEqual(self.ask("GET", "/api/threads")[1][0]["comments"][0]["by"], "Ann (imported)")

    def test_a_view_that_is_none_here_is_read_as_all_changes(self):
        self.serve()

        self.post(self.a_file(self.a_thread(1, self.an_anchor(view="HEAD~3")), self.a_thread(3, self.an_anchor(view="HEAD"))))

        self.assertEqual([(t["anchor"]["view"], t["outdated"]) for t in self.ask("GET", "/api/threads")[1]],
                         [("", False), ("HEAD", False)])

    def test_a_file_larger_than_other_requests_is_imported_and_one_past_its_own_limit_is_refused_saying_so(self):
        self.serve()
        large = self.a_file(self.a_thread(1, comments=[self.a_comment(2, body="x" * (2 << 20))]))
        self.assertEqual(self.post(large)[1]["comments"], 1)

        status, answer = self.post(self.a_file(self.a_thread(3, comments=[self.a_comment(4, body="x" * (5 << 20))])))

        self.assertEqual((status, answer), (413, {"error": "request too large: at most 4 MiB"}))
        self.assertEqual(self.ask("POST", "/api/submit", {"thread": "x" * (2 << 20)}),
                         (413, {"error": "request too large: at most 1 MiB"}))

    def test_json_nested_too_deep_is_bad_json(self):
        self.serve()

        self.assertEqual(self.ask("POST", "/api/import", body=b"[" * 200_000), (400, {"error": "bad JSON"}))


if __name__ == "__main__":
    unittest.main()
