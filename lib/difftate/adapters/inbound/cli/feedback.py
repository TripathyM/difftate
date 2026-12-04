"""`difftate feedback`: where the reviewer's time went in the review of the
checked-out branch, beside the review path's estimates.

  difftate feedback [--json] [--cwd <path>]
  difftate feedback --week

It asks the running watcher (GET /api/feedback, naming the folder), so the
store keeps one writer (ADR 0006): with no watcher running, it says so. A
stop's minutes are its file's and its side files' together, the time its
estimate covers; its side files follow it, each with its own minutes.
"""
import json
import os

from .difftate import ask, said, with_folder
from .export import NOT_RUNNING
from .options import Exit

USAGE = """difftate feedback — Where your time went in this branch's review.

Usage:
  difftate feedback [--json] [--cwd <path>]

Prints each changed file's minutes (idle left out), with its depth and estimate from the review path,
the total against the path's estimate, and the idle time. The stops furthest over and under their
estimate are marked. A stop's minutes cover its side files, as its estimate does.

With --week, across your reviews of the last 7 days (any repository): how your read and skim stops'
time compares with their estimates, and the kinds of files (tests, config files, migrations, styles,
docs) you spent no time on and wrote no comment on. It reads the review history: no difftate need run.

Options:
  --json        Print the review API's answer (GET /api/feedback) as it is
  --week        Your habits across the last 7 days' reviews, from the review history
  --cwd <path>  A folder of the repository (default: the current directory)
  --help        Show this help

Without --week, difftate must be running (`difftate` in a terminal starts it)."""

# How --week names each kind of file (core/review/week.py, file_kind)
KIND_NAMES = {"tests": "tests", "config": "config files", "migrations": "migrations", "styles": "styles",
              "docs": "docs"}


def parse(argv):
    """The options in <argv>. Raises Exit for --help and for a wrong option."""
    opts = {"json": False, "week": False, "cwd": ""}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("--help", "-h"):
            raise Exit(0, USAGE)
        if arg in ("--json", "--week"):
            opts[arg[2:]] = True
            i += 1
        elif arg == "--cwd" and i + 1 < len(argv):
            opts["cwd"] = argv[i + 1]
            i += 2
        else:
            raise Exit(1, f"Error: {arg} needs a value" if arg == "--cwd" else f"Unknown flag: {arg}\n{USAGE}")
    if opts["json"] and opts["week"]:
        raise Exit(1, "Error: --json is for one review, not --week")
    opts["cwd"] = opts["cwd"] or os.getcwd()
    return opts


def _counted(n, what):
    return f"{n} {what}{'' if n == 1 else 's'}"


def week_lines(week):
    """The week's feedback (a core WeekFeedback) as lines, for a person."""
    if not week.reviews:
        return ["Last 7 days: no review with time recorded"]
    read = "read stops: no estimate" if week.read_ratio is None else f"read stops took {week.read_ratio:.1f}× the estimate"
    skim = "skim stops: no estimate" if week.skim_ratio is None else f"skim stops {week.skim_ratio:.1f}×"
    never = ", ".join(f"{KIND_NAMES.get(n.kind, n.kind)} ({_counted(n.files, 'file')} in {_counted(n.reviews, 'review')})"
                      for n in week.never_checked)
    return [f"Last 7 days, {_counted(week.reviews, 'review')}", f"  {read}, {skim}",
            f"  never checked (no time, no comment): {never or 'none'}"]


def feedback_lines(answer):
    """GET /api/feedback's <answer> as the lines of a table, for a person."""
    branch = answer["branch"]
    if not answer["recorded"]:
        return [f"{branch}: no time recorded: no viewer has reported the open file in this review"]
    estimate = answer["estimateMinutes"]
    took = f"you took {answer['minutes']} min"
    lines = [f"{branch}  ({took})" if estimate is None else f"{branch}  (review path estimate {estimate} min, {took})"]
    rows = [(("  " if f["sideFileOf"] else "") + f["file"], f) for f in answer["files"]]
    idle = "idle (left out)"
    width = max(len(name) for name in [idle, *(name for name, _ in rows)])
    for name, f in rows:
        if estimate is None:
            lines.append(f"  {name.ljust(width)} {f['minutes']:3d} min")
            continue
        depth = "side" if f["sideFileOf"] else f["depth"] or ""
        minutes = f["minutes"] if f["stopMinutes"] is None else f["stopMinutes"]
        line = f"  {name.ljust(width)} {'★' if f['key'] else ' '}  {depth:4} {minutes:3d} min"
        if f["estimate"] is not None:
            line += f"  estimate {f['estimate']:2d}"
        if f["mark"]:
            line += f"  ← {f['mark']}"
        lines.append(line.rstrip())
    gap = "" if estimate is None else " " * 8  # under the key and depth columns
    lines.append(f"  {idle.ljust(width)} {gap}{answer['idleMinutes']:3d} min")
    return lines


def run_feedback(argv, wiring):
    """Print the feedback on the folder's review, as `difftate feedback` says;
    the exit code. <wiring> is wiring.Wiring."""
    try:
        opts = parse(argv)
        if opts["week"]:
            print("\n".join(week_lines(wiring.week_feedback())))
            return 0
        found = wiring.difftate_folder(opts["cwd"])
        if found is None:
            raise Exit(1, f"Error: {opts['cwd']} is not a git repository")
        if not wiring.running_watcher(wiring.difftate_home):
            raise Exit(1, NOT_RUNNING)
        status, answer = ask(wiring, "GET", with_folder("/api/feedback", found.root))
        if status != 200:
            raise Exit(1, f"Error: {said(answer, status)}")
    except Exit as e:
        if e.message:
            print(e.message)
        return e.code
    print(json.dumps(answer) if opts["json"] else "\n".join(feedback_lines(answer)))
    return 0
