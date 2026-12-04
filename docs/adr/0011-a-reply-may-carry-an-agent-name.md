---
status: accepted
---

# A reply may carry an agent name

Ticket: #326. Several agent sessions can reply on one review, and every reply showed only as "Coding agent". Core Rule 1 said only a reviewer has a name. It is now wider: a reviewer's comment or a coding agent's reply may carry a name; a note never does. The name goes in the same `by` field as a reviewer name, with the same checks (one line, at most 100 characters), and `author` keeps the role. A run's replies carry the run's name in the agent list; an exported session's replies carry the name the reviewer gave `dt-export --name`, passed through `dt-reply --by`. Each reply also records where it came from, `via: "run" | "session"`, for later review stats. Every viewer and the export show the role before the name ("agent opus", "reviewer security-bot"), never the bare name.

## Considered options

- **A new `agent` field** beside `by`. Two name fields, and stats would read both.
- **The session names itself.** Agents pick inconsistent names (`claude`, `Claude Code`, `cc-1`), useless for stats.
- **A generated default name** (`session-3`). It looks like data but says nothing a week later.
- **Checks against spoofing** (refuse an agent name a reviewer used). An extra lookup that still fails when the reviewer uses the name later; showing the role first, and the API token, are the protection.
- **The run id instead of `via`.** A reply already sits in its run's events; stats need only run vs session.

## Consequences

- The thread state and the export's "needs an answer" don't change: any reply answers a thread, whatever its name.
- An outside viewer that shows "reviewer <by>" without checking `author` would mislabel a reply; the guide always put `by` next to `author`.
- Replies written before agent names stay unnamed: nothing is backfilled.
