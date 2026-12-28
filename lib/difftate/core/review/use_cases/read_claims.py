"""Reading the claims: the verifier's checklist for the change, from the text
of desk-check.md as it is now, each claim marked Stale when its code changed
after the verified commit."""
from __future__ import annotations

from dataclasses import replace
from typing import Optional

from ...changes.ports import ForReadingTheCode
from ..claims import Claims, parse


def read_claims(code: ForReadingTheCode) -> Optional[Claims]:
    """The claims of the folder's desk-check.md; None when there is none. The
    text is read each time, so a rewrite shows on the next call. Raises
    CouldNotRead when the file can't be read, and BadClaims when it can't be
    read as claims."""
    text = code.claims_text()
    if text is None:
        return None
    claims = parse(text)
    since = code.changes_since(claims.commit)
    claims = claims.with_stale(None if since is None else since.files)
    return replace(claims, commits_behind=None if since is None else since.commits,
                   checked_out=code.checked_out_branch(), tracked=code.claims_tracked())
