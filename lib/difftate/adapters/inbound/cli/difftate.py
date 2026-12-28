"""`difftate`: opens the review of the folder it runs in, starting the watcher
for the machine when none runs, and ends. It is the only thing that starts the
watcher (ADR 0008): viewers and scripts only find the one that runs.

  difftate [<view>] [--base <branch>] [--open browser|nvim|both|none] [--review-path]
  difftate browser [<view>] [--base <branch>]
  difftate stop
  difftate restart
  difftate log

`difftate browser` is the same with --open browser: the review opens in the browser, at its link.
It adds the folder (the watcher serves a folder from the first request that
names it), shows the view when one is given, and opens the viewer itself (none
with --open none): the watcher never opens one. When no coding agent can reply (no agent list, or a
wrong one), it says why and opens the review all the same. --review-path also asks the watcher to
start the run that writes the review path; the review opens whatever comes of it. `difftate stop` stops the watcher through the review
API; a run in flight ends failed "(the watcher stopped)". `difftate restart` stops it
(if it runs) and starts it again: it serves again the folders it served.
"""
import os
import sys
import time
import urllib.parse

from ....core.changes.model import View
from ....core.review.model import NotFound
from . import one_watcher, viewers
from .options import USAGE, Exit, interval_of, parse

# How long `difftate stop` waits for the watcher to end its runs and exit
STOPPING_S = 30
# How often `difftate log` looks for new lines
LOG_POLL_S = 0.2
NOT_RUNNING = "No difftate is running: run `difftate` in a terminal"


def with_folder(path, folder, base=""):
    """<path> of the review API, naming <folder> (and <base>, when given)."""
    query = [("folder", folder)] + ([("base", base)] if base else [])
    return path + ("&" if "?" in path else "?") + urllib.parse.urlencode(query)


def said(answer, status):
    return (answer.get("error") if isinstance(answer, dict) else None) or status


def count(n, one, many=None):
    """<n> and its noun: "1 reply", "2 replies"."""
    return f"{n} {one if n == 1 else many or one + 's'}"


def ask(wiring, method, path, payload=None, **kwargs):
    """The review API's answer: (status, JSON); raises Exit when it can't be asked.
    <kwargs>: timeout, in seconds, when it may take longer than most."""
    try:
        return wiring.ask_running_watcher(wiring.difftate_home, method, path, payload, **kwargs)
    except (OSError, ValueError, KeyError) as e:
        raise Exit(1, f"Error: difftate is running, but it didn't answer ({e})")


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def run_difftate(argv, wiring):
    """Run `difftate` as <argv> says (wiring.Wiring); the exit code."""
    try:
        if argv[:1] == ["stop"]:
            if len(argv) > 1:
                raise Exit(1, f"Error: stop takes no argument\n{USAGE}")
            return _stop(wiring)
        if argv[:1] == ["restart"]:
            if len(argv) > 1:
                raise Exit(1, f"Error: restart takes no argument\n{USAGE}")
            return _restart(wiring)
        if argv[:1] == ["log"]:
            if len(argv) > 1:
                raise Exit(1, f"Error: log takes no argument\n{USAGE}")
            return _log(wiring)
        if argv[:1] == ["browser"]:
            # `difftate browser` is `difftate --open browser`: the last --open wins, so it opens the browser
            return _open([*argv[1:], "--open", viewers.BROWSER], wiring)
        return _open(argv, wiring)
    except Exit as e:
        if e.message:
            print(e.message)
        return e.code


