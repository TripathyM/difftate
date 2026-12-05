"""The claims (GLOSSARY.md, Claim): a verifier's checklist of the behaviours
the change should have, each with its source, its proofs and its result, read
out of the text of desk-check.md.

The text has the shape docs/desk-check-format.md states: `Branch:`, `Commit:`
and an optional `Report:` line before the first `##` heading, then a `##`
heading per claim with its `Source:`, `Result:`, `Code:` and `Thumbnail:`
lines and a list item per proof (`- PASS: …`). A heading inside a fenced code
block is text.

Pure: it reads text and knows no files and no git.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Collection, List, Optional, Set, Tuple

from .review_path import _file_of, _headings, _ranges_of

RESULTS = ("VERIFIED", "FAILED", "OPEN")
VERDICTS = ("PASS", "FAIL", "QUESTION", "NOT RUN", "MODEL-OK", "MODEL-DOUBT")
CLAIM = re.compile(r"^## +(.*\S) *$")
KEY = re.compile(r"^(Branch|Commit|Report|AC|Source|Result|Code|Thumbnail): *(.*?) *$")
# An AC line's value: the AC's number, and the scenarios its proofs cover: 2 (S1, S3)
AC = re.compile(r"^(\d+)(?: *\( *([^\s,()]+(?: *, *[^\s,()]+)*) *\))?$")
LIST_ITEM = re.compile(r"^[-*] ")
PROOF = re.compile(r"^[-*] +([A-Z][A-Z -]*?) *: *(.*?) *$")
CODE = re.compile(r"`([^`]+)`")
LINK = re.compile(r"\]\(([^()\s]+)\)")  # a markdown link's target: [video](/tmp/run/login.webm)
SHA = re.compile(r"^[0-9a-fA-F]{4,64}$")  # a commit, full or short: not a branch or HEAD
# A test file: in a test folder, or named as test frameworks name them (test_x.py, x_test.go, x.test.ts, x_spec.rb)
TEST_FILE = re.compile(r"(^|/)(tests?|spec|specs|__tests__)/|(^|/)test_[^/]*$|[_.](test|spec)\.[^/]+$")


class BadClaims(Exception):
    """The text can't be read as claims. str(e) names the problem, with its line."""


@dataclass(frozen=True)
class Proof:
    """One piece of evidence for a claim: its verdict (one of VERDICTS) and
    what was checked (markdown; for NOT RUN, why it wasn't)."""
    verdict: str
    text: str


@dataclass(frozen=True)
class CodeRef:
    """A file a claim is about, with the (first, last) lines of the new file
    it names; none for the whole file."""
    file: str
    ranges: Tuple[Tuple[int, int], ...] = ()


@dataclass(frozen=True)
class Claim:
    """One behaviour the change should have: its number (its place in the
    file, from 1), its title, its source (the ticket line it comes from, ""
    for none), its result (one of RESULTS) and its proofs. <code>: the files
    it is about, none when the verifier named none; <thumbnail>: the path of
    the one picture the verifier picked, None for none. <stale>: the code
    changed after the verified commit, so the result may no longer hold.
    <ac>: the number its AC: line gives, None for none; <scenarios>: the
    scenarios that line says its proofs cover."""
    number: int
    title: str
    source: str
    result: str
    proofs: Tuple[Proof, ...] = ()
    code: Tuple[CodeRef, ...] = ()
    thumbnail: Optional[str] = None
    stale: bool = False
    ac: Optional[int] = None
    scenarios: Tuple[str, ...] = ()

    @property
    def label(self) -> str:
        """What a viewer calls it: "AC 2" by its AC: line, "Entry 4" by its place without one."""
        return f"AC {self.ac}" if self.ac is not None else f"Entry {self.number}"


@dataclass(frozen=True)
class Summary:
    """How the desk check stands: how many ACs hold (VERIFIED, code
    unchanged), FAILED, OPEN, and are Stale (VERIFIED, code changed). Each
    AC counts once: a Stale FAILED or OPEN counts by its result."""
    verified: int
    failed: int
    open: int
    stale: int

    def __str__(self) -> str:
        return (f"{self.verified} VERIFIED · {self.failed} FAILED · "
                f"{self.open} OPEN · {self.stale} Stale")


