"""The Claims tab of the browser view (#345, spec #342): the verifier's claims (GLOSSARY.md, Claim), problems
first, with their proofs, thumbnails and code, and the claims named in a file's header (the models of
web/page.js, from web/claims.js). Node runs them, with answers shaped like the released transcript."""
import json
import shutil
import unittest

from browser import DOCUMENT, answers, changed, released, run_js

# The released transcript's claims: 1 VERIFIED on app.py with a thumbnail, 2 OPEN with no code
CLAIMS = released("GET", "/api/desk-check", lambda a: a["deskCheck"] and a["deskCheck"]["commitsBehind"] == 0)
NO_CLAIMS = {"deskCheck": None, "problem": None}


def claim(number, result, stale=False, **more):
    """A claim as GET /api/desk-check gives it."""
    return dict({"number": number, "title": f"Claim {number}", "source": "", "result": result, "stale": stale,
                 "proofs": [], "code": [], "thumbnail": None, "ac": None}, **more)


def with_claims(*items, **head):
    """GET /api/desk-check's answer with <items>, verified on the branch checked out unless <head> says else."""
    return {"problem": None, "deskCheck": dict(CLAIMS["deskCheck"], items=list(items), **head)}


def page_with(claims=CLAIMS, files=("app.py", "lib.py")):
    """A poll's answers with the claims answer <claims>, for a changeset of <files>."""
    return answers(claims=claims, threads=[],
                   changeset=dict(released("GET", "/api/changeset"), diff="".join(changed(f) for f in files)))


# A page with a poll's <answers>, opened on the tab the address names; page() is its model
PAGE = """
import * as st from "{STATE}";
let s = st.polled(st.initialState(ADDRESS), ANSWERS);
const page = () => m.pageModel(s);
const body = () => page().body;"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class Pages(unittest.TestCase):
    def page(self, show, given=None, address=None, steps=""):
        setup = PAGE.replace("ANSWERS", json.dumps(given or page_with())).replace("ADDRESS", json.dumps(address))
        return run_js("page", f"{setup}\n{steps}\nconsole.log(JSON.stringify({show}));")


# The claims in a line each: number, result (~crossed~ when Stale), folded or not
SHAPE = """[...body().first, ...body().folded].map((c) => [c.number, c.stale ? `~${c.result}~` : c.result, c.folded ? "folded" : "open"].join(" "))"""


class TheTab(Pages):
    def test_with_a_claims_md_the_review_opens_on_a_claims_tab_first_counting_the_verified(self):
        tabs, shown = self.page("[page().tabs.map((t) => [t.id, t.text, t.count, t.current]), page().tab]")

        self.assertEqual(tabs, [["desk-check", "Desk check", "1/2", True], ["conversation", "Conversation", 0, False],
                                ["files", "Files changed", 2, False]])
        self.assertEqual(shown, "desk-check")

    def test_without_a_claims_md_there_is_no_claims_tab(self):
        tabs = self.page("page().tabs.map((t) => t.id)", page_with(NO_CLAIMS))

        self.assertEqual(tabs, ["conversation", "files"])

    def test_on_the_claims_tab_when_claims_md_goes_it_says_so(self):
        got = self.page("[page().tabs.map((t) => t.id), body().kind, body().empty]", page_with(NO_CLAIMS), address="desk-check")

        self.assertEqual(got, [["desk-check", "conversation", "files"], "desk-check", "No desk-check.md in this folder."])


class ProblemsFirst(Pages):
    def test_failed_open_and_stale_claims_come_first_then_each_verified_claim_folded(self):
        items = [claim(1, "VERIFIED"), claim(2, "OPEN"), claim(3, "VERIFIED", stale=True),
                 claim(4, "FAILED"), claim(5, "VERIFIED"), claim(6, "OPEN", stale=True)]

        got = self.page(SHAPE, page_with(with_claims(*items)))

        self.assertEqual(got, ["4 FAILED open", "2 OPEN open", "6 ~OPEN~ open", "3 ~VERIFIED~ open",
                               "1 VERIFIED folded", "5 VERIFIED folded"])

    def test_a_folded_claim_opens_and_folds_again(self):
        steps = """const { claimKey } = await import("{CLAIMS}");
