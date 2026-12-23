"""`difftate import <file>`: add another reviewer's shared file to the review
of the checked-out folder the command runs in (GLOSSARY.md, Import; ADR 0013).

The command only reads the file: the one watcher checks it and adds it, so the
store keeps one writer (ADR 0006), and a refused file adds nothing.

Inside a run (DT_RUN_DIR is set) it is refused: only a reviewer imports.
"""
import json

from .difftate import ask, count, said, with_folder
from .file_command import run_file_command
from .options import Exit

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
    return run_file_command(_import, argv, wiring, env, USAGE, needs="import needs one file to read",
                            in_a_run="a run can't import a shared file: only a reviewer does")


def _import(path, root, wiring):
    status, answer = ask(wiring, "POST", with_folder("/api/import", root), {"shared": _read(path)},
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
