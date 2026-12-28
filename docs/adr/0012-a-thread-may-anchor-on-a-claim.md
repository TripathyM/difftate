---
status: accepted
---

> Amended by #375 on the claims pilot branch: `claims.md` is now `desk-check.md`, a claim an AC entry, and the API names were renamed in place (`claimAnchor` is `acAnchor`, `GET /api/claims` is `GET /api/desk-check`), a break of ADR 0010 the reviewer chose while nothing outside the branch reads them. The review history keeps the `claimAnchor` key.

# A thread may anchor on a claim

Spec: #355. The reviewer reads the verifier's claims in the Claims tab and has questions about a claim, one of its proofs, or a spot in a screenshot. Until now a thread could point only at code, so the question lost what it was about. A **Thread** now has one of two anchors: a **code anchor** (a file, a side, a line range, as before) or a **claim anchor** (a claim, and optionally one of its proofs). Everything else about a thread is unchanged: its status and state, runs, batched mode, the export and agent names (ADR 0011). The coding agent answers a claim thread in the normal loop, with the claim's context in its prompt.

A claim anchor keeps a copy of what the reviewer saw: the verified commit, the claim's title, source and result, and the proof's verdict and text. A claim thread finds its claim again by the claim's title in the current `claims.md`, then its proof by the proof's text with each markdown link's target removed (`[video](path)` compares as `[video]`), because each verifier run writes its media to new paths. A claim thread is **Outdated** when that title or proof text is no longer in `claims.md`, or `claims.md` is gone. A Stale claim doesn't make its threads Outdated. Outdated is worked out from the current `claims.md` each time threads are listed. It is not an event, because `claims.md` is read at each request.

The name for the reviewer's marked picture (a box on a screenshot or a video frame) is not chosen here; it is chosen with that later slice: **Marked picture** (GLOSSARY.md, #358).

## Considered options

- **A new aggregate, "Claim question".** It copies the whole loop (status, runs, replies, export) for one new kind of anchor.
- **A general thread that quotes the claim** (#352). The anchor exists only as text: the thread can't be placed again, marked Outdated, or tell the agent what the reviewer pointed at.
- **Finding a claim by its number.** A reordered `claims.md` points the thread at the wrong claim.
- **An `Id:` line in the claims format.** One more thing the verifier must write and keep stable; the title is enough to find a claim.
- **A Stale claim makes its threads Outdated.** A one-line fix would mark every claim conversation Outdated, though the evidence the reviewer asked about did not change.

## Consequences

- In the review API a claim thread keeps `anchor: null` and gains `claimAnchor`, so an older viewer shows it as a general thread. The API only grows (ADR 0010).
- The thread event in the review (ADR 0004) records the claim anchor; the review history keeps claim threads like any thread.
- Nothing changes a thread's status on its own: a rewritten `claims.md` can make a thread Outdated, never resolved.