const opened = st.setOpen(s, claimKey(1), true);
const again = st.setOpen(opened, claimKey(1), false);
const folded = (state) => m.pageModel(state).body.folded[0].folded;"""

        got = self.page("[folded(s), folded(opened), folded(again)]", steps=steps)

        self.assertEqual(got, [True, False, True])



class TheHead(Pages):
    def test_it_says_where_the_claims_were_verified_and_how_far_head_has_moved(self):
        ones = [with_claims(claim(1, "OPEN"), commit="3f2a9c1", commitsBehind=n) for n in (0, 1, 4)]

        got = [self.page("body().verifiedAt", page_with(one)) for one in ones]

        self.assertEqual(got, ["Verified at 3f2a9c1, 0 commits behind", "Verified at 3f2a9c1, 1 commit behind",
                               "Verified at 3f2a9c1, 4 commits behind"])

    def test_a_commit_git_does_not_know_is_said_with_every_claim_stale(self):
        unknown = released("GET", "/api/desk-check", lambda a: a["deskCheck"] and a["deskCheck"]["commitsBehind"] is None)

        got = self.page("body().verifiedAt", page_with(unknown))

        self.assertEqual(got, "Verified at 0000000, a commit git doesn't know (rebased away?): every AC is Stale")

    def test_the_full_report_is_named_by_its_path(self):
        got = [self.page("body().report", page_with(one)) for one in (CLAIMS, with_claims(report=None))]

        self.assertEqual(got, ["/tmp/runs/report.html", None])

    def test_claims_for_another_branch_say_so_and_hide_the_results(self):
        other = with_claims(claim(1, "FAILED", proofs=[{"verdict": "FAIL", "text": "no"}]), claim(2, "VERIFIED"),
                            branch="feature/old", checkedOut="main", anotherBranch=True)

        notices, shown, count = self.page(
            "[body().notices, [...body().first, ...body().folded].map((c) => [c.number, c.result, c.proofs.length]), page().tabs[0].count]",
            page_with(other))

        self.assertEqual(notices, [{"kind": "warning", "text": "This desk check is for another branch (feature/old): main is checked out. Its results are hidden."}])
        self.assertEqual(shown, [[1, None, 0], [2, None, 0]])
        self.assertEqual(count, "2")

    def test_a_claims_md_git_tracks_is_warned_of(self):
        got = self.page("body().notices", page_with(with_claims(trackedByGit=True)))

        self.assertEqual(got, [{"kind": "warning", "text": "git tracks desk-check.md: it should never be committed. Take it out (git rm --cached desk-check.md)."}])

    def test_a_claims_md_out_of_shape_says_what_is_wrong(self):
        broken = released("GET", "/api/desk-check", lambda a: a["problem"])

        got = self.page("[body().problem, page().tabs[0].count]", page_with(broken))

        self.assertEqual(got, ["desk-check.md can't be read: no Branch: line before the first AC", ""])



def summary(verified, failed, open_, stale):
    return {"verified": verified, "failed": failed, "open": open_, "stale": stale}


# The six-AC file of spec #376: AC 1-3 VERIFIED unchanged, AC 4 VERIFIED whose code changed, AC 5 FAILED, AC 6 OPEN
SIX = with_claims(*[claim(n, "VERIFIED", ac={"number": n, "scenarios": []}) for n in (1, 2, 3)],
                  claim(4, "VERIFIED", stale=True, ac={"number": 4, "scenarios": []}, code=[{"file": "src/login.py", "ranges": []}]),
                  claim(5, "FAILED", ac={"number": 5, "scenarios": []}), claim(6, "OPEN", ac={"number": 6, "scenarios": []}),
                  commit="abc1234", commitsBehind=2, summary=summary(3, 1, 1, 1))
ALL_VERIFIED = with_claims(*[claim(n, "VERIFIED", ac={"number": n, "scenarios": []}) for n in (1, 2, 3, 4)],
                           summary=summary(4, 0, 0, 0))


class TheSummary(Pages):
    """One line above the ACs: the four counts GET /api/desk-check's summary gives (#376, AC 1 to AC 3)."""

    def test_the_six_ac_file_reads_its_four_counts(self):
        self.assertEqual(self.page("body().summary", page_with(SIX)), "3 VERIFIED · 1 FAILED · 1 OPEN · 1 Stale")

    def test_counts_of_0_are_shown(self):
        self.assertEqual(self.page("body().summary", page_with(ALL_VERIFIED)), "4 VERIFIED · 0 FAILED · 0 OPEN · 0 Stale")

    def test_the_line_and_the_tab_button_agree_on_the_released_five_ac_answer(self):
        five = released("GET", "/api/desk-check", lambda a: (a["deskCheck"] or {}).get("summary") == summary(2, 1, 1, 1))

        got = self.page("[body().summary, page().tabs[0].text, page().tabs[0].count]", page_with(five))

        self.assertEqual(got, ["2 VERIFIED · 1 FAILED · 1 OPEN · 1 Stale", "Desk check", "2/5"])

    def test_another_branch_s_desk_check_has_the_notice_and_no_line(self):
        other = released("GET", "/api/desk-check", lambda a: (a["deskCheck"] or {}).get("anotherBranch"))

        notices, line = self.page("[body().notices.map((n) => n.text), body().summary]", page_with(other))

        self.assertEqual(notices, ["This desk check is for another branch (other/branch): feature is checked out. Its results are hidden."])
        self.assertEqual(line, "")

    def test_a_file_out_of_shape_shows_its_problem_and_no_line(self):
        broken = {"deskCheck": None, "problem": "desk-check.md can't be read: no Commit: line before the first AC"}

        got = self.page("[body().problem, body().summary]", page_with(broken))

        self.assertEqual(got, ["desk-check.md can't be read: no Commit: line before the first AC", ""])


