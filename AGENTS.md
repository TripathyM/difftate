# difftate

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for TripathyM/difftate, used through the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

## New worktrees

Make a worktree with [worktrunk](https://github.com/max-sixty/worktrunk), from the main checkout, never with `git worktree add`:

```sh
wt switch --create <branch> --base origin/main --path ../difftate-worktrees/<branch> --no-cd
```

Always give `--path`: without it, the worktree goes beside the repository. The new worktree needs the agent skills, which git ignores. If your worktrunk config doesn't copy ignored files, run `wt step copy-ignored` in the worktree. `bin/setup` downloads the skills instead: it is for a fresh clone, which has no checkout to copy from.
