# difftate

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for TripathyM/difftate, used through the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

## Trying difftate by hand

Never try difftate on the reviewer's own difftate folder (`~/.difftate`) or their running watcher. Its review history keeps every comment for good: names like "Tester" from scratch repositories are in it now (#329). Check a viewer on `difftate demo`: it has a difftate folder of its own. For any other trial, make a new folder in `$TMPDIR` and set `DIFFTATE_HOME` to it for every `difftate` command and editor you start. When done, run `difftate stop` with the same `DIFFTATE_HOME`. Tests do the same. CI fails a run that makes `~/.difftate`.