TOGGLE = """const { toggleOnlyNotVerified, followClaim } = await import("{CLAIMS}");"""


class TheToggle(Pages):
    """"Only not VERIFIED" hides the ACs that hold; it is page state (#376, AC 4 and AC 5)."""

    def test_on_it_shows_failed_open_and_stale_only_and_off_the_held_ones_fold_again(self):
        steps = TOGGLE + """
const before = [body().toggle, body().summary];
s = toggleOnlyNotVerified(s);
const on = [body().toggle, SHAPE_, body().summary];
s = toggleOnlyNotVerified(s);
const off = [body().toggle, SHAPE_];""".replace("SHAPE_", SHAPE)

        before, on, off = self.page("[before, on, off]", page_with(SIX), steps=steps)

        self.assertEqual(before, [{"on": False}, "3 VERIFIED · 1 FAILED · 1 OPEN · 1 Stale"])
        self.assertEqual(on, [{"on": True}, ["5 FAILED open", "6 OPEN open", "4 ~VERIFIED~ open"],
                              "3 VERIFIED · 1 FAILED · 1 OPEN · 1 Stale"])
        self.assertEqual(off, [{"on": False}, ["5 FAILED open", "6 OPEN open", "4 ~VERIFIED~ open",
                                               "1 VERIFIED folded", "2 VERIFIED folded", "3 VERIFIED folded"]])

    def test_with_every_ac_verified_it_says_so_and_shows_no_ac(self):
        steps = TOGGLE + "\nconst said = body().allHidden;\ns = toggleOnlyNotVerified(s);"

        got = self.page(f"[said, body().allHidden, {SHAPE}]", page_with(ALL_VERIFIED), steps=steps)

        self.assertEqual(got, ["", "Every AC is VERIFIED.", []])

    def test_with_no_summary_there_is_no_toggle(self):
        other = released("GET", "/api/desk-check", lambda a: (a["deskCheck"] or {}).get("anotherBranch"))
        broken = {"deskCheck": None, "problem": "desk-check.md can't be read: no Commit: line before the first AC"}

        got = [self.page("body().toggle", page_with(one)) for one in (other, broken)]

        self.assertEqual(got, [None, None])

    def test_it_is_off_when_the_page_loads_again(self):
        steps = TOGGLE + """
s = toggleOnlyNotVerified(s);
s = st.polled(st.initialState(null), ANSWERS_);""".replace("ANSWERS_", json.dumps(page_with(SIX)))

        got = self.page(f"[body().toggle, {SHAPE}.length]", page_with(SIX), steps=steps)

        self.assertEqual(got, [{"on": False}, 6])

    def test_following_a_thread_link_to_a_hidden_ac_turns_it_off_and_opens_the_ac(self):
        steps = TOGGLE + """
s = toggleOnlyNotVerified(s);
s = st.showTab(s, "conversation");
s = followClaim(s, "on-ac-2", 2);"""

        got = self.page(f"[page().tab, body().toggle, {SHAPE}.find((c) => c.startsWith('2 '))]", page_with(SIX), steps=steps)

        self.assertEqual(got, ["desk-check", {"on": False}, "2 VERIFIED open"])


