"""Seam: the core use case "read the claims" (GLOSSARY.md, Claim), with a
fake code reader.

A verifier writes desk-check.md in the checked-out folder, in the shape
docs/desk-check-format.md states. The code reader hands the core its text (or
none), whether git tracks it, and what changed since a commit; the core reads
the claims out of the text and says which are Stale.
"""
import os
import sys
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core_fakes import FakeCode  # noqa: E402
from difftate.core.changes.model import ChangesSince  # noqa: E402
from difftate.core.review.claims import BadClaims, Claim, CodeRef, Proof  # noqa: E402
from difftate.core.review.claims import Summary  # noqa: E402
from difftate.core.review.rendering import summary_line  # noqa: E402
from difftate.core.review.use_cases.read_claims import read_claims  # noqa: E402

# The example of docs/desk-check-format.md
CLAIMS = textwrap.dedent("""\
    # Desk check

    Branch: feature/magic-link
    Commit: 3f2a9c1
    Report: /tmp/desk-checks/42/report.html
    Desk check: 1 VERIFIED, 1 OPEN, 1 FAILED

    ## Magic link logs the user in
    AC: 1 (S1, S2)
    Source: "A user can log in with a link sent by email" (ticket, acceptance 1)
    Result: VERIFIED
    Code: `src/auth/magic_link.py:10-48,90`, `src/auth/routes.py`
    Thumbnail: /tmp/desk-checks/42/login.png

    - PASS: `tests/test_magic_link.py`, 4 tests
    - PASS: the e2e login flow, [video](/tmp/desk-checks/42/login.webm)
    - MODEL-OK: the expiry check reads right

    ## An expired link shows an error
    AC: 2 (S3)
    Source: "An expired link says so" (ticket, acceptance 2)
    Result: OPEN

    - NOT RUN: the e2e expiry case, as the e2e setup can't move the clock
    - QUESTION: should an expired link send a new one?

    ## Each link works once
    AC: 3
    Source: "A link can't be used twice" (ticket, acceptance 3)
    Result: FAILED
    Code: `src/auth/magic_link.py:50-60`

    - FAIL: the second use logs in again
    - MODEL-DOUBT: the token is never marked used
    """)


def code_with(claims, since=None, **kwargs):
    """A code reader on the branch feature/magic-link with <claims> as desk-check.md, and <since>
    ({commit: ChangesSince}) what changed since a commit; by default nothing since 3f2a9c1."""
    code = FakeCode({"app.py": "x = 1\n"}, claims=claims,
                    since={"3f2a9c1": ChangesSince((), 0)} if since is None else since, **kwargs)
    code.checked_out_as = "feature/magic-link"
    return code


class ReadingTheClaims(unittest.TestCase):
    def test_the_example_is_the_one_docs_claims_format_md_shows(self):
        with open(os.path.join(ROOT, "docs", "desk-check-format.md"), encoding="utf-8") as f:
            doc = f.read()

        self.assertEqual(doc.split("```markdown\n", 1)[1].split("```\n", 1)[0], CLAIMS)

    def test_with_no_claims_md_there_are_no_claims(self):
        self.assertIsNone(read_claims(code_with(None)))

    def test_it_reads_the_branch_commit_report_and_each_claim_with_its_source_result_code_and_proofs(self):
        claims = read_claims(code_with(CLAIMS))

        self.assertEqual((claims.branch, claims.commit, claims.report),
                         ("feature/magic-link", "3f2a9c1", "/tmp/desk-checks/42/report.html"))
        self.assertEqual(claims.claims[0], Claim(
            1, "Magic link logs the user in", '"A user can log in with a link sent by email" (ticket, acceptance 1)',
            "VERIFIED",
            (Proof("PASS", "`tests/test_magic_link.py`, 4 tests"),
             Proof("PASS", "the e2e login flow, [video](/tmp/desk-checks/42/login.webm)"),
             Proof("MODEL-OK", "the expiry check reads right")),
            code=(CodeRef("src/auth/magic_link.py", ((10, 48), (90, 90))), CodeRef("src/auth/routes.py", ())),
            thumbnail="/tmp/desk-checks/42/login.png", ac=1, scenarios=("S1", "S2")))
        self.assertEqual([(c.number, c.result, [p.verdict for p in c.proofs]) for c in claims.claims[1:]],
                         [(2, "OPEN", ["NOT RUN", "QUESTION"]), (3, "FAILED", ["FAIL", "MODEL-DOUBT"])])
        self.assertEqual(claims.claims[1].proofs[0].text, "the e2e expiry case, as the e2e setup can't move the clock")

    def test_each_entry_s_ac_line_gives_its_ac_number_and_the_scenarios_its_proofs_cover(self):
        claims = read_claims(code_with(CLAIMS))

        self.assertEqual([(c.ac, c.scenarios, c.label) for c in claims.claims],
                         [(1, ("S1", "S2"), "AC 1"), (2, ("S3",), "AC 2"), (3, (), "AC 3")])

    def test_an_entry_with_no_ac_line_is_named_by_its_place(self):
        text = CLAIMS.replace("AC: 2 (S3)\n", "").replace("AC: 3\n", "").replace("## Each link works once", "## Not in the ACs: a retry button")

        claims = read_claims(code_with(text))

        self.assertEqual([(c.ac, c.label, c.title) for c in claims.claims[1:]],
                         [(None, "Entry 2", "An expired link shows an error"), (None, "Entry 3", "Not in the ACs: a retry button")])