def _open(argv, wiring):
    opts = parse(argv, viewers.where_to_open(wiring.viewers))
    found = wiring.difftate_folder(opts["cwd"])
    if found is None:
        raise Exit(1, f"Error: {opts['cwd']} is not a checked-out folder of a git repository")
    root = found.root
    pid = one_watcher.ensure(wiring.difftate_home, wiring.running_watcher, lambda: wiring.start_watcher(
        ["--interval", str(opts["interval"])]))
    # The first request that names the folder adds it (and switches to the base, when one is named)
    status, review = ask(wiring, "GET", with_folder("/api/review", root, opts["base"]))
    if status != 200:
        raise Exit(1, f"Error: {said(review, status)}")
    shown = {}
    if opts["view"]:
        status, shown = ask(wiring, "PUT", with_folder("/api/view", root), {"view": opts["view"]})
        if status != 200:
            raise Exit(1, f"Error: {said(shown, status)}")
    else:
        status, shown = ask(wiring, "GET", with_folder("/api/view", root))
    print(f"difftate is running (pid {pid}): the review of {review['branch']} against {review['base']} "
          f"in {root}, showing {View((shown or {}).get('view') or '').name}")
    url = ""
    if opts["open"] in (viewers.BROWSER, viewers.BOTH):  # only the browser needs a link
        # Each link opens the page once: the browser gets its own, so the printed one is still unspent
        url = _launch_link(wiring, root)
        printed = _launch_link(wiring, root)
        print(f"  → {printed}")
    said_of_path = _write_review_path(wiring, root) if opts["review_path"] else ""
    if said_of_path:
        print(f"Review path: {said_of_path}")
    try:
        wiring.agent_choice(root)
    except NotFound as e:  # the review opens all the same: reading and commenting need no coding agent
        if str(e) not in said_of_path:
            print(e)
    viewers.open_review(wiring.viewers, opts["open"], url, root)
    return 0


def _write_review_path(wiring, root):
    """Ask for the run that writes the review path of <root>'s review: what came of it, in words."""
    status, answer = ask(wiring, "POST", with_folder("/api/review-path", root))
    if status == 405:  # a watcher started before difftate was updated
        return "not written: the running difftate is an older one; run `difftate restart`, then ask again"
    if status != 200:
        return f"not written: {said(answer, status)}"
    run = answer["run"] or {}
    return {"started": f"{run.get('agent')} is writing it; the viewers show it when it is there",
            "writing": f"{run.get('agent')} is writing it already",
            "there": "it is there, and names no file without changes (remove review-path.md to have it written again)",
            "no-changes": "no changes to write one about"}.get(answer["outcome"], f"not written: {run.get('why')}")


def _launch_link(wiring, root):
    """A link to the browser page on <root>'s review, with a new single-use launch code."""
    status, launch = ask(wiring, "POST", with_folder("/api/launch", root))
    if status != 200:
        raise Exit(1, f"Error: {said(launch, status)}")
    return launch["url"]


def _log(wiring):
    """The watcher's log so far, then each new line, until Ctrl+C (the exit code 0)."""
    path = os.path.join(wiring.difftate_home, "log")
    if not os.path.exists(path):
        print("No log yet: difftate has not started the watcher")
        return 0
    try:
        with open(path, encoding="utf-8") as log:
            while True:
                text = log.read()
                if text:
                    sys.stdout.write(text)
                    sys.stdout.flush()
                else:
                    time.sleep(LOG_POLL_S)
    except KeyboardInterrupt:
        return 0


def _restart(wiring):
    """Stop the watcher if one runs, and start one: it serves again the folders
    the stopped one served."""
    stop_running(wiring, wiring.running_watcher(wiring.difftate_home))
    interval = opts_interval()
    pid = one_watcher.ensure(wiring.difftate_home, wiring.running_watcher,
                             lambda: wiring.start_watcher(["--interval", str(interval)]))
    print(f"difftate restarted (pid {pid})")
    return 0


def opts_interval():
    """The watcher's interval: $DT_INTERVAL, else the default."""
    return interval_of(os.environ.get("DT_INTERVAL") or "1")


def _stop(wiring):
    pid = wiring.running_watcher(wiring.difftate_home)
    if not pid:
        print("difftate is not running")
        return 0
    stop_running(wiring, pid)
    print(f"difftate stopped (pid {pid})")
    return 0


def stop_running(wiring, pid):
    """Ask the watcher <pid> (None: none runs) to stop, and wait until it has."""
    if not pid:
        return
    status, answer = ask(wiring, "POST", "/api/stop", {})
    if status != 200:
        raise Exit(1, f"Error: difftate refused to stop: {said(answer, status)}")
    deadline = time.time() + STOPPING_S
    while _alive(pid):
        if time.time() > deadline:
            raise Exit(1, f"Error: difftate (pid {pid}) didn't stop within {STOPPING_S}s")
        time.sleep(0.1)