ONE = "[...body().first, ...body().folded].find((c) => c.number === 1)"


class AClaim(Pages):
    def test_it_shows_its_source_and_its_one_thumbnail_a_picture_or_a_video(self):
        video = with_claims(claim(1, "OPEN", thumbnail="/tmp/runs/login.webm", source="ticket line 3"))

        got = [self.page(f"[{ONE}.source, (({{ path, kind }}) => ({{ path, kind }}))({ONE}.thumbnail)]", page_with(one))
               for one in (CLAIMS, video)]

        self.assertEqual(got, [["ticket line 1", {"path": "/tmp/runs/greet.png", "kind": "image"}],
                               ["ticket line 3", {"path": "/tmp/runs/login.webm", "kind": "video"}]])

    def test_it_is_called_by_its_ac_line_with_the_scenarios_it_covers_or_by_its_place_without_one(self):
        got = self.page("[...body().first, ...body().folded].map((c) => [c.number, c.label, c.scenarios])")

        self.assertEqual(got, [[2, "Entry 2", ""], [1, "AC 1", "S1, S2"]])

    def test_a_proof_s_media_are_links_to_open_and_its_other_links_name_their_path(self):
        proof = {"verdict": "PASS", "text": "e2e `login`, [video](/tmp/run/login.mp4) and [log](/tmp/run/e2e.log)"}

        # (a video's part has the ask its frames open and its boxes too: test_browser_frames)
        got = self.page(f"{ONE}.proofs.map((p) => ({{ verdict: p.verdict, parts: p.parts.map(({{ ask, boxes, ...part }}) => part) }}))",
                        page_with(with_claims(claim(1, "OPEN", proofs=[proof]))))

        self.assertEqual(got, [{"verdict": "PASS", "parts": [
            {"text": "e2e "}, {"code": "login"}, {"text": ", "},
            {"media": "/tmp/run/login.mp4", "kind": "video", "text": "video"}, {"text": " and "},
            {"text": "log", "path": "/tmp/run/e2e.log"}]}])

    def test_its_code_goes_to_the_first_of_its_lines_in_files_changed(self):
        code = [{"file": "app.py", "ranges": [[1, 2]]}, {"file": "lib.py", "ranges": []},
                {"file": "gone.py", "ranges": [[5, 5]]}]
        given = page_with(with_claims(claim(1, "OPEN", code=code)))

        refs, line = self.page(f"""[{ONE}.code.map((r) => [r.text, r.target && r.target.file, r.target && r.target.row]),
(() => {{ const t = {ONE}.code[0].target; s = st.followCode(s, t.file); return [page().tab, body().files.find((f) => f.path === t.file).rows[t.row].new]; }})()]""", given)

        self.assertEqual([r[:2] for r in refs], [["app.py:1-2", "app.py"], ["lib.py", "lib.py"], ["gone.py:5", None]])
        self.assertEqual(refs[1][2], None, "the whole file: its top")
        self.assertEqual(line, ["files", 1])

    def test_a_file_s_header_names_the_claims_about_it(self):
        code = lambda *files: [{"file": f, "ranges": []} for f in files]
        given = page_with(with_claims(claim(1, "OPEN", code=code("app.py")), claim(2, "VERIFIED"),
                                      claim(3, "FAILED", code=code("lib.py", "app.py"), ac={"number": 7, "scenarios": []})))

        got = self.page("body().files.map((f) => [f.path, f.claims])", given, address="files")

        self.assertEqual(got, [["app.py", "Entry 1, AC 7"], ["lib.py", "AC 7"]])


    def test_another_branch_s_claims_name_no_file_here_and_jump_nowhere(self):
        code = [{"file": "app.py", "ranges": [[1, 1]]}]
        other = page_with(with_claims(claim(1, "OPEN", code=code), branch="feature/old", checkedOut="main", anotherBranch=True))

        refs = self.page(f"{ONE}.code.map((r) => [r.text, r.target])", other)
        header = self.page("body().files.map((f) => f.claims)", other, address="files")

        self.assertEqual((refs, header), ([["app.py:1", None]], ["", ""]))

    def test_only_a_verified_claim_that_holds_folds(self):
        items = [claim(1, "VERIFIED"), claim(2, "VERIFIED", stale=True), claim(3, "FAILED")]

        got = self.page("[...body().first, ...body().folded].map((c) => [c.number, c.foldable])", page_with(with_claims(*items)))

        self.assertEqual(got, [[3, False], [2, False], [1, True]])


