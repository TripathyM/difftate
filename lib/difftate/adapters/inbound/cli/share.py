"""`difftate share <file>`: write the review's open threads to a file for
another reviewer of the same branch (GLOSSARY.md, Share; ADR 0013).

What goes in it comes from the review API of the one watcher, naming the
checked-out folder the command runs in: never from the store, so the store
keeps one writer (ADR 0006). Sharing changes no thread, and nothing is written
unless the watcher answered.

Inside a run (DT_RUN_DIR is set) it is refused, as dt-export is: a shared file
has the held threads, and difftate gives no run a held one.
"""
import json
import os

from .difftate import ask, said, with_folder
from .options import Exit

USAGE = """Usage:
  difftate share <file>

Writes the open threads of the review of the folder you run it in to <file> (JSON), for
another reviewer of the same branch: the reviewers' comments with their reviewer names,
and the code they are on. Comments go in as written. Resolved and dismissed threads,
replies and notes are left out. It changes no thread, and it doesn't write over a file.

The watcher must be running (`difftate` in a terminal starts it)."""


def run_share(argv, wiring, env=None):
    """Run `difftate share` as <argv> says (wiring.Wiring); the exit code.
    <env> defaults to the process's own."""
    try:
        if argv[:1] in (["--help"], ["-h"]):
            raise Exit(0, USAGE)
        flags = [a for a in argv if a.startswith("-")]
        if flags:
            raise Exit(1, f"Unknown flag: {flags[0]}\n{USAGE}")
        if len(argv) != 1 or not argv[0]:
            raise Exit(1, f"Error: share needs one file to write\n{USAGE}")
        if (os.environ if env is None else env).get("DT_RUN_DIR"):
            raise Exit(1, "Error: a run can't share the review: the file would have its held threads too")
        return _share(argv[0], wiring)
    except Exit as e:
        if e.message:
            print(e.message)
        return e.code


def _share(path, wiring):
    cwd = os.getcwd()
    found = wiring.difftate_folder(cwd)
    if found is None:
        raise Exit(1, f"Error: {cwd} is not a checked-out folder of a git repository")
    if not wiring.running_watcher(wiring.difftate_home):
        raise Exit(1, "No difftate is running: run `difftate` in a terminal")
    status, answer = ask(wiring, "GET", with_folder("/api/share", found.root))
    if status != 200:
        raise Exit(1, f"Error: difftate could not share the review: {said(answer, status)}")
    shared, left_out = answer["shared"], answer["leftOut"]
    _write(path, json.dumps(shared, indent=2) + "\n")
    comments = sum(len(t["comments"]) for t in shared["threads"])
    print(f"Wrote {count(len(shared['threads']), 'open thread')} ({count(comments, 'comment')}) "
          f"of the review of {shared['branch']} to {path}")
    print(f"Left out: {count(left_out['resolved'], 'resolved thread')}, "
          f"{count(left_out['dismissed'], 'dismissed thread')}; in the open threads, "
          f"{count(left_out['replies'], 'reply', 'replies')} and {count(left_out['notes'], 'note')}")
    return 0


def _write(path, text):
    """<text> in a new file at <path>; no file is left when it can't be written in full."""
    try:
        f = open(path, "x", encoding="utf-8")
    except FileExistsError:
        raise Exit(1, f"Error: {path} is already there: give another name, or remove it first")
    except OSError as e:
        raise Exit(1, f"Error: could not write {path}: {e.strerror}")
    try:
        with f:
            f.write(text)
    except OSError as e:
        os.remove(path)
        raise Exit(1, f"Error: could not write {path}: {e.strerror}")


def count(n, one, many=None):
    return f"{n} {one if n == 1 else many or one + 's'}"
