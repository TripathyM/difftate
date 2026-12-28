"""Claude Code: `claude -p <prompt> --output-format stream-json --verbose`,
with each run's sandbox settings (RunAccess)."""
from __future__ import annotations

import json
from collections import namedtuple
from typing import List, Tuple

from .....core.dispatch.model import ModelChosen, News
from ..coding_agent import CodingAgent
from ..reply_channel import RunFolder
from .events import ClaudeEvents


class RunAccess(namedtuple("RunAccess", "write deny_write deny_read confined", defaults=(False,))):
    """What one run may touch: it may write the folders in <write> (its run's
    folder), and may not write <deny_write> (the store) or read <deny_read> (the
    API token). <confined>: the sandbox is on for it, and the agent can't
    ask to leave it (the user's own sandbox.excludedCommands, or a machine whose sandbox can't start, still do). Claude's sandbox and permission rules enforce it."""


class ClaudeCode(CodingAgent):
    name = "claude"

    @staticmethod
    def run_settings(access: RunAccess) -> str:
        """Claude's settings for one run, merged into the user's own. The sandbox
        binds the Bash tool (and is ignored when the sandbox is off); permission
        rules bind Claude's own file tools (Edit rules cover Write too). A path
        rule starts with "//" for an absolute path."""
        deny = [f"Edit(/{path}/**)" for path in access.deny_write] + [f"Read(/{path})" for path in access.deny_read]
        on = {"enabled": True, "allowUnsandboxedCommands": False} if access.confined else {}
        return json.dumps({
            "sandbox": {**on, "filesystem": {"allowWrite": list(access.write), "denyWrite": list(access.deny_write),
                                       "denyRead": list(access.deny_read)}},
            "permissions": {"deny": deny}}, separators=(",", ":"))

    def command(self, prompt: str, folder: RunFolder) -> Tuple[List[str], List[News]]:
        off_limits = self.off_limits()
        access = RunAccess(write=[folder.path], deny_write=list(off_limits.keep_out),
                           deny_read=list(off_limits.secrets), confined=off_limits.confined)
        # A confined run writes its file in the run's folder with Claude's own file tools
        folders = ["--add-dir", folder.path] if off_limits.confined else []
        args = ["--allowedTools", "Edit", "Write", "Read", "Bash", *folders, "--settings", self.run_settings(access),
                "--output-format", "stream-json", "--verbose"]
        if self.model:
            args += ["--model", self.model]
        return [self.cmd, "-p", prompt, *args], [ModelChosen(self.model, "the agent list" if self.model else "")]

    def events(self) -> ClaudeEvents:
        return ClaudeEvents()
