"""The git adapter: it plugs git into the core's port for reading the code
(ForReadingTheCode).

repository.py runs git on the repository: its difftate folder, the base, the
checked-out branch, the views and the changeset. diff_hashes.py reads a
unified diff, one hash per file. code.py is the code reader: snapshots and the files now in git's object
database, and the hunks between them, with the caches that keep a watcher's
polls cheap. review_path_file.py places review-path.md. It keeps a review's snapshots reachable from refs/difftate/<review
id>, so git gc can't prune them.
"""
from .code import GitCodeReader, forget_kept_snapshots
from .diff_hashes import diff_hashes
from .review_path_file import ReviewPathFile
from .repository import agent_setting, base, changeset, difftate_folder, git, git_folder, head, need_view, remote_url, review_branch, set_agent_setting, user_name

__all__ = ["agent_setting", "GitCodeReader", "ReviewPathFile", "base", "changeset", "diff_hashes", "difftate_folder", "forget_kept_snapshots", "git", "git_folder",
           "head", "need_view", "remote_url", "review_branch", "set_agent_setting", "user_name"]