def stale(claims):
    return [c.number for c in claims.claims if c.stale]


class Stale(unittest.TestCase):
    """A claim is Stale when its code changed after the verified commit:
    `git diff --name-only <verified>..HEAD`."""

    def test_with_nothing_changed_since_the_verified_commit_no_claim_is_stale(self):
        claims = read_claims(code_with(CLAIMS))

        self.assertEqual((stale(claims), claims.commits_behind), ([], 0))

    def test_a_claim_is_stale_when_a_file_its_code_line_names_changed(self):
        claims = read_claims(code_with(CLAIMS, since={"3f2a9c1": ChangesSince(("src/auth/routes.py",), 2)}))

        # 1 names routes.py; 2 names no code and a file that is no test changed; 3 names only magic_link.py
        self.assertEqual((stale(claims), claims.commits_behind), ([1, 2], 2))

    def test_a_claim_with_no_code_line_is_not_stale_when_only_tests_changed(self):
        tests = ("tests/test_magic_link.py", "src/auth/routes.test.ts", "pkg/auth_test.go", "spec/login_spec.rb")

        claims = read_claims(code_with(CLAIMS, since={"3f2a9c1": ChangesSince(tests, 1)}))

        self.assertEqual(stale(claims), [])

    def test_when_git_does_not_know_the_verified_commit_every_claim_is_stale(self):
        claims = read_claims(code_with(CLAIMS, since={}))

        self.assertEqual((stale(claims), claims.commits_behind), ([1, 2, 3], None))


class TheSummary(unittest.TestCase):
    """How many ACs are VERIFIED, FAILED, OPEN and Stale, each counted once:
    a VERIFIED whose code changed is Stale; a FAILED or OPEN counts by its
    result, Stale or not."""

    def test_with_nothing_changed_each_counts_by_its_result(self):
        summary = read_claims(code_with(CLAIMS)).summary

        self.assertEqual(summary, Summary(verified=1, failed=1, open=1, stale=0))

    def test_a_verified_whose_code_changed_counts_as_stale_and_a_stale_open_stays_open(self):
        claims = read_claims(code_with(CLAIMS, since={"3f2a9c1": ChangesSince(("src/auth/routes.py",), 2)}))

        self.assertEqual(claims.summary, Summary(verified=0, failed=1, open=1, stale=1))

    def test_when_git_does_not_know_the_verified_commit_every_verified_is_stale(self):
        summary = read_claims(code_with(CLAIMS, since={})).summary

        self.assertEqual(summary, Summary(verified=0, failed=1, open=1, stale=1))

    def test_another_branch_s_desk_check_has_no_summary(self):
        code = code_with(CLAIMS)
        code.checked_out_as = "feature/other"

        self.assertIsNone(read_claims(code).summary)

    def test_its_line_names_the_four_counts_in_one_order_zeros_too(self):
        self.assertEqual(summary_line(Summary(verified=4, failed=0, open=0, stale=0)),
                         "4 VERIFIED · 0 FAILED · 0 OPEN · 0 Stale")


