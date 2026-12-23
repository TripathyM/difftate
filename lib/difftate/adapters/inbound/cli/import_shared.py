"""`difftate import <file>`: add another reviewer's shared file to the review
of the checked-out folder the command runs in (GLOSSARY.md, Import; ADR 0013).

The command only reads the file: the one watcher checks it and adds it, so the
store keeps one writer (ADR 0006), and a refused file adds nothing.

Inside a run (DT_RUN_DIR is set) it is refused: only a reviewer imports.
"""
import json
import os

from .difftate import ask, said, with_folder
from .options import Exit
from .share import count

# A large file's threads are each placed with git: longer than any other request takes
IMPORT_S = 300
USAGE = """Usage:
  difftate import <file>

Adds the threads and comments of <file>, which another reviewer of the same branch wrote with
`difftate share`, to the review of the folder you run it in. Only what the review doesn't have
yet is added, so you can import a newer file from them later. Each reviewer name ends with
"(imported)": it is what the file says, not proof of who wrote it.

The review must be batched: what is imported is held, and no run starts.
Read the imported comments before you submit: a submit sends them to your coding agent,
which edits files. One on a resolved or dismissed thread goes only when you open that thread
and submit it.

The watcher must be running (`difftate` in a terminal starts it)."""


def run_import(argv, wiring, env=None):
    """Run `difftate import` as <argv> says (wiring.Wiring); the exit code.
    <env> defaults to the process's own."""
    try:
        if argv[:1] in (["--help"], ["-h"]):
            raise Exit(0, USAGE)
        flags = [a for a in argv if a.startswith("-")]
        if flags:
            raise Exit(1, f"Unknown flag: {flags[0]}\n{USAGE}")
        if len(argv) != 1 or not argv[0]:
            raise Exit(1, f"Error: import needs one file to read\n{USAGE}")
        if (os.environ if env is None else env).get("DT_RUN_DIR"):
            raise Exit(1, "Error: a run can't import a shared file: only a reviewer does")
        return _import(argv[0], wiring)
    except Exit as e:
        if e.message:
            print(e.message)
        return e.code


def _import(path, wiring):
    cwd = os.getcwd()
    found = wiring.difftate_folder(cwd)
    if found is None:
        raise Exit(1, f"Error: {cwd} is not a checked-out folder of a git repository")
    if not wiring.running_watcher(wiring.difftate_home):
        raise Exit(1, "No difftate is running: run `difftate` in a terminal")
    status, answer = ask(wiring, "POST", with_folder("/api/import", found.root), {"shared": _read(path)},
                         timeout=IMPORT_S)
    if status != 200:
        raise Exit(1, f"Nothing was imported: {said(answer, status)}")
    if not answer["comments"]:
        print(f"Nothing to import: the review has every comment in {path} already")
        return 0
    threads = count(answer["threads"], "new thread") if answer["threads"] else "no new thread"
    print(f"Imported {count(answer['comments'], 'comment')} from {', '.join(answer['reviewers'])}: {threads}")
    print("All are held: read them before you submit. None goes to the coding agent until then.")
    if answer["closed"]:
        print(f"{count(answer['closed'], 'comment is', 'comments are')} on a resolved or dismissed thread, "
              "which stays so. To send it, open that thread, then submit it.")
    if answer["outdated"]:
        print("1 new thread is outdated: its code isn't in this checkout." if answer["outdated"] == 1 else
              f"{answer['outdated']} new threads are outdated: their code isn't in this checkout.")
    return 0


def _read(path):
    """The JSON in the file at <path>."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except OSError as e:
        raise Exit(1, f"Nothing was imported: could not read {path}: {e.strerror}")
    except (ValueError, RecursionError):  # not UTF-8, not JSON, or nested without end
        raise Exit(1, f"Nothing was imported: {path} is not a shared file: it is no JSON")