class NotInTheACs(Pages):
    """The changed files no entry's Code: line names, at the end of the tab: changes no AC asked for."""
    NOT_IN = "body().notInAcs.map((f) => [f.path, f.target && f.target.file])"

    def test_a_changed_file_no_entry_names_is_listed_and_opens_in_files_changed(self):
        # The transcript's entries: 1 names app.py, 2 names no code
        got, tab = self.page(f"[{self.NOT_IN}, (() => {{ s = st.followCode(s, body().notInAcs[0].target.file); return page().tab; }})()]")

        self.assertEqual((got, tab), ([["lib.py", "lib.py"]], "files"))

    def test_none_when_every_changed_file_is_named(self):
        code = [{"file": "app.py", "ranges": []}, {"file": "lib.py", "ranges": [[1, 1]]}]

        self.assertEqual(self.page(self.NOT_IN, page_with(with_claims(claim(1, "OPEN", code=code)))), [])

    def test_none_without_a_desk_check_one_out_of_shape_or_one_for_another_branch(self):
        broken = {"deskCheck": None, "problem": "desk-check.md can't be read: no Branch: line before the first AC"}
        other = with_claims(claim(1, "OPEN"), branch="feature/old", checkedOut="main", anotherBranch=True)

        got = [self.page(self.NOT_IN, page_with(answer), address="desk-check") for answer in (NO_CLAIMS, broken, other)]

        self.assertEqual(got, [[], [], []])