class WhereTheClaimsAre(unittest.TestCase):
    def test_claims_for_the_branch_checked_out_are_not_for_another_branch(self):
        claims = read_claims(code_with(CLAIMS))

        self.assertEqual((claims.checked_out, claims.another_branch), ("feature/magic-link", False))

    def test_claims_for_another_branch_than_the_one_checked_out_say_so(self):
        code = code_with(CLAIMS)
        code.checked_out_as = "feature/other"

        claims = read_claims(code)

        self.assertEqual((claims.checked_out, claims.another_branch), ("feature/other", True))

    def test_they_say_whether_git_tracks_claims_md(self):
        self.assertFalse(read_claims(code_with(CLAIMS)).tracked)
        self.assertTrue(read_claims(code_with(CLAIMS, claims_tracked=True)).tracked)

    def test_a_rewritten_file_shows_on_the_next_read(self):
        code = code_with(CLAIMS)
        read_claims(code)

        code.claims = CLAIMS.replace("Result: OPEN", "Result: VERIFIED")

        self.assertEqual(read_claims(code).claims[1].result, "VERIFIED")


class OutOfShape(unittest.TestCase):
    """A file that can't be read as claims raises BadClaims, naming the problem and its line."""

    def problem(self, text):
        with self.assertRaises(BadClaims) as raised:
            read_claims(code_with(text))
        return str(raised.exception)

    def test_with_no_branch_or_no_commit(self):
        self.assertIn("Branch:", self.problem(CLAIMS.replace("Branch: feature/magic-link\n", "")))
        self.assertIn("Commit:", self.problem(CLAIMS.replace("Commit: 3f2a9c1\n", "")))

    def test_a_claim_with_no_result_or_a_result_it_does_not_know(self):
        self.assertIn('line 8: "Magic link logs the user in" has no Result:',
                      self.problem(CLAIMS.replace("Result: VERIFIED\n", "")))
        self.assertIn('line 11: "Result: DONE" is not one of VERIFIED, FAILED, OPEN',
                      self.problem(CLAIMS.replace("Result: VERIFIED", "Result: DONE")))

    def test_a_proof_with_a_verdict_it_does_not_know(self):
        self.assertIn('line 17: "- OK: the expiry check reads right" has no verdict of PASS, FAIL',
                      self.problem(CLAIMS.replace("- MODEL-OK:", "- OK:")))

    def test_a_proof_not_run_with_no_reason(self):
        self.assertIn('line 24: NOT RUN needs a reason',
                      self.problem(CLAIMS.replace("- NOT RUN: the e2e expiry case, as the e2e setup can't move the clock",
                                                  "- NOT RUN:")))

    def test_a_commit_that_is_no_sha(self):
        self.assertIn('line 4: "Commit: HEAD" is not a commit\'s sha',
                      self.problem(CLAIMS.replace("Commit: 3f2a9c1", "Commit: HEAD")))

    def test_a_code_line_that_names_no_file_in_backticks(self):
        self.assertIn('line 12: "Code: src/auth/routes.py" names no file in backticks',
                      self.problem(CLAIMS.replace("Code: `src/auth/magic_link.py:10-48,90`, `src/auth/routes.py`",
                                                  "Code: src/auth/routes.py")))

    def test_an_ac_line_that_is_no_number_or_has_empty_scenarios(self):
        self.assertIn('line 9: "AC: one" is not AC: <n> or AC: <n> (<scenario>, ...)',
                      self.problem(CLAIMS.replace("AC: 1 (S1, S2)", "AC: one")))
        self.assertIn('line 9: "AC: 1 ()" is not AC: <n>',
                      self.problem(CLAIMS.replace("AC: 1 (S1, S2)", "AC: 1 ()")))
        self.assertIn('line 9: "AC: 1 (S1 S2)" is not AC: <n>',
                      self.problem(CLAIMS.replace("AC: 1 (S1, S2)", "AC: 1 (S1 S2)")))

    def test_a_second_ac_line_in_an_entry(self):
        self.assertIn('line 10: "AC: 4" is a second AC: line',
                      self.problem(CLAIMS.replace("AC: 1 (S1, S2)\n", "AC: 1 (S1, S2)\nAC: 4\n")))

    def test_a_heading_in_a_code_block_and_text_between_proofs_are_text(self):
        text = CLAIMS.replace("- MODEL-DOUBT: the token is never marked used\n",
                              "- MODEL-DOUBT: the token is never marked used\n\nA note.\n\n```\n## not a claim\n```\n")

        self.assertEqual(len(read_claims(code_with(text)).claims), 3)


if __name__ == "__main__":
    unittest.main()
