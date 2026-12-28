# difftate

Annotate a coding agent's diff, and the coding agent answers or fixes the code.

Review a diff in the browser (or in your own [Neovim](#review-in-neovim)), comment on any line, and Claude Code or OpenCode replies or edits the code. Each run starts a fresh agent session, so any coding agent can answer any branch, whoever wrote it. Progress shows live in the viewer and in the terminal.

## Requirements

- [Claude Code](https://docs.claude.com/en/docs/claude-code) (`claude`) or [OpenCode](https://opencode.ai) (`opencode`)
- `python3` (standard library only), `git`
- For the Neovim viewer (optional): Neovim 0.10 or later with [gitsigns.nvim](https://github.com/lewis6991/gitsigns.nvim). LazyVim is not needed (it has gitsigns already); [Snacks](https://github.com/folke/snacks.nvim) adds the pickers' previews and the files sidebar, which-key the key list, lualine the statusline note

The coding agent answers a comment as it works in your own sessions: it may edit files and run commands in the repository.

## Install

**With an agent:** paste this into Claude Code (or any coding agent):

```
Install difftate by following https://raw.githubusercontent.com/TripathyM/difftate/main/INSTALL.md
```

It asks which viewer you want (the browser only, or the browser and Neovim), checks requirements, clones the repo, and asks before editing `~/.zshrc` or adding the Neovim plugin. Run it again to add the Neovim viewer later. See [INSTALL.md](INSTALL.md).

**By hand:**

```bash
git clone https://github.com/TripathyM/difftate.git ~/difftate   # any folder works
echo 'export PATH="$HOME/difftate/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
```

That is all the browser viewer needs to open a review. For replies, write [the agent list](#the-agent-list): no coding agent replies until you do. For the Neovim viewer too, add the plugin from the clone ([Review in Neovim](#review-in-neovim)).

`difftate`, `dt-export` and `dt-reply` are programs in the repository's `bin/`, so the board and scripts run them as well as your shell. `difftate` finds the watcher next to itself.

## Quick start

Run from inside the repo, **on the branch you want reviewed**:

```bash
difftate                    # whole branch vs the default branch, origin/HEAD
difftate --base develop     # whole branch vs develop
difftate main               # the commits after main (a view of the same review)
difftate HEAD~1             # the last commit
difftate HEAD~3             # the last 3 commits
difftate HEAD               # only uncommitted changes (capital HEAD: `head` breaks in worktrees on macOS)
difftate unstaged           # only unstaged changes
difftate staged             # only staged changes
difftate --open nvim        # review in Neovim (see "Review in Neovim"); --open takes browser, nvim, both or none
difftate --review-path      # also have the coding agent write the review path (see "Have the review path written")
difftate stop               # stop the watcher
difftate log                # the watcher's log, then new lines until Ctrl+C
difftate demo               # a throwaway demo review, to check a viewer against (see "The demo review")
difftate --guide            # the viewer guide: how a coding agent builds a viewer for your editor
```

**One watcher for the machine** ([ADR 0008](docs/adr/0008-one-watcher-for-the-machine.md)). `difftate` starts it in the background when none runs, adds this folder, shows the view when you give one, opens the review in your viewer, and ends: the shell is free again, and closing the terminal doesn't stop the watcher. It serves the review of every checked-out folder that a request names, on one port with one token, and dispatches each folder's runs in that folder. `difftate` in a second folder (a worktree) uses the running watcher; so does `<leader>rr` in Neovim in a folder the watcher hasn't seen yet, and `dt-export` and `dt-reply`: the first request that names a checked-out folder adds it. The watcher never opens a viewer, and viewers never start it: with none running, `<leader>rr` says "No difftate is running: run `difftate` in a terminal". `difftate stop` stops it through the review API; a run in flight ends failed "(the watcher stopped)".

**Where it keeps things:** the difftate folder in your home, `~/.difftate` (set `DIFFTATE_HOME` for another), readable only by you: `api.json` (port and pid) and `token` (the one review API token), `watcher.lock` (a second `difftate` while one starts waits for it), `log` (the watcher's messages: each line has the time, then the folder and branch it is about, or `(watcher)` for the watcher itself; `difftate log` shows it and follows new lines) and `history/`. No folder's git dir gets running files. The coding agent's runs may not write this folder or read the token.

**Who replies** is the repository's agent, else the machine's default, from [the agent list](#the-agent-list). `difftate agent <name>` sets the repository's; `difftate agent` says which one it uses and where that comes from. A reviewer can override the agent for one review from the list, in the browser (**Coding agent** in Settings) or in Neovim (`<leader>rA`), and clear it; the override is a review event, recorded in the review history like the review mode, and wins over the repository's agent. Each run reads the choice when it starts, so changing it needs no restart and never disturbs a run in flight.

Every run starts a fresh agent session of that coding agent. No earlier agent session is found or continued ([ADR 0005](docs/adr/0005-runs-start-fresh.md)), so it doesn't matter which coding agent or account wrote the code, or from which folder.

**Always run from the branch's checkout.** The coding agent edits files in the folder of the review it replies in. There is deliberately no "source branch" option: it would let the coding agent write fixes onto the wrong branch. To review another branch without switching, use a worktree (`git worktree add ../repo-x feature-x`, `cd` there, run `difftate`). Each worktree has its own review on the one watcher, following its own branch, and their runs can work at the same time (one run for each review).

**The base** is the repository's default branch (`origin/HEAD`; without one, a local `main` or `master`), unless `--base` gives another. It used to be `master`. `difftate --base` (or a request naming a base) switches the folder's review to that base; a request that names none keeps the base the folder has. A review is one branch against its base, like a pull request; with a detached HEAD, or on the base branch itself, the current commit stands in for the branch.

**The watcher follows the checked-out branch.** Check out another branch and the watcher and its viewers move to that branch's review (a new one if it has none); check out the first branch again and its review is back as you left it. A run in progress finishes on its own threads first, and its replies land there. Until it ends, the files on disk are the other branch's: the review can't take a new thread or viewed mark (409), no thread is placed in that code (each is listed not in view), and both viewers show a one-line banner (`waitingForRun` and `checkedOut` in `/api/review` and `/api/changeset`). On the base branch itself, a commit counts as a checkout: the review lasts one commit.

## Have the review path written

```sh
difftate --review-path   # opens the review, and has the coding agent write its review path
```

The **review path** (`review-path.md`) is a reading order for the changes. The agent session that wrote the branch writes the best one, with the [`write-review-path` skill](skills/write-review-path/SKILL.md): it knows the ticket. When there is none, `--review-path` starts a run of the [agent that replies](#the-agent-list) that writes it from the code and the commit log, as the bundled skill says (you need not install it). Without the flag no such run starts.

- The review opens at once. Both viewers say above the files that the path is being written, then show it, with no reload. A run that fails says why there, and the review works as before.
- A path that is there, with every file it names in the changeset, starts no run. One that is broken, out of date or another branch's is written again. A second `--review-path` meanwhile starts no second run; `difftate stop`, or checking out another branch, stops it.
- It goes beside the runs on threads: a comment you write meanwhile is answered as always. It sends no comment, so a batched review's held comments stay held.
- The run writes its file outside the checkout, and difftate puts it in place once it checked it: it must read as a review path, and its `branch:` must be this branch. It is added to `.git/info/exclude` as soon as you ask, so it is never in its own review.
- Claude Code's sandbox is turned on for this run, even when your settings have it off, and it may write nothing in the checkout or its git folder. (Claude runs commands outside it only where the sandbox can't start, such as Linux without bubblewrap, or for commands your own `sandbox.excludedCommands` names.) OpenCode has no sandbox: there, only the prompt tells it to change nothing.

## The review

difftate keeps the review itself: commits don't end a review, so threads survive them. The changeset comes from git (`GET /api/changeset`). difftate's own browser viewer shows it (`DT_OPEN=browser`, the default), so does the [Neovim viewer](#review-in-neovim) (`DT_OPEN=nvim`). Other clients reach it through the [review API](#review-api). The argument is the starting **view** of the same review (`HEAD~1`, `staged`, …), and both viewers switch views (the browser's view picker, Neovim's `<leader>rV`): a thread written in any view belongs to the review, and the browser's Conversation tab and Neovim's threads picker show every thread.

**The browser viewer** is a page the watcher serves, laid out like a GitHub pull request in two tabs, three with a `desk-check.md` ([desk check format](docs/desk-check-format.md)). **Files changed** has the diff (unified or split) beside a file tree, with threads under their lines with their thread state (Pending for `held`, Waiting, Queued, Working, Replied, Failed). An outdated thread sits at the top of its file when the diff shows the file, with the code it was written on. **Conversation** lists every thread under **Open**, **Resolved** and **Dismissed** headings with their counts, with the ones that need you marked (a file's header in Files changed shows its thread count when it has threads; click it to see only that file's threads on Conversation, with an “only <file>” chip and **Show all files** to clear it), and has the box for a comment on the changes as a whole. A thread keeps its place there while you are on it: resolved, dismissed, reopened or replied to, it folds or unfolds where it is and shows its new status (each heading counts the threads that have its status now); the threads are grouped anew when you open the tab again or load the page, or change the Needs-you filter or the one file. **Desk check (verified/total)** shows the desk check's entries, one per AC (**AC 2**, or **Entry 4** without an `AC:` line): FAILED, OPEN and Stale ones first (a Stale result crossed out), each VERIFIED one folded to one line; where they were checked and how many commits behind; a warning when they are for another branch (results hidden) or when git tracks `desk-check.md`; each entry's source, scenarios, its one thumbnail (click for full size), its proofs (media links open in the page) and its code (click to jump to those lines in Files changed, whose file header says **AC 1, AC 3**); then **Not in the ACs**, the changed files no entry names. A review opens on Desk check when `desk-check.md` exists, else on Conversation when an open thread is replied or failed, else on Files changed. Drag over line numbers, or click and Shift-click, to comment on lines; reply, resolve, dismiss or reopen in a thread. In a batched review, **Submit this thread** on a held thread (`<leader>rg` with the Vim keys on) sends that one alone, unasked; the others stay held. difftate uses a `review-path.md` only for the branch it was written for: one whose `branch:` line names another branch (git ignores the file, so it stays when you switch) is left out, with a warning that names that branch. With a `review-path.md` in the folder, the tree follows the review path as `<leader>rf` does (**Reading order**: ★, skipped files and files not on the path last), each file's header says in one line what the path says of it (a stop's number, ★ and first question; else its side-file text, **Skipped** with the reason, or **Not on the path**); click it (or press `p`, with the Vim keys on) for all of it (questions, specs, side files, linked sections) in a popover, which Escape, a click elsewhere or scrolling to another file closes. **Viewed, next** under each file marks it and moves on. The header switches the review mode, submits a batched review and marks it **Done**; **⋯** has Export (the review as text, for an agent session), and [Share and Import](#share-with-another-reviewer) (a file, for another reviewer); **Settings** has the diff layout, the theme and the coding agent. Keys: `1` and `2` switch tabs, `t` filters the files, `c` picks the view, `i` hides the comments in the diff, `n` and `Shift+N` step to the next and previous open thread. The Files changed toolbar (it stays in sight while the page scrolls) says how many threads are open and which one you are on (**Open thread 2 of 5**), with **Previous** and **Next** (`]r` and `[r` with the Vim keys on, the same order, but the general threads, which are on Conversation, are left out): each scrolls to the thread, opens its file if folded, outlines it so that Resolve or Dismiss is the next click, and wraps round at the ends saying so; a thread you resolve drops out of the count. **Collapse all** / **Expand all** in the Files changed toolbar (`<leader>rz` with the Vim keys on) folds or opens every file, viewed ones too. It updates every 1.5 s. `difftate --open browser` opens it with a single-use launch code (`http://127.0.0.1:<port>/?launch=…&folder=…`), never the API token, which a coding agent could read in the browser's history. The first visit trades the code for a cookie (`HttpOnly`, `SameSite=Strict`) and lands on a clean `/`; the code is then refused, so each link opens the page once. The link `difftate` prints has a code of its own, not the one the browser opened: it opens the page once, in another tab or browser. Reloading keeps working. To open the page again, run `difftate --open browser` in the folder: it opens a new link. Without the cookie every request gets 401, and a restarted watcher needs a new link.

![The browser viewer: Files changed, with an outdated thread and the code it was written on](docs/screenshots/browser-viewer-outdated.jpg)

**Done.** When you finish a review, mark it **Done** (**Mark as Done** in the browser, `<leader>rD` in Neovim; either undoes it too). It is Done at one commit (Neovim shows **Done at ‹commit›**, the browser **Done**), whether you went through the code or skipped it (write a general thread saying why, resolve it, and mark Done). Open threads, and runs still working, don't stop you: the browser shows them beside the button, and Neovim warns about them first. A new commit on the branch clears Done; a new thread doesn't. Only the reviewer marks it: the coding agent can't. Every mark (done, undone, cleared by a commit) is kept in the review history with its time and commit.

Read it from outside difftate, in any folder of the repository, with or without a watcher running (it only reads):

```sh
difftate status --json --branch my-branch
```

```json
{"branch": "my-branch", "base": "main", "head": "9f2c…", "done": true, "time": "2026-11-17T10:00:00.000Z",
 "commit": "9f2c…", "lastMark": {"kind": "done", "time": "2026-11-17T10:00:00.000Z", "commit": "9f2c…"},
 "openThreads": 0, "runsInFlight": 0}
```

`done` says whether the review is Done now; `time` and `commit` are its mark (null when it isn't); `lastMark` is the last mark of any kind, `"done"`, `"undone"` or `"cleared"` (by a new commit: `commit` is the new one); `head` is where the branch is now. A review whose branch got a new commit since shows as cleared at once; the watcher keeps the clearing in the review history within a poll. Without `--branch` it reads the checked-out branch's review. Without `--json` it prints one line.

- Each review is stored in `.git/difftate/reviews/<review>/` (shared by worktrees, never committed): `review.json` (branch, base, start) and `events.jsonl`, plain JSON lines that are only ever appended (threads opened, comments, replies, final notes, status changes, Done marks, and runs: which comments each run was sent, and how it ended). The current state comes from reading them in order.
- Progress notes show a run's steps live from the watcher's memory. Only their final line is stored, when the run ends.
- A watcher killed during a run (not Ctrl+C) loses nothing: the next one sees the run that never ended, doesn't send its threads again, and marks those with no reply as failed ("no reply (the watcher stopped)").
- Every stored line also goes to the **review history**, `~/.difftate/history/<year>-<month>.jsonl` (under `DIFFTATE_HOME`), with the repository (path and remote), branch and base added, so deleting a clone doesn't lose it.
- Only the watcher writes the store. If `events.jsonl` changes in a way it didn't make (say, the coding agent with the sandbox off), the watcher logs a warning, keeps what it found in a `replaced-*.jsonl` file beside it, restores the file, and says so in the final progress note of a thread in the run of that review (and only that review's).

## Export

An **export** is a copy of the review for an agent session you start yourself, in any coding agent: its commit messages, every thread in full (open, resolved and dismissed, with comments, replies, thread status and thread state), which threads need an answer (open threads no reply answers yet, held ones too), and how to reply with `dt-reply`. It holds no other rule: you say in the session what to do (reply, read and plan, redo). Exporting changes no thread.

```sh
dt-export            # the review of the folder you are in
dt-export ~/work/app # the review of that folder, from anywhere: the reply command names it
```

`dt-export` asks the one watcher, naming the folder, so it must be running; with none, it says "No difftate is running: run `difftate` in a terminal" and exits 1. Inside a run (`DT_RUN_DIR` set) it is refused, exit 1: an export shows held threads too, and the run's prompt has the threads the run is given. Thread state shows by name: `held`, `waiting`, `queued`, `working`, `replied` or `failed`. The same text is `GET /api/export`. Both viewers copy it to the clipboard: **⋯ → Export** in the browser viewer, and `<leader>ry` in Neovim; the reply command in what they copy names the folder the watcher runs in, so the session can reply from anywhere. To copy one thread instead of the review, use **Copy for agent** on the thread in the browser viewer, or `<leader>ry` inside the thread's read float in Neovim: the intro, the commit messages, that thread in full and how to reply, with no other thread.

The session replies with `dt-reply <thread> "<answer>"` (the export's command, with `--folder <folder>` when you gave one). Outside a run, `dt-reply` finds the watcher the same way, naming its folder, and posts the answer through the review API: it shows as the coding agent's reply, with no progress note, and the thread becomes `replied`. It may reply to any thread of the review, open, resolved or dismissed, and changes no thread status. `<thread>` is the 8 characters the export shows, or the whole id; an id that isn't in the review is refused. With no running difftate it says so and exits 1, posting nothing: `dt-reply` never writes the review itself. Inside a run (`DT_RUN_DIR` set) it works as before, through the run's folder, and never reaches the review API.

## Share with another reviewer

To give your comments to another reviewer of the same branch, who has their own difftate, write the review's open threads to a file and send it however you like ([ADR 0013](docs/adr/0013-a-review-is-shared-as-a-file.md)):

```sh
difftate share ~/greeting-review.json # the review of the folder you are in, live or batched
```

The file is JSON: a format version, the branch, and each open thread (general ones too) with its id, its anchor (file, side, lines, the view it was written in, the code, and git's id for that version of the file) and the reviewers' comments, a reviewing agent's too, each with its id, text, time and reviewer name. Resolved and dismissed threads, replies, notes and commit messages are left out, and so are difftate's folder paths. The command prints how many threads it wrote, and how many threads, replies and notes it left out.

**Comment text goes in as written**, with the code the comments are on: a path, a name or a secret someone put in a comment is in the file. Read it before you send it.

Sharing changes no thread. It asks the one watcher, so it must be running; with none, it says "No difftate is running: run `difftate` in a terminal", exits 1 and writes nothing. It never writes over a file that is already there. It refuses a review an import would refuse, and says why: a thread on a file outside the repository, or more than 4 MiB of open threads. Write the file outside the repository: inside, it is a new file in the changeset. Inside a run (`DT_RUN_DIR` set) it is refused, as `dt-export` is. The same data is `GET /api/share`.

In the browser viewer, **⋯ → Share** downloads the same file, named after the branch, and says how many threads and comments are in it and what was left out; with no open threads it downloads nothing.

### Import what another reviewer shared

To add their threads to your own review of the same branch:

```sh
difftate import ~/greeting-review.json # into the review of the folder you are in, which must be batched
```

**Read the imported comments before you submit.** Someone else wrote them, and a submit sends them to your coding agent, which edits files. Everything imported is held and no run starts, but a plain submit, or a change to live, sends the held imported comments with your own; to send only one, submit that thread alone. In a live review nothing is held, so opening a thread again there sends its imported comments. Each reviewer name ends with "(imported)", in the viewers and in the coding agent's prompt: it is what the file says, not proof of who wrote it.

The command prints how many comments and new threads it added, and from whom. Only what your review doesn't have yet is added, by id: importing the same file again adds nothing, and a newer file adds its new threads and comments. An open thread that gets a comment is held again. No thread status and no reply changes, so a comment on a thread you resolved is added there and the thread stays resolved. No run sees that comment until you open the thread and submit it: a submit of your other threads doesn't send it. A comment imported while a run works on its thread is held too: it is listed as held, and a plain submit sends it in the next run.

Your checkout need not be at their commit. A thread moves to its code's lines when your repository has the version of the file they reviewed; otherwise the shared code is compared with the same lines. When it differs, or the file is gone, the thread is outdated from the start and shows the shared code.

It refuses, with the reason and with nothing imported: a live review (change it to batched in a viewer first), a file for another branch, one with a newer format version, one it can't read in full or whose ids clash with your review's, and one larger than 4 MiB. Like `difftate share`, it needs the watcher running, and is refused inside a run. The same call is `POST /api/import`.

In the browser viewer, **⋯ → Import** picks the file and adds it the same way: the threads show at once, and the page says what was added, or why nothing was. In a live review it is off: change to Batched first.

## The agent list

The coding agents that can reply are listed in one file on the machine, `~/.difftate/agents.toml` (`$DIFFTATE_HOME/agents.toml`): each entry a name, the coding agent (`tool`: `claude` or `opencode`), the command (`cmd`: a program on `PATH`, or its full path, not a shell alias or function), the environment it needs (`env`, optional) and a model (`model`, optional: the coding agent's own default when empty). `tool` and `cmd` are required. **There is no default coding agent:** with no `agents.toml`, `difftate` says so and opens the review, where you can read and comment, but each run is refused, naming the file to write. A list with one agent needs no `default` line; a list with two or more does. The [install](INSTALL.md#5-the-agent-list) asks which agents reply and writes the file.

An alias such as `ccw='CLAUDE_CONFIG_DIR=~/.claude-work claude'` is written as its program and its variables. An example, for a personal account (`ccp` is a program) and a work account:

```toml
default = "personal"

[agents.personal]
tool = "claude"
cmd = "ccp"                                          # a wrapper program that runs Claude
env = { CLAUDE_CONFIG_DIR = "~/.claude-personal" }   # ~ is your home

[agents.work]
tool = "claude"
cmd = "claude"
env = { CLAUDE_CONFIG_DIR = "~/.claude-work" }

[agents.open]
tool = "opencode"
cmd = "opencode"
model = "anthropic/claude-opus-5-5"
```

```bash
difftate agent work      # this repository, and all its worktrees, are answered by `work`
difftate agent           # which agent replies here, and whether the repository or the machine default says so
```

The choice is kept in the repository's own git config (`difftate.agent`, shared by its worktrees, never committed). A name that isn't in the list is refused with the names; so is an agent whose command isn't found. A run whose agent has gone from the list, or whose command isn't found, fails with a note saying so, and the watcher keeps going.

## Review in Neovim

The Neovim viewer reviews in your own Neovim (LazyVim or any other config with gitsigns), on the real files, with your own keys, pickers and LSP ([ADR 0007](docs/adr/0007-reviews-happen-in-the-reviewers-own-editor.md)). It is a Lua plugin at the top of this repository (`lua/difftate/`, `plugin/difftate.lua`), a client of the [review API](#review-api) like the browser.

**Install** from your clone, so one `git pull` updates the plugin and the watcher together. Without lazy.nvim (vim-plug, packer, a plain `init.lua`), link it as a Neovim package and call `setup` in `init.lua`:

```bash
mkdir -p ~/.local/share/nvim/site/pack/difftate/start
ln -s ~/difftate ~/.local/share/nvim/site/pack/difftate/start/difftate
echo 'require("difftate").setup({})' >> ~/.config/nvim/init.lua
```

The keys are under `<leader>r` of your own config (Space in LazyVim, `\` in plain Neovim); `setup({ keys = { ... } })` renames them. With lazy.nvim, in `~/.config/nvim/lua/plugins/difftate.lua`:

```lua
return {
  {
    dir = "~/difftate", -- your clone, so one `git pull` updates the plugin and the watcher together
    name = "difftate",
    main = "difftate",
    opts = {}, -- keys = { toggle = "<leader>rr", expand = "<leader>re", thread = "<leader>rt", comment = "<leader>rc", add_comment = "<leader>ra", resolve = "<leader>rR", reopen = "<leader>rO", general = "<leader>rG", threads = "<leader>rs", file_threads = "<leader>rT", files = "<leader>rf", files_sidebar = "<leader>rF", next = "]r", previous = "[r", mode = "<leader>rM", agent = "<leader>rA", submit = "<leader>rS", submit_thread = "<leader>rg", done = "<leader>rD", export = "<leader>ry", viewed = "<leader>rv", views = "<leader>rV", browser = "<leader>rB", side_by_side = "<leader>rd" } is the default; false maps none
  },
  -- The note "review open · live · git signs show changes since <base>" in the statusline
  -- (batched: "review open · batched · 2 held · git signs ..."), while a review is open
  -- (it shows nothing otherwise)
  {
    "nvim-lualine/lualine.nvim",
    optional = true,
    opts = function(_, opts)
      table.insert(opts.sections.lualine_x, 1, { function() return require("difftate").status() end })
    end,
  },
}
```

**Open it with difftate:** `difftate --open nvim` (or `DT_OPEN=nvim`) opens the Neovim viewer. `--open` names the viewer, not the host: difftate opens no tab, pane or window of its own. In a terminal (stdin and stdout both ttys: iTerm, tmux, a Herdr tab, anything) it runs `nvim +DifftateOpen` right there, in the repository's folder: difftate ends and Neovim takes its place; with no `nvim` on `PATH` it prints `difftate: nvim not found on PATH` to stderr and exits 1. With `--open both` the browser opens first, then Neovim. With no terminal (a watcher started in the background, a script) it opens nothing and prints the command to run (`cd <folder> && nvim +DifftateOpen`); a tool that hosts terminals can run that command in its own tab. It never falls back to the browser. Neovim runs with your normal config.

**Use:** run `difftate` once (it starts the watcher), then in Neovim in any checked-out folder press `<leader>rr` (or `:DifftateOpen`; `nvim +DifftateOpen` opens it at start-up). It finds the one watcher as `dt-export` does (the difftate folder in your home) and names its folder, which the watcher serves from then on, so a new worktree needs no `difftate` of its own. With none running, it says "No difftate is running: run `difftate` in a terminal" and starts nothing: Neovim never starts the watcher. While the review is open, gitsigns compares every buffer against where the branch left the review's base (`git merge-base <base> HEAD`, computed again at every poll, so it follows a new commit), so `]h`, `[h` and hunk preview move through the review's changes, committed ones too. `<leader>rr` again (or `:DifftateClose`) puts gitsigns back on the index. `:DifftateStatus` says whether a review is open.

**Threads:** while the review is open, every thread whose file is in a buffer is drawn under its lines, with a sign at its first line (below the signs of git and diagnostics, so it never hides one; the line number is coloured too). An open thread is drawn with its thread status and thread state, and each comment, reply and note with its role and name (`reviewer security-bot`, `agent opus`; the role alone with no name). A long one, with more than 3 comments and replies (notes are not counted), is collapsed: its first comment, one line `… N more comments`, then everything from the coding agent’s newest reply on (the last comment or reply, when the agent has none), so the reply that needs you is never hidden; with fewer than 2 to hide it is drawn in full. Resolved and dismissed threads are one line (their comment count and the first words); an open outdated thread is drawn like any open one, with the code it was written on; `<leader>re` expands them all, the long ones too, and collapses them again (there is no key for one thread). Text wraps to the window and wraps again when it resizes, a thread moves with its code as you edit before saving, and a reply or note the coding agent writes appears at the next poll, with no key press. A thread on a deleted line is drawn where the line was deleted, with the deleted code quoted. Each thread is a box: every line has the background of floating windows (`NormalFloat`), padded to the window's text width, so it stands apart from code. `<leader>rt` opens the thread on the cursor's line, always in full, in a read-only markdown float (with the code it was written on when it is outdated) that you can yank from and search; `q` or `<Esc>` closes it. `K` is still LSP hover. Closing the review removes every thread from every buffer.

**Writing:** `<leader>rc` on a line, or on a visual selection, opens a floating markdown buffer (wrapped) under the lines; `:w` or `<C-s>` posts it as a new thread through the review API (anchored to the file, side new, the lines and the code on disk at them), and it shows inline at once. A multi-line comment keeps its line breaks. `q` closes the float and keeps the text: the same `<leader>rc` again (same lines), `<leader>ra` (same thread) or `<leader>rG` brings it back, until it is sent. In a buffer with unsaved changes it says "Save the file to comment on it" and opens nothing, since the anchor is the file on disk. On a thread's line, `<leader>ra` adds a comment to the thread (same float; a reply is the coding agent's), `<leader>rR` resolves and `<leader>rO` reopens it; with several threads on the line it asks which, and with none it says so. `<leader>rG` writes a general thread, one with no line. The reviewer name is the review API's default (the repository's `git config user.name`). When the review API says no (no watcher, a refusal) the message is shown and the float stays with its text. Completion is off in the float (`vim.b.completion = false` on its own buffer, which blink.cmp honours), so Enter is always a new line, never an accepted suggestion. The `q`, `:w` and `<C-s>` keys are set on the float's own buffer only: LazyVim's `<C-s>` (save) is untouched everywhere else. Deleted lines can't be commented on.

**Moving:** `]r` and `[r` go to the next and previous open thread: general threads first (in the read float), then the files' threads in the changeset's order, opening the next file as it goes; at the end they wrap round and say so. `<leader>rs` lists every thread (outdated and resolved too) with its status and state, under a heading for each thread status (**Open (3)**, **Resolved**, **Dismissed**, each with its count; one with no thread is left out), general ones first in each group; `<leader>rT` lists the same groups for the threads of the file in the current window only (with none, it says so and opens nothing); a heading does nothing when picked; picking a thread on a line goes to it, and picking a general one (or one whose code is on another branch) opens it in the read float, where `<leader>ra`, `<leader>rR`, `<leader>rO` and `<leader>rg` act on it. `<leader>rf` lists the changeset's files with the ones marked viewed ticked, and opens the picked one; with Snacks its preview of a stop wraps long lines at word breaks. Both pickers use `Snacks.picker` when it is loaded, else `vim.ui.select`. `]r` and `[r` are mapped by neither LazyVim nor its default plugins; with LazyVim's refactoring extra, `<leader>rs` and `<leader>rf` are its keys (`<leader>rT` is free): pick others in `opts.keys`.

**Files sidebar:** with Snacks, `<leader>rF` shows a list of the changed files on the right (it is hidden when a review opens), with the rows of the `<leader>rf` picker (the review path's stops, the files it skips, the files it doesn't name; viewed ones ticked) and no preview. It follows the poll: a viewed mark or a new review path shows within a poll. Enter opens the file in the window you were in, and the sidebar stays. `<leader>rF` again hides it (on show, the cursor goes into it); `<leader>rf` is still the pop-up picker. Closing the review closes it. Without Snacks there is no sidebar (`<leader>rF` says so). LazyVim's `<leader>e` tree on the left works alongside. `<leader>rF` is free in LazyVim's core.

**Review mode and Submit:** `<leader>rM` switches the review between live and batched, as the browser viewer's mode switch does, and says what it did ("Batched: comments are held until you submit"). Changing to live submits what is held, so it says how many ("Live: 2 held threads submitted to the coding agent"). In a batched review a new thread or comment is held: it says "Comment held until you submit", and the thread shows `open · held until you submit` inline and in the threads picker. `<leader>rS` submits the held threads as one run ("Submitted 2 held threads"); with none held, or in a live review, it says so ("Nothing is held: nothing to submit", "Not a batched review: nothing to submit") and starts no run. `<leader>rg` submits the held thread on the cursor's line alone, with no confirmation; the others stay held. With several held on the line it asks which; with no thread on the line, or none that is held, it says so ("No thread on this line", "No held thread here: nothing to submit") and submits nothing. In the read float it submits the thread shown, so a general thread can go alone too. A thread that a run has, or that waits with what you submitted before, counts too once you write on it again: it shows both (`open · agent working · held until you submit`), and the comment says `held`. The statusline note names the mode, and in a batched review how many threads have a held comment. The mode is the review API's, so a switch or a thread from another viewer shows at the next poll. `<leader>rM`, `<leader>rS` and `<leader>rg` are free in LazyVim's core and in its refactoring extra.

**Agent:** the statusline note names the agent that replies (`agent work`, or `agent work (this review)` for an override). `<leader>rA` opens a picker of the machine's agent list: choosing one makes it reply in this review from the next run; the first entry clears the choice. It asks the review API for the list, so it needs no agent list of its own.

**Done:** `<leader>rD` marks the review Done at the commit the branch is at, as the browser viewer does, and says which ("Done at 0123456. A new commit clears it."); pressed again it undoes it. Before marking it warns of what is still going on ("2 threads still open · 1 run still working. Mark Done anyway?") and lets you go on or stop; undoing asks nothing. The statusline note shows `Done at 0123456` until a new commit clears it (the next poll shows it) or you undo it; a mark made in another viewer shows there too. A refusal from the review API (another branch checked out, not the reviewer) is shown as it says. `<leader>rD` is free in LazyVim's core and in its refactoring extra.

**Export:** `<leader>ry` copies the review's export (`GET /api/export`) to the system clipboard, as the browser viewer does, for an agent session you start, and says what it holds ("Export copied (2 threads need an answer): paste it into an agent session"). Where Neovim has no clipboard provider it goes to the unnamed register instead and says so (paste it with `p`). The export names this folder in its reply command, so the session can reply from anywhere. Inside the read float (`<leader>rt`) `<leader>ry` is that float's own key (its footer says so): it copies that thread's export alone ("Thread copied: paste it into an agent session"); `y`, `Y` and `c` keep their meaning. Exporting changes no thread. `<leader>ry` (yank) is free in LazyVim's core and in its refactoring extra.

**Viewed file:** `<leader>rv` marks the file of the current buffer viewed, or not, as the browser viewer's checkbox does ("Viewed app.py" / "Not viewed: app.py"). It goes from what the review API says now, so a mark made in another viewer isn't marked again. The mark stays until the file's diff changes; the files picker (`<leader>rf`) shows it (✓) each time it opens, so it is always in step. A file that isn't in the changeset says so and changes nothing. `<leader>rv` is free in LazyVim's core and in its refactoring extra.

**Time per file:** while the review is open, Neovim tells difftate the reviewer's focus, as the browser viewer does (viewer guide 3.9): the file of the current window when it is a changed file, none for any other buffer. A float (the read or compose float) leaves the focus on the file behind it. It reports none when Neovim loses the focus (`FocusLost`: in tmux, it needs `set -g focus-events on`) and after 3 minutes with no key (`opts = { idle_ms = … }`), and the file again on the next key. Closing the review reports none. It needs no key.

**View:** `<leader>rV` opens a picker of the views, as the browser viewer's view picker does: all changes, the uncommitted changes, the unstaged changes, the last commit and the last 2, 3, … commits (each with the subject of the oldest it includes). The staged view stays in the browser: gitsigns compares the file on disk, so while the browser shows it, Neovim says so in the note and shows all changes. The choice is made in the review API (`PUT /api/view`), so every viewer shows it, and a view chosen in another viewer is followed within a poll. gitsigns' base follows the view the way it follows the review's base: a commit view (`HEAD~2`, `HEAD`) compares the file on disk with that commit, the unstaged view with the index, so `]h` and `[h` walk only the view's changes; closing the review still puts back the base gitsigns had. A thread whose code the view doesn't show (a thread on a deleted line, most often) is not placed on a line: the threads picker (`<leader>rs`) lists it ("not in this view") and opens it in its float. The files picker (`<leader>rf`) lists the view's files. While a view other than all changes is shown, the note says so ("review open · showing the last 2 commits · live · git signs show changes since HEAD~2"). A comment is anchored to the code on disk, whatever the view. `<leader>rV` is free in LazyVim's core and in its refactoring extra.

**Side by side:** `<leader>rd` shows the file in the current window next to its old version, with gitsigns' `diffthis`: the base of the view shown (where the branch left the review's base for all changes, the commit of a commit view, the index for the unstaged view) on the left, your file on the right, where the cursor stays, so you never type the base. Threads and every `<leader>r` key keep working in your file. Pressed again, from either side, it closes the split and puts the cursor back in your file; the options diff mode changed (`foldenable` in your window, `scrollopt`) are put back too. The split stays on the file it was opened for and on the base it was opened with: after a new file or view, press `<leader>rd` again. Threads on removed lines aren't shown in the old window. LazyVim's `<leader>ghd` is still gitsigns' plain `diffthis` against the buffer's own base: the viewer doesn't touch it. `<leader>rd` is free in LazyVim's core and in its refactoring extra.

**The diff:** while the review is open, a buffer with changes against the review's base also shows them, from the hunks gitsigns already has (the plugin only reads `get_hunks`; it never turns on gitsigns' `linehl`, `word_diff` or `show_deleted`). The deleted text is drawn where it was, as lines in the delete colour (`DiffDelete`) across the window, so a changed line is its old text over its new text; the added and changed lines are tinted (`DiffAdd`). `opts = { diff = { tint = false } }` leaves them untinted, for instance to use gitsigns' own `:Gitsigns toggle_linehl` instead; with both on, gitsigns' own highlight is drawn over the tint. In a gap, the order is the line before, the threads on it, the threads on the deleted lines (each quotes its code), then the deleted text. Neovim doesn't scroll virtual lines at a file's edges into view on its own, so text deleted at the very top or very bottom is drawn but can be out of sight: at the top, scroll the view up with `<C-y>` (Ctrl+Y); at the bottom, scroll it down with `<C-e>` (Ctrl+E), as moving the cursor to the last line doesn't bring them into view. gitsigns' delete sign on the first or last line marks such a deletion. The viewer doesn't scroll for you: it never moves your view. Both go when the review closes, and follow edits (a moment after typing, when gitsigns has the new hunks) and a moved base. The groups are the plugin's own (`DifftateAdd`, `DifftateDeleted`, `DifftateBox`, `DifftateBody`), linked to the colorscheme's with `default`, so a colorscheme or your own `nvim_set_hl` wins.

The plugin only adds: it maps no key that is mapped already (it says which option to change instead), sets no option (side by side leaves none changed once closed), and changes nothing but gitsigns' base, and only while the review is open. Its keys are under `<leader>r`, a "review" group in which-key (added only while a key is mapped under it); LazyVim's core doesn't use it, only its refactoring extra: with that extra, pick other keys in `opts.keys`.

## Files

| File | What it does |
|---|---|
| `bin/difftate`, `bin/dt-export`, `bin/dt-reply` | The programs: `difftate` starts the watcher in the background and opens a review (`difftate stop`, `difftate status`); `dt-export` and `dt-reply` are for agent sessions. They go on your `PATH` |
| `difftate-watch.py`, `lib/difftate/` | The watcher (one for the machine, started by `difftate`): opens the [review](#the-review) of each folder it serves, serves the [review API](#review-api) and the browser viewer, dispatches waiting threads to the coding agent in the folder, posts "🕒 Queued" notes while the coding agent is busy |
| `bin/dt-reply` | How the coding agent answers a thread: `dt-reply [--folder <folder>] [--by <name>] <thread> "<answer>"`: into the run's folder in a run, through the review API in an exported session |
| `bin/dt-export` | Prints the [export](#export) of a review, for an agent session you start: `dt-export [--name <name>] [<folder>]`: `--name` is the session's agent name, which its replies carry. Refused inside a run |
| `lib/difftate/main.py` | The composition root: picks the adapters (which store, coding agent and viewers, in one marked block), binds them to the core's use cases, and runs the command line |
| `lib/difftate/core/` | The core: the Review, the changes and Dispatch, with no technology ([ADR 0003](docs/adr/0003-the-core-knows-no-technology.md)). It reaches the rest only through its ports |
| `lib/difftate/adapters/inbound/cli/` | The command line: options and help, `difftate` (starting the watcher under the machine-wide lock, `stop`), opening a viewer, the watcher's table of folders, each folder's loop (following its checked-out branch), the log |
| `lib/difftate/core/dispatch/` | Dispatch: the loop, one run at a time, the queued and progress notes, the prompt (`prompt.py`) |
| `lib/difftate/adapters/outbound/coding_agents/` | Claude Code and OpenCode: command line, model, sandbox settings, and the reader of each one's JSON event stream. `reply_channel/` is the run's folder that `dt-reply` writes to |
| `lib/difftate/adapters/outbound/terminal/` | The watcher log's lines for Dispatch |
| `lib/difftate/adapters/inbound/review_api/` | The [review API](#review-api) (`server.py`, the thread format in `json_format.py`, the shared file's format in `shared_file.py`) and, in `web/`, difftate's own browser viewer, which reads and writes the review through it |
| `lib/difftate/adapters/outbound/` | The other driven adapters: `local_store/` and `memory_store/` keep the review, `history_files/` records the review history, `git/` reads the code |
| `tests/` | Watcher tests: a temporary repository, the real watcher, a fake coding agent. See [Tests](#tests) |
| `lua/difftate/`, `plugin/difftate.lua` | The Neovim viewer: a lazy.nvim plugin. See [Review in Neovim](#review-in-neovim) |

## What you see

**In the viewer**, each thread of a run gets one progress note, edited in place (the browser viewer refreshes every 1.5 s):

```
🕒 Queued — agent is busy with another comment…   ← a queued note: arrived while the coding agent was busy
⏳ Thinking… (4s)
⏳ Working… (12s)
- ✅ `Read src/app.ts`
- ⏳ `Edit src/app.ts`
✅ Done in 42s                                 ← checklist removed when done
❌ Failed after 30s  (+ checklist and reason)
```

The coding agent's reply follows as a separate entry in the thread (kind `reply`): the coding agent writes only the answer, and difftate marks it a reply. Notes are never sent to the model (see [What the coding agent gets](#what-the-coding-agent-gets)).

**In the watcher's log** (`difftate log` comes later; for now `tail -f ~/.difftate/log`), each line starts with the folder and review it is about (`/work/app (feature): `):

```
[07:40:23] New/changed threads detected — dispatching to personal
  Model: claude-opus-5-5 (from the agent list)
[07:40:24] 🚀 session 3f1c9a20 started · model claude-opus-5-5
[07:40:25] 🔧 Read  src/app.ts
[07:40:26] 💬 <agent text>
[07:40:26] ✅ done in 8s, $0.1429
[07:40:37] Queued thread b2c07211 (agent busy)
```

## Which model answers

The model is the agent's `model` in [the agent list](#the-agent-list) when it gives one, else the coding agent's own default. A Claude Code default is the current one, which running `/model` in *any* Claude session changes; to keep replies on one model, give `model`.

The watcher prints `Model: <name> (from the agent list)` (or `Model: CLI default`) on every dispatch, and the 🚀 line shows the model the coding agent actually ran.

**Cost note:** each run starts a fresh agent session, so a run's cost grows with its prompt, not with earlier runs.

## Settings you can change

### Environment variables (set before `difftate`)

| Variable | Default | Effect |
|---|---|---|
| `DT_OPEN` | `browser` | The viewer the review opens in: `browser`, `nvim` (the [Neovim viewer](#review-in-neovim)), `both` or `none` (opens nothing: your own viewer opens itself and finds the watcher). `--open` overrides it for one run |
| `DIFFTATE_HOME` | `~/.difftate` | The difftate folder of the machine: the watcher's port, pid and token, lock and log, and the review history. Tests and trials point it elsewhere |
| `DT_INTERVAL` | `1` | Seconds between polls, read by the `difftate` that starts the watcher. The tests set it small |

### Constants (edit the file)

| Name | File | Default | Effect |
|---|---|---|---|
| `MAX_STEPS_SHOWN` | `lib/difftate/core/dispatch/model.py` | `8` | Checklist steps shown; older ones collapse to "…N earlier steps" |
| `REFRESH_S` | `lib/difftate/core/dispatch/model.py` | `3` | Seconds between progress note refreshes while the coding agent is quiet |
| `TEXT_MAX` | `lib/difftate/adapters/outbound/terminal/__init__.py` | `300` | Max characters of coding agent text per log line |
| `ANCHOR_MAX_LINES` | `lib/difftate/core/dispatch/prompt.py` | `20` | Lines of the commented code included per thread |

### Command line (`difftate --help`)

`difftate [<view>] [--base <branch>] [--open browser|nvim|both|none]` and `--cwd` (a folder of the repository); `difftate --guide` (the [viewer guide](docs/viewer-guide.md)); `difftate agent [<name>]`; `difftate share <file>` and `difftate import <file>` ([share](#share-with-another-reviewer)); `difftate stop`; `difftate status`. Who replies is the agent list's, not an option. `difftate-watch.py --help` lists the watcher process's own flag, which `difftate` passes it.

### Internal env vars (set by the watcher, don't set yourself)

| Variable | Purpose |
|---|---|
| `DT_RUN_DIR` | The run's folder, where `dt-reply` leaves the coding agent's answers (given to the coding agent) |

## How it works

1. Every second (`DT_INTERVAL`) the watcher lists the threads of each folder's review, on a loop of its own for each folder. A thread is **waiting** when it has a comment of yours (or another reviewer's) that no run has been sent yet (see [thread state](#review-api)).
2. Waiting threads → one run of the coding agent, in the background, with the prompt below. One review has **one run at a time**; comments that queue up during a run all go into the next one. Runs of different reviews (two worktrees) work at the same time.
3. While it runs, the watcher keeps polling; new threads get `🕒 Queued` within ~1s and go in the next run.
4. Before the run starts, the watcher posts a progress note on each of its threads (or reuses the thread's queued note). The watcher reads the coding agent's event stream and edits them with its steps while the run works. When the run ends (done, failed, or stopped by `difftate stop`: "⏹ Stopped"), the watcher writes each note's final line.
5. The coding agent answers each thread with `dt-reply <thread> "<answer>"`. That writes the answer into the run's folder (a temporary folder per run), and the watcher posts it as a reply. The coding agent never writes to the review itself.
6. `difftate stop` stops the watcher, every running coding agent and its child processes.

### What the coding agent gets

`lib/difftate/core/dispatch/prompt.py` builds the prompt as plain text, without notes or JSON metadata, so the coding agent doesn't need to read the review itself:

```
## The decisions behind the code: the review's commit messages (2), oldest first

Each commit from the base to the branch. Read them to know why the code is as it is.

### Commit 1
Fetch users by id

Chose one request per user over a batch endpoint: the API has none yet.

### Commit 2
Retry flaky gateway calls

## Reply to these threads (1)

### Thread 94beac30 — src/user.ts:42-44
Code:
<the commented lines>
reviewer: rename this to fetchUser
you: Should I also rename the test?        ← the coding agent's earlier reply
reviewer (new): yes

## Other threads (2) — context only

### Thread 824f35ef — src/api.ts:10 — open
Code:
<the commented lines>
reviewer: why is this retry here?
you: It handles flaky 502s from the gateway.

### Thread 5d1e07aa — general thread (not tied to a line) — dismissed
reviewer: should we cache users?
you: A cache would need invalidation on every write. Shall I add one?
reviewer: no, keep it simple
```

followed by the rules (reply with `dt-reply`, change code only when asked, never resolve). Each run starts a fresh agent session, so the commit messages are how the coding agent knows why code it didn't write is as it is: every commit from the base to the branch (`git log <base>..<branch>`), whatever the view you look at. A review with no commits yet has no such section. "Other threads" are every other thread of the review that isn't held, in full (every comment and reply, uncut, without notes): open, resolved and dismissed, each marked with its thread status, as context only. A question in one thread informs the answer in another ("this also fixes your comment on api.ts"), and a fix, preference or rejected suggestion in a resolved or dismissed thread is not undone or suggested again. A `held` thread is left out, earlier conversation included, and a run's reply to it is refused: difftate gives the run nothing of it until you submit it. So is a held comment on a resolved or dismissed thread. The run is sent only the waiting threads. It replies to those, and to another open thread only when what it does in this run also addresses it.

Coding agent invocation:
- Claude: `claude -p … [--model <model>] --settings <run sandbox> --output-format stream-json --verbose < /dev/null`
  - `--settings` lets `dt-reply` write to the run's folder, and keeps the coding agent out of difftate's folders (the repository's `<repo>/.git/difftate`, and the watcher's own folder, `~/.difftate`) and away from the one API token and the watcher's folder, so it can't resolve threads or edit notes. Its `sandbox.filesystem` part (`allowWrite` the run's folder, `denyWrite` the two folders, `denyRead` the token and the watcher's folder) binds the Bash tool when the sandbox is on; its `permissions.deny` rules (`Edit(//<folder>/**)`, `Read(//<path>)`) bind Claude's own file tools. It's added to your own settings for these runs only.
  - Dispatch posts replies only to threads that were open when the run started, whatever the coding agent writes into its folder.
- OpenCode: `opencode run … [--model <model>] --auto --format json < /dev/null`

`< /dev/null` matters: `opencode run` hangs waiting on stdin otherwise.

## Review API

The watcher (the latest Python, nothing else) serves the **review API** on `127.0.0.1`, for viewers and the progress notes: one watcher for the machine, on one port, with one token. Every API request needs the header `Authorization: Bearer <token>`, with the token from `~/.difftate/token` (readable only by you; a new one each start); `~/.difftate/api.json` gives the port and the pid. **Every request names its folder** (the checked-out folder it is about) as a query parameter, `?folder=<path>`, and may name a base, `&base=<branch>` (the folder's own base, the default branch for a new folder, when none is given). A request without a folder gets 400. The first request that names a checked-out folder adds it to what the watcher serves; a path that isn't in one gets 400. The only requests that name no folder are `POST /api/stop` (it stops the watcher) and the browser page's own files. Two worktrees each have their own review on the one watcher (detached at the same commit, they open the same review: on a detached HEAD the commit stands in for the branch, [ADR 0002](docs/adr/0002-a-review-on-the-base-branch-lasts-one-commit.md)). The same server serves the browser viewer: `/?launch=<code>&folder=<path>` trades a single-use launch code for its cookie, and the page, its scripts and its API calls use that cookie instead of the token (API calls only with the header `X-Difftate: page`, from the page's own origin), naming the folder the link carried.

| Request | What it does |
|---|---|
| `GET /api/review` | Start or reuse the review of the checked-out branch: `id`, `branch` and `base` (they change when the watcher follows another branch), `mode` and `held` (as `GET /api/mode`), and `folder`, the checked-out folder the watcher runs in (what a viewer passes to `GET /api/export` as `reply_folder`), and `warnings` about the review (each with an `id`, a `time` and a `text`; a `review-path.md` that can't be read as a review path is one, and it is gone from the next answer once the file is fixed) |
| `GET /api/view` | The view viewers show: `view` (`""` all changes, a commit such as `HEAD~2` for the commits after it, `HEAD` uncommitted, `staged`, `unstaged`) |
| `PUT /api/view` | Show another view: `view`. `difftate <view>` sends this, then opens the viewer itself: the watcher never opens one |
| `GET /api/changeset?view=<view>` | The review's changeset in a view (default: the one viewers show), from git: `view`, `base`, `commit` (where the branch left the base), `diff` (unified, new untracked files included) |
| `GET /api/review-path?view=<view>` | The review path the coding agent wrote (`review-path.md` in the folder, read at each request): `{"path": null}` with no file, when its frontmatter's `branch:` names another branch than the review's, and when the file is broken (the last two with a warning in `GET /api/review`); else its `stops` (the tree: `number`, `file`, `key`, `viewed`, `questions`, `side_files`, `children`), `skipped` and `not_on_the_path`. In a view (default: the one viewers show; `?view=` is all changes) the path is cut down to the view's files with their numbers kept, and `skipped` and `not_on_the_path` list the view's files only. Beside `path`, `run` says where the run that writes it stands: `null`, or `state` (`writing` or `failed`), `agent`, `step` and `why` |
| `POST /api/review-path` | Start a run that writes the review path, when the review has none that fits: `outcome` (`started`, `writing`, `there`, `no-changes` or `failed`) and `run`, as above. It sends no comment |
| `GET /api/threads?status=open&view=<view>` | List threads. With a view, each anchor's lines are where its code is in that view, and a thread whose code isn't in it has `inView: false` |
| `POST /api/threads` | Open a thread: `anchor` (`file`, `side` `old`/`new`, `startLine`, `endLine`, `code`; `null` for a general thread), `body`, `view` (the view its lines are in; default all changes) |
| `POST /api/threads/<id>/comments` | Add a comment: `kind` (`comment`, the default; `reply`; `queued` or `progress` for a note), `body` |
| `PATCH /api/notes/<id>` | Edit a note: `kind`, `body`. Anything that isn't a note gets 403; a note whose run has ended gets 409 |
| `PATCH /api/threads/<id>/status` | Set the thread status: `open`, `resolved` or `dismissed`. Answers `id`, `status` and `statusBy` |
| `GET /api/mode` | The review mode: `mode` (`live` or `batched`) and `held` (the ids of the threads with a held comment: the `held` ones, and `waiting`, `queued` or `working` ones with one) |
| `PUT /api/mode` | Change the review mode: `mode`. Answers as `GET /api/mode`, with `submitted`: the ids of the threads a change to `live` submitted (`[]` for none) |
| `GET /api/agent` | Who replies in this review: `agent` (its name), `source` (`review` for an override, else `repository` or `machine`) and `names` (the machine's agent list) |
| `PUT /api/agent` | Choose the agent for this review: `agent` (a name on the list, or `null`/`""` to clear it). Answers as `GET /api/agent`; 400, naming the list, for a name that isn't on it. A run in flight keeps its agent |
| `GET /api/export?thread=<id>&reply_folder=<folder>` | The [export](#export) of the review as `text/plain`; with a `reply_folder`, its reply command names that folder; with a `thread` (its id or its first 8 characters), only that thread (404 when the review has none, 400 when blank). Writes no event |
| `GET /api/share` | The review's open threads for [another reviewer](#share-with-another-reviewer): `shared`, the content of the file `difftate share` writes, and `leftOut`, the number of `resolved` and `dismissed` threads, `replies` and `notes` left out of it. Writes no event. 409 for threads an import would refuse |
| `POST /api/import` | Add a [shared file](#import-what-another-reviewer-shared) to a batched review: `shared` (its content). The threads and comments the review doesn't have yet are added, held. Answers the numbers of `threads` (new ones) and `comments` added, the `reviewers` they are from, how many comments are on a thread that isn't open (`closed`) and how many new threads are `outdated`. Refused, with nothing added: a file that isn't as `GET /api/share` gives it, or has a newer format (400); a live review, another branch's file, or ids that clash (409); more than 4 MiB (413; any other request, 1 MiB) |
| `POST /api/launch` | A link to the browser viewer on the review, with a single-use launch code: `url` |
| `POST /api/stop` | Stop the watcher (it answers first). `difftate stop` sends this. A run in flight ends failed "(the watcher stopped)". Names no folder |
| `POST /api/submit` | Submit a batched review: its held comments go to the coding agent as one run (queued while a run is busy), and no others. Answers as `PUT /api/mode`; `submitted: []` when nothing was held, and no run starts. With `thread` (a thread's full id), only that thread's held comments are sent: the review stays batched and the others stay held. Refused, with nothing submitted: a thread with no held comment (409), one the review doesn't have (404), a null or blank `thread` (400) |

Opening a thread, setting its status, changing the review mode, choosing the agent, importing and submitting take an optional `author`, which must be `reviewer`: anyone else gets 403. That enforces the review's rules for difftate's own callers; it isn't a security check (the token is).

Opening a thread, adding a comment and setting the thread status also take an optional `reviewer`: the **reviewer name**, which says which reviewer wrote the comment or changed the status (one line of text, at most 100 characters). Give each reviewing agent its own name, such as `security-bot`. Without one, the name is the repository's `git config user.name`, so your own viewers need nothing. The name is what the caller says: any token holder can give any name. Each comment comes back with its `by` (`null` for a note, or a comment or reply with no name): a reply's `by` is its **agent name** (a run's agent in the agent list, or the `dt-export --name` of a session), and its `via` says whether it came from a `run` or a `session`. Show `by` after `author`, never alone. Each thread with `statusBy`, the name of its last status change. The prompt shows the coding agent each comment's reviewer name, and the review history keeps it. Threads come back in difftate's own format:

```json
{"id": "…", "anchor": {"file": "app.py", "side": "new", "startLine": 2, "endLine": 2,
                       "code": "    return f'hello {name}'", "commit": "<sha>"},
 "outdated": false, "status": "open", "statusBy": null, "state": "replied",
 "comments": [{"id": "…", "author": "reviewer", "by": "security-bot", "kind": "comment", "body": "Why an f-string?", "time": "…"},
              {"id": "…", "author": "difftate", "by": null, "kind": "progress", "body": "✅ **Done** in 12s", "time": "…"},
              {"id": "…", "author": "agent", "by": null, "kind": "reply", "body": "It reads better.", "time": "…"}]}
```

The **thread state** of an open thread (`null` otherwise) is the one rule the watcher dispatches by:

| State | Meaning |
|---|---|
| `held` | The review is batched, and it has a held comment: a reviewer's comment that no run has been sent and no submit covers. It waits for you to submit. A thread a run is working on stays `working`, and one with an earlier submitted comment stays `waiting` or `queued`; `held: true` on the thread and the comment says it has one |
| `waiting` | It has a reviewer's comment that no run has been sent yet |
| `queued` | Waiting while a run handles other threads |
| `working` | The run in progress has it |
| `replied` | The coding agent spoke last, and every reviewer comment was sent to a run |
| `failed` | Its run ended with no reply to it. Its progress note says "no reply", and it isn't sent again until you comment |

**Review mode.** A folder's first review is `live`. A review you move to (another branch or base, or a new commit on a detached HEAD or on the base branch) takes the mode of the one the folder showed before it, unless you chose its own; it never takes another folder's, and this holds across a restart. A mode taken that way sends nothing: a review with a held comment stays `batched`. A review another served folder is showing keeps its own mode. The browser page says when the review under it changes, and which mode it is in. In a `live` review, each comment is dispatched as soon as you write it. In a `batched` review, each comment you (or a reviewing agent) write is held, and no run starts for it until you submit: then every held comment goes to the coding agent in one run, and nothing else does. A comment on a thread a run is working on is held too, and the run's reply doesn't answer it. What you have submitted still goes when you write again on its thread: the newer comment alone stays held. You can also submit one thread's held comments alone (`POST /api/submit` with its `thread`): the others stay held, and a new comment on it is held again. difftate gives no run a held thread, and refuses a run's reply to one. That is not a lock: difftate doesn't stop a coding agent from reading the review's files, and one with no sandbox can also call the review API. Changing a batched review to live submits every held comment. Changing a live one to batched leaves a run in progress alone, and holds every comment no run has been sent yet, those on the run's threads too. A comment on a resolved or dismissed thread isn't sent by any of these: it is held again when you open the thread. A reply from an agent session you gave an export makes a held thread `replied`, so a later submit doesn't send it. The mode, each change and each submit are kept in the review, so they survive a restart, and in the review history.

So a follow-up you write while the agent works on the same thread is answered in the next run ([#3](https://github.com/TripathyM/difftate/issues/3)). A comment from a separate reviewing agent (written through the review API, as a comment) counts as yours.

**Outdated threads**: when a thread is written, difftate stores a snapshot of the whole file in git's object database (`anchor.snapshot`). When the file changes, it diffs the snapshot against the file now: if only line numbers moved, the thread follows its code (line 12 becomes 15); if any of the thread's lines changed, the thread is `outdated` for good, and keeps the lines and `code` it was written on. Threads follow their code only between runs: while a run works, the watcher moves nothing and marks nothing outdated, so a file the agent changed and put back leaves its threads as they were; the first poll after the run decides on the file as the run left it. Old-side threads follow the file where the branch left the base. If the file changed since the viewer showed it, the thread is written on the version the viewer showed (the changeset's `versions`, sent back as `anchor.version`): it moves with its code to where it is now, or is outdated at once when that code changed. A viewer that sends no version gets a thread on the file now, outdated at once when its code isn't on those lines. An outdated thread is still dispatched when you comment on it: the prompt marks it outdated, with its original code.

## Your own viewer

For an editor difftate has no viewer for (VS Code, JetBrains, Zed…), tell your coding agent: "Run `difftate --guide`, then build me a difftate viewer for VS Code." `difftate --guide` prints the [viewer guide](docs/viewer-guide.md) of the difftate you have installed: the review API, difftate's capabilities, where to start, and how to check the viewer against `difftate demo` ([ADR 0010](docs/adr/0010-viewers-are-built-by-your-agent.md)). Run `difftate --open none` to start the watcher without a bundled viewer, then open your editor.

## The demo review

`difftate demo` makes a throwaway review with an example of each capability, to check a viewer against (the bundled ones, or one your own agent built; [ADR 0010](docs/adr/0010-viewers-are-built-by-your-agent.md)): threads on one line and on a range of lines, an outdated thread, a thread the coding agent replied in, a resolved thread, a viewed file, and a review path with stops, a key stop, a side file and a skipped file. It lives in one folder in the temporary folder, with a git repository, a difftate folder and a watcher of its own, so your own `~/.difftate` is never read or written. The review is [batched](#the-review): your comments are held and no run starts until you submit; its agent list names one agent whose command does nothing, so a submitted run ends with no reply. It prints how to open your editor on it (`DIFFTATE_HOME` set to the demo's difftate folder) and how to remove it; running it again replaces the earlier demo.

## Tests

```bash
python3 tests/run.py         # the full suite, tests side by side (-j: how many at once)
python3 tests/run.py fast    # what a Lua-only change needs: the Neovim viewer's tests
```

`tests/run.py` (standard library only) runs one test at a time in each of its workers (one per CPU, at most 8) and lists the slowest; it takes module, class or test names too (`python3 tests/run.py test_watcher.WatcherTest`). `python3 -m unittest discover -s tests -v` still runs the same tests one after another.

`tests/test_watcher.py` makes a temporary git repository and a temporary `DIFFTATE_HOME`, starts the real watcher with the `difftate` program and a fake coding agent (`tests/fake_agent.py`, named in the temporary agent list), and drives it through the review API; `tests/test_one_watcher.py` covers the one watcher: starting and stopping it, naming folders, and two worktrees on it. Nothing in the tests touches your own `~/.difftate` or a watcher running there. `tests/test_review_api.py` runs a scripted review through every review API route and compares each answer with `tests/fixtures/review_api_script.json`. The core's tests (`tests/test_core_*.py`) need no repository and no process. `tests/test_core_boundary.py` checks that the core imports no technology, and that only `main.py` wires adapters to the core: an adapter imports the core and itself, never another adapter (one named exception: the history files share the local store's event line format). `tests/test_demo.py` runs `difftate demo` with a temporary `HOME` and temporary folder, reads the demo through its watcher's review API, and checks with an audit hook that a difftate folder of the reviewer's is never touched. `tests/test_viewer_guide.py` runs `difftate --guide` outside a repository and checks that it prints `docs/viewer-guide.md`, with every route of the released transcript named. `tests/test_stores.py` runs one test suite against every store (memory and local). `tests/test_neovim_viewer.py` starts the watcher, then a headless Neovim with only the plugin and gitsigns (`tests/nvim/init.lua`; never your own config, as HOME and the XDG folders are temporary), and drives it as the reviewer does; it needs `nvim` 0.10 or later and `DIFFTATE_TEST_GITSIGNS` set to a gitsigns.nvim checkout, and skips without (`DIFFTATE_TEST_GITSIGNS=~/.local/share/nvim/lazy/gitsigns.nvim` uses LazyVim's, read only). CI (`.github/workflows/ci.yml`) runs them with `tests/run.py` on the latest Python, runs the Neovim viewer's tests with Neovim and gitsigns installed, on every push and pull request.

## Troubleshooting

| Symptom | Check |
|---|---|
| No progress note appears | The watcher's log (`~/.difftate/log`) for `could not post the progress note on thread …`; is the watcher still running (`difftate`)? |
| Coding agent never finishes | Run the coding agent's command by hand with `< /dev/null`; look for auth or stdin hangs |
| Wrong diff shown | Check the view (the browser's view picker, `GET /api/view`); rerun `difftate <view>` |
| Answer from the wrong model | Check the `Model:` line; set `model` on the agent in `agents.toml` |
| Thread ignored | Its thread state is `replied` or `failed` (`GET /api/threads`): comment again to re-trigger |

## Roadmap

Planned work and known bugs are tracked in [GitHub issues](https://github.com/TripathyM/difftate/issues).

## License

MIT, see [LICENSE](LICENSE).