# The Claims tab of GET /api/desk-check's <claims>, drawn (drawClaims) in browser.py's DOCUMENT; fetched
# lists the media asked for, opened the media opened full size. find(name) gives the nodes of that
# class; shape(n) is a node as [tag, attributes, text?, ...children]; onScreen(n) scrolls <n> on screen
DRAWN = """
import * as st from "{STATE}";
import { claimsTab } from "{CLAIMS}";
import { filesChanged } from "{FILES}";
DOCUMENT
const fetched = [], opened = [], watched = [], toggled = [];
globalThis.IntersectionObserver = class {
  constructor(seen) { this.seen = seen; this.nodes = new Set(); watched.push(this); }
  observe(n) { this.nodes.add(n); }
  unobserve(n) { this.nodes.delete(n); }
  disconnect() { this.nodes.clear(); }
};
const onScreen = (n) => watched.filter((w) => w.nodes.has(n)).forEach((w) => w.seen([{ target: n, isIntersecting: true }], w));
const find = (name) => all(document.getElementById("claims-list")).filter((n) => n.className.split(" ").includes(name));
const shape = (n) => [n.tag, Object.assign(n.className ? { class: n.className } : {}, n.attrs), ...(n.textContent ? [n.textContent] : []), ...n.children.map(shape)];
const polled = st.polled(st.initialState("desk-check"), ANSWERS);
m.drawClaims(claimsTab(polled, filesChanged(polled).files), {
  media: (path) => { fetched.push(path); return new Promise(() => {}); },
  openMedia: (shown) => opened.push(shown), followCode() {}, setOpen() {}, toggleOnlyNotVerified: () => toggled.push(true),
});
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class AProofWithMedia(unittest.TestCase):
    def drawn(self, show, *items, steps=""):
        script = DRAWN.replace("DOCUMENT", DOCUMENT).replace("ANSWERS", json.dumps(page_with(with_claims(*items))))
        return run_js("draw_claims", f"{script}{steps}\nconsole.log(JSON.stringify({show}));")

    def test_the_files_not_in_the_acs_come_last_under_their_heading_each_a_link(self):
        got = self.drawn('all(document.getElementById("claims-not-in")).map((n) => [n.tag, n.textContent])', claim(1, "OPEN"))

        self.assertEqual([n for n in got if n[0] in ("h3", "button")],
                         [["h3", "Not in the ACs"], ["button", "app.py"], ["button", "lib.py"]])

    def test_a_picture_shows_a_small_thumbnail_by_its_link(self):
        proof = {"verdict": "PASS", "text": "[screen](/tmp/run/greet.png)"}

        got = self.drawn('find("proof-thumb").map(shape)', claim(1, "OPEN", proofs=[proof]))

        self.assertEqual(got, [["button", {"class": "proof-thumb", "type": "button", "title": "Full size"},
                                ["img", {"alt": "/tmp/run/greet.png"}]]])

    def test_an_open_claim_s_media_are_fetched_only_as_each_comes_on_screen(self):
        proof = {"verdict": "PASS", "text": "[run](/tmp/run/login.mp4) and [screen](/tmp/run/greet.png)"}

        got = self.drawn("[before, fetched]", claim(1, "OPEN", proofs=[proof]),
                         steps='const before = [...fetched]; onScreen(find("proof-thumb")[1].children[0]);')

        self.assertEqual(got, [[], ["/tmp/run/greet.png"]])

    def test_a_video_shows_its_first_frame_muted_without_playing_and_marked_as_a_video(self):
        proof = {"verdict": "PASS", "text": "[run](/tmp/run/login.mp4)"}

        got, muted = self.drawn('[find("proof-thumb").map(shape), find("proof-thumb")[0].children[0].muted]',
                                claim(1, "OPEN", proofs=[proof]))

        self.assertEqual(got, [["button", {"class": "proof-thumb", "type": "button", "title": "Full size"},
                                ["video", {"muted": "", "preload": "metadata"}],
                                ["span", {"class": "play-mark", "aria-hidden": "true"}]]])
        self.assertTrue(muted, "the attribute only sets defaultMuted on a video made in script")

    def test_clicking_the_thumbnail_or_its_link_opens_it_full_size(self):
        proof = {"verdict": "PASS", "text": "[run](/tmp/run/login.mp4)"}

        got = self.drawn("opened", claim(1, "OPEN", proofs=[proof]),
                         steps='find("proof-thumb")[0].click(); find("link").find((n) => n.textContent === "run").click();')

        self.assertEqual([{k: o[k] for k in ("path", "kind")} for o in got], [{"path": "/tmp/run/login.mp4", "kind": "video"}] * 2)

    def test_a_link_that_is_not_media_and_a_proof_without_media_show_no_thumbnail(self):
        proofs = [{"verdict": "PASS", "text": "e2e [log](/tmp/run/e2e.log)"}, {"verdict": "PASS", "text": "unit tests"}]

        got = self.drawn('[find("proof-thumb").length, fetched]', claim(1, "OPEN", proofs=proofs))

        self.assertEqual(got, [0, []])

    def test_a_folded_claim_shows_no_thumbnail_and_fetches_none(self):
        proof = {"verdict": "PASS", "text": "[run](/tmp/run/login.mp4) and [screen](/tmp/run/greet.png)"}

        got = self.drawn('[find("claim").map((c) => c.className), find("proof-thumb").length, fetched]',
                         claim(1, "VERIFIED", proofs=[proof]))

        self.assertEqual(got, [["claim folded"], 0, []])


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(shutil.which("node"), "needs node")
class TheSummaryDrawn(unittest.TestCase):
    def drawn(self, show, answer, steps=""):
        script = DRAWN.replace("DOCUMENT", DOCUMENT).replace("ANSWERS", json.dumps(page_with(answer)))
        return run_js("draw_claims", f"{script}{steps}\nconsole.log(JSON.stringify({show}));")

    def test_the_line_shows_above_the_acs_with_the_toggle_beside_it_which_turns_it_on(self):
        show = 'all(document.getElementById("claims-summary")).filter((n) => ["strong", "button"].includes(n.tag)).map((n) => [n.tag, n.textContent, n.attrs["aria-pressed"]])'

        got, toggled = self.drawn(f"[{show}, toggled]", SIX,
                                  steps='all(document.getElementById("claims-summary")).find((n) => n.tag === "button").click();')

        self.assertEqual(got, [["strong", "3 VERIFIED · 1 FAILED · 1 OPEN · 1 Stale", None], ["button", "Only not VERIFIED", "false"]])
        self.assertEqual(toggled, [True])

    def test_with_no_summary_there_is_no_line_and_no_toggle(self):
        other = released("GET", "/api/desk-check", lambda a: (a["deskCheck"] or {}).get("anotherBranch"))

        got = self.drawn('all(document.getElementById("claims-summary")).length', other)

        self.assertEqual(got, 1)  # the empty slot only