@dataclass(frozen=True)
class Claims:
    """The claims of desk-check.md, verified on <commit> of <branch>. <report>:
    the path of the verifier's full report, None for none.

    What the core adds from git: <commits_behind>, how many commits the
    checked-out HEAD is past <commit> (None when git doesn't know the
    commit); <checked_out>, the branch checked out now; <tracked>, whether git
    tracks desk-check.md (it should never be committed)."""
    branch: str
    commit: str
    claims: Tuple[Claim, ...]
    report: Optional[str] = None
    commits_behind: Optional[int] = None
    checked_out: Optional[str] = None
    tracked: bool = False

    def with_stale(self, changed: Optional[Collection[str]]) -> "Claims":
        """The same claims, each marked Stale when <changed> (the files changed
        since the verified commit; None when git doesn't know it: then every
        claim) has a file its Code: line names, or, with no Code: line, any
        file that is no test."""
        def is_stale(claim: Claim) -> bool:
            if changed is None:
                return True
            if claim.code:
                return any(ref.file in changed for ref in claim.code)
            return any(not is_test_file(f) for f in changed)

        return replace(self, claims=tuple(replace(c, stale=is_stale(c)) for c in self.claims))

    def media(self) -> Set[str]:
        """The paths of the media the claims name: each Thumbnail:, and each
        markdown link in a proof's text. Only these may be served."""
        named = {c.thumbnail for c in self.claims if c.thumbnail}
        return named | {link for c in self.claims for p in c.proofs for link in LINK.findall(p.text)}

    def find(self, title: str, proof: Optional[Proof] = None) -> Optional[Tuple[Claim, Optional[int]]]:
        """The claim titled <title>, and the place (from 1) of its proof whose
        text is <proof>'s, each markdown link's target removed (None for no
        <proof>): a verifier rerun writes its media to new paths. None when
        the claim or the proof is gone (GLOSSARY.md, Outdated)."""
        claim = next((c for c in self.claims if c.title == title), None)
        if claim is None or proof is None:
            return None if claim is None else (claim, None)
        place = next((n for n, p in enumerate(claim.proofs, 1)
                      if without_link_targets(p.text) == without_link_targets(proof.text)), None)
        return None if place is None else (claim, place)

    @property
    def summary(self) -> Optional[Summary]:
        """The four counts; None for another branch's desk check, whose
        results are hidden."""
        if self.another_branch:
            return None
        results = [(c.result, c.stale and c.result == "VERIFIED") for c in self.claims]
        return Summary(verified=results.count(("VERIFIED", False)), failed=results.count(("FAILED", False)),
                       open=results.count(("OPEN", False)), stale=results.count(("VERIFIED", True)))

    @property
    def another_branch(self) -> bool:
        """The claims were verified on a branch that is not the one checked out."""
        return self.checked_out != self.branch


def parse(text: str) -> Claims:
    """The claims written in <text>. Raises BadClaims for no Branch: or no
    Commit: line, a Commit: that is no sha, a claim with no Result: or one it
    doesn't know, an AC: line out of shape or a second one, a Code: line with no file in backticks, and a list
    item under a claim that is no proof: a verdict it doesn't know, or NOT RUN
    with no reason."""
    head = {}
    claims: List[Claim] = []
    at_heading: List[int] = []  # the line of each claim's heading
    headings = _headings(text)
    first_line = len(text.splitlines()) - len(headings) + 1  # the frontmatter is not in <headings>
    for at, (heading, line) in enumerate(headings, first_line):
        stripped = line.strip()
        if heading is not None and CLAIM.match(heading):
            claims.append(Claim(len(claims) + 1, CLAIM.match(heading)[1], "", ""))
            at_heading.append(at)
            continue
        key = KEY.match(stripped) if heading is None else None
        if not claims:
            if key and key[1] == "Commit" and not SHA.match(key[2]):
                raise BadClaims(f'line {at}: "{stripped}" is not a commit\'s sha')
            if key:
                head[key[1]] = key[2]
        elif key:
            if key[1] == "Result" and key[2] not in RESULTS:
                raise BadClaims(f'line {at}: "{stripped}" is not one of {", ".join(RESULTS)}')
            if key[1] == "AC" and not AC.match(key[2]):
                raise BadClaims(f'line {at}: "{stripped}" is not AC: <n> or AC: <n> (<scenario>, ...)')
            if key[1] == "AC" and claims[-1].ac is not None:
                raise BadClaims(f'line {at}: "{stripped}" is a second AC: line')
            if key[1] == "Code" and not CODE.search(key[2]):
                raise BadClaims(f'line {at}: "{stripped}" names no file in backticks')
            claims[-1] = _with_key(claims[-1], key[1], key[2])
        elif heading is None and LIST_ITEM.match(stripped):
            proof = PROOF.match(stripped)
            if not proof or proof[1] not in VERDICTS:
                raise BadClaims(f'line {at}: "{stripped}" has no verdict of {", ".join(VERDICTS)}')
            if proof[1] == "NOT RUN" and not proof[2]:
                raise BadClaims(f"line {at}: NOT RUN needs a reason")
            claims[-1] = replace(claims[-1], proofs=claims[-1].proofs + (Proof(proof[1], proof[2]),))
    for name in ("Branch", "Commit"):
        if not head.get(name):
            raise BadClaims(f"no {name}: line before the first AC")
    for claim, at in zip(claims, at_heading):
        if not claim.result:
            raise BadClaims(f'line {at}: "{claim.title}" has no Result:')
    return Claims(head["Branch"], head["Commit"], tuple(claims), report=head.get("Report"))


def _with_key(claim: Claim, key: str, value: str) -> Claim:
    if key == "Source":
        return replace(claim, source=value)
    if key == "Result":
        return replace(claim, result=value)
    if key == "AC":
        number, scenarios = AC.match(value).groups()
        return replace(claim, ac=int(number), scenarios=tuple(s.strip() for s in scenarios.split(",")) if scenarios else ())
    if key == "Thumbnail":
        return replace(claim, thumbnail=value)
    if key == "Code":
        refs = tuple(CodeRef(_file_of(t), _ranges_of(t)) for t in CODE.findall(value))
        return replace(claim, code=claim.code + refs)
    return claim


def without_link_targets(text: str) -> str:
    """<text> with each markdown link's target removed: [video](x.webm) is [video]."""
    return LINK.sub("]", text)


def is_test_file(path: str) -> bool:
    """Whether <path> is a test, by its folder or its name."""
    return bool(TEST_FILE.search(path))
