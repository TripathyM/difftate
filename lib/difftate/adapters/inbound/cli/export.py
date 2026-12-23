"""`dt-export`: print a review's export, from outside difftate.

  dt-export [--name <name>] [<folder>]

The export is the review's commit messages, every thread in full, which
threads need an answer, and how to reply (GLOSSARY.md, Export). It comes from
the review API of the one watcher, naming the checked-out folder the command
runs in, or <folder>: it is found in the difftate folder of the home, never
through the store, so the store keeps one writer (ADR 0006). Exporting changes
no thread.

With a <folder>, the export's reply command names it (dt-reply --folder), as
the session that reads it may run in another folder. Without one, the session
runs where the command did, and dt-reply finds the watcher from there. With a
<name>, the agent name (GLOSSARY.md), the reply command signs each reply with
it (dt-reply --by), so the session doesn't make up a name of its own.

Inside a run (DT_RUN_DIR is set) it is refused: an export shows every thread,
and difftate gives no run a held one (core/review/model.py, rule 7).
"""
import os
import sys
import urllib.parse

from .difftate import with_folder

NOT_RUNNING = "No difftate is running: run `difftate` in a terminal"

USAGE = """dt-export — Print the export of a review, for an agent session you start.

Usage:
  dt-export [--name <name>] [<folder>]

Prints the review's commit messages, every thread in full (open, resolved and
dismissed, with comments, replies, thread status and thread state), which
threads need an answer, and how to reply. It changes nothing.

The review is that of the checked-out folder you run it in, or of <folder>. The
watcher must be running (`difftate` in a terminal starts it).

Inside a difftate run (which sets DT_RUN_DIR) it is refused: an export shows held
threads too, and the run's prompt has the threads the run is given.

--name <name> names the session that reads it (`--name security-pass`): the
reply command it prints signs each reply with that agent name, and the viewers
show "agent security-pass". One line, at most 100 characters."""


def run_export(argv, wiring, env=None, out=sys.stdout, err=sys.stderr):
    """Print the export as `dt-export` says; the exit code. <wiring> is
    wiring.Wiring. <env> defaults to the process's own. The export goes to
    <out>, what went wrong to <err>."""
    if argv[:1] in (["-h"], ["--help"]):
        print(USAGE, file=out)
        return 0
    name = None
    if argv[:1] == ["--name"]:
        if len(argv) < 2:
            print(USAGE, file=err)
            return 2
        name, argv = argv[1], argv[2:]
    if len(argv) > 1:
        print(USAGE, file=err)
        return 2
    if (os.environ if env is None else env).get("DT_RUN_DIR"):
        print("dt-export: an export is not for a run: it shows held threads too. "
              "The run's prompt has the threads the run is given", file=err)
        return 1
    given = argv[0] if argv else None
    cwd = os.path.abspath(given) if given else os.getcwd()
    found = wiring.difftate_folder(cwd)
    if found is None:
        print(f"dt-export: {cwd} is not a git repository", file=err)
        return 1
    top = found.root
    pid = wiring.running_watcher(wiring.difftate_home)
    if not pid:
        print(NOT_RUNNING, file=err)
        return 1
    path = (with_folder("/api/export", top) + (f"&reply_folder={urllib.parse.quote(top)}" if given else "")
            + (f"&reply_name={urllib.parse.quote(name)}" if name is not None else ""))
    try:
        status, answer = wiring.ask_running_watcher(wiring.difftate_home, "GET", path)
    except (OSError, ValueError, KeyError) as e:
        print(f"dt-export: difftate is running (pid {pid}), but it didn't answer ({e})", file=err)
        return 1
    if status != 200 or not isinstance(answer, str):
        said = (answer or {}).get("error") if isinstance(answer, dict) else None
        print(f"dt-export: difftate could not export the review: {said or status}", file=err)
        return 1
    out.write(answer)
    return 0
