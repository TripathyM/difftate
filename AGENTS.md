# difftate

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for TripathyM/difftate, used through the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

## Trying difftate by hand

Never against the reviewer's own difftate folder (`~/.difftate`) or their running watcher: its review history keeps every comment, and names like "Tester" from a scratch repository end up in it for good (#329). Check a viewer on `difftate demo`, which has a difftate folder of its own. Any other trial sets `DIFFTATE_HOME` to a new folder in `$TMPDIR` for every `difftate` command and editor it starts, and runs `difftate stop` with it when done. Tests do the same; CI fails a run that makes `~/.difftate`.
