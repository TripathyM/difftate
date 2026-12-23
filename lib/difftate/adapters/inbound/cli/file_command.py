"""What `difftate share <file>` and `difftate import <file>` have in common:
one file as the only argument, and the review of the checked-out folder the
command runs in, asked of the one watcher."""
import os

from .difftate import NOT_RUNNING
from .options import Exit


def run_file_command(command, argv, wiring, env, usage, needs, in_a_run):
    """Run <command>(path, root, wiring) on the file that <argv> names, for the
    checked-out folder <root>; the exit code. <needs> and <in_a_run> say what
    is wrong with no file (or two), and inside a run, where it is refused.
    <env> None: the process's own."""
    try:
        if argv[:1] in (["--help"], ["-h"]):
            raise Exit(0, usage)
        flags = [a for a in argv if a.startswith("-")]
        if flags:
            raise Exit(1, f"Unknown flag: {flags[0]}\n{usage}")
        if len(argv) != 1 or not argv[0]:
            raise Exit(1, f"Error: {needs}\n{usage}")
        if (os.environ if env is None else env).get("DT_RUN_DIR"):
            raise Exit(1, f"Error: {in_a_run}")
        cwd = os.getcwd()
        found = wiring.difftate_folder(cwd)
        if found is None:
            raise Exit(1, f"Error: {cwd} is not a checked-out folder of a git repository")
        if not wiring.running_watcher(wiring.difftate_home):
            raise Exit(1, NOT_RUNNING)
        return command(argv[0], found.root, wiring)
    except Exit as e:
        if e.message:
            print(e.message)
        return e.code
