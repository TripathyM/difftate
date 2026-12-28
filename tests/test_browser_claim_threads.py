"""Threads on a claim or a proof in the browser view's Claims tab (#357, spec #355): Ask and Answer,
threads under the proof they point at, counts, the threads whose claim is gone, and how Conversation
names a claim thread (the models of web/page.js). Node runs them, with answers shaped like the
released transcript."""
import json
import shutil
import unittest

from browser import DOCUMENT, answers, changed, released, run_js

# The released transcript's claims: 1 "Greets in an f-string" (VERIFIED, two proofs), 2 "Long
# numbers" (OPEN, one NOT RUN proof)
CLAIMS = released("GET", "/api/desk-check", lambda a: a["deskCheck"] and a["deskCheck"]["commitsBehind"] == 0)
# Its claim threads: <id-30> on the whole of claim 1, <id-32> on a proof of claim 2
CLAIM_THREADS = [t for t in released("GET", "/api/threads?status=open", lambda a: any(t.get("acAnchor") for t in a))
                 if t.get("acAnchor")]


def claim_thread(id, title, proof=None, outdated=False, status="open", **more):
    """A claim thread as GET /api/threads gives it, on the claim <title> (or its <proof>)."""
    base = dict(CLAIM_THREADS[0], id=id, outdated=outdated, status=status,
                state="waiting" if status == "open" else None,
                comments=[dict(CLAIM_THREADS[0]["comments"][0], id=f"{id}-c", body=f"About {title}")])
    claim = next((c for c in CLAIMS["deskCheck"]["items"] if c["title"] == title), None)
    seen = {"commit": "<hash-8>", "title": title, "source": claim["source"] if claim else "ticket line 9",
            "result": claim["result"] if claim else "FAILED", "proof": proof}
    return dict(base, acAnchor=seen, **more)


def with_items(*items):
    return {"problem": None, "deskCheck": dict(CLAIMS["deskCheck"], items=list(items))}


def poll(threads=(), claims=CLAIMS):
    return answers(claims=claims, threads=list(threads),
                   changeset=dict(released("GET", "/api/changeset"), diff=changed("app.py"), view="HEAD"))


# The page on the Claims tab after a poll of <POLL>, with a fake review API that keeps the calls
# it is sent. tab() is the tab's model; claim(n) the claim numbered n in it
PAGE = """
import * as st from "{STATE}";
import * as drafts from "{DRAFTS}";
import { send } from "{ACTIONS}";
import { followClaim } from "{CLAIMS}";
const calls = [];
let s = st.polled(st.initialState("desk-check"), POLL);
const use = {
  api: async (method, path, payload) => {
    if (method === "GET") return { id: s.server.review.id };
    calls.push([method, path, payload]);
    return {};
  },
  state: () => s, update: (change) => { s = change(s); }, refresh: async () => {},
};
const tab = () => m.pageModel(s).body;
const claim = (n) => [...tab().first, ...tab().folded].find((c) => c.number === n);
const ask = (a, text) => { s = drafts.openAsk(s, a); s = drafts.typeIn(s, a.key, text); return a.key; };
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class ClaimThreads(unittest.TestCase):
    def page(self, show, steps="", given=None):
        setup = PAGE.replace("POLL", json.dumps(given or poll()))
        return run_js("page", f"{setup}\n{steps}\nconsole.log(JSON.stringify({show}));")


class Asking(ClaimThreads):
    def test_ask_on_a_claim_posts_a_thread_with_its_claim_anchor_and_no_proof(self):
        calls = self.page("calls", 'await send(use, ask(claim(1).ask, "Is a greeting enough?"));')

        self.assertEqual(calls, [["POST", "/api/threads", {"anchor": None, "body": "Is a greeting enough?", "view": "HEAD",
                                  "acAnchor": {"commit": "<hash-8>", "title": "Greets in an f-string",
                                                  "source": "ticket line 1", "result": "VERIFIED", "proof": None}}]])

    def test_ask_on_a_proof_posts_a_thread_with_that_proof_as_claims_md_writes_it(self):
        calls = self.page("calls", 'await send(use, ask(claim(2).proofs[0].ask, "Why not run?"));')

        self.assertEqual(calls[0][2]["acAnchor"], {"commit": "<hash-8>", "title": "Long numbers", "source": "ticket line 2",
                                                      "result": "OPEN", "proof": {"verdict": "NOT RUN", "text": "e2e, no browser"}})

    def test_a_question_proof_has_answer_always_shown_and_the_others_ask_when_pointed_at(self):
        question = {"verdict": "QUESTION", "text": "Should a blank name greet?"}
        items = [dict(CLAIMS["deskCheck"]["items"][1], proofs=[CLAIMS["deskCheck"]["items"][1]["proofs"][0], question])]

        got = self.page("[claim(2).ask, ...claim(2).proofs.map((p) => p.ask)].map((a) => [a.text, a.always])",
                        given=poll(claims=with_items(*items)))

        self.assertEqual(got, [["Ask", True], ["Ask", False], ["Answer", True]])

    def test_answer_opens_a_thread_on_that_question(self):
        question = {"verdict": "QUESTION", "text": "Should a blank name greet?"}
        items = [dict(CLAIMS["deskCheck"]["items"][1], proofs=[question])]

        calls = self.page("calls", 'await send(use, ask(claim(2).proofs[0].ask, "Yes."));', given=poll(claims=with_items(*items)))

        self.assertEqual(calls[0][2]["acAnchor"]["proof"], question)


PROOF = {"verdict": "PASS", "text": "the unit tests"}
# Where each thread shows: [where, ids], for the claims' ends, their proofs and the gone list
PLACES = """[...tab().first, ...tab().folded].flatMap((c) => [[`claim ${c.number}`, c.threads.map((t) => t.id)],
  ...c.proofs.map((p, i) => [`claim ${c.number} proof ${i + 1}`, p.threads.map((t) => t.id)])]).concat([["gone", tab().gone.map((t) => t.id)]])
  .filter(([, ids]) => ids.length)"""


class TheBox(ClaimThreads):
    BOX = "((b) => b && [b.title, b.was, b.send, b.cancels, b.text])"

    def test_ask_opens_a_box_under_its_proof_with_the_claim_and_proof_shown_above_it(self):
        got = self.page(f"[{self.BOX}(claim(2).proofs[0].box), claim(2).box]",
                        'ask(claim(2).proofs[0].ask, "Why?");')

        self.assertEqual(got, [["Ask about this proof", {"text": "Entry 2 · Long numbers · OPEN", "code": "NOT RUN: e2e, no browser"},
                                "Comment", True, "Why?"], None])

    def test_ask_on_the_claim_opens_its_box_at_the_claims_end(self):
        got = self.page(f"[{self.BOX}(claim(2).box), claim(2).proofs[0].box]", 'ask(claim(2).ask, "");')

        self.assertEqual(got, [["Ask about this AC", {"text": "Entry 2 · Long numbers · OPEN", "code": "Source: ticket line 2"},
                                "Comment", True, ""], None])

    def test_once_sent_the_box_goes_and_escape_in_an_empty_one_closes_it(self):
        got = self.page("[claim(2).box, claim(1).box]", '''
await send(use, ask(claim(2).ask, "Sent"));
s = drafts.escapeBox(s, ask(claim(1).ask, ""));''')

        self.assertEqual(got, [None, None])


class Placing(ClaimThreads):
    def test_a_thread_shows_under_its_proof_one_on_the_whole_claim_at_its_end_and_one_whose_claim_is_gone_last(self):
        threads = [claim_thread("whole", "Greets in an f-string"), claim_thread("proof", "Greets in an f-string", PROOF),
                   claim_thread("gone", "A title no claim has now", outdated=True)]

        got = self.page(PLACES, given=poll(threads))

        self.assertEqual(got, [["claim 1", ["whole"]], ["claim 1 proof 1", ["proof"]], ["gone", ["gone"]]])

    def test_a_proof_is_found_again_by_its_text_with_its_links_targets_left_out(self):
        rerun = {"verdict": "PASS", "text": "the page [shot](/tmp/runs/2/greet.png)"}
        items = [dict(CLAIMS["deskCheck"]["items"][0], proofs=[rerun])]
        asked = claim_thread("proof", "Greets in an f-string", {"verdict": "PASS", "text": "the page [shot](/tmp/runs/1/greet.png)"})

        got = self.page(PLACES, given=poll([asked], claims=with_items(*items)))

        self.assertEqual(got, [["claim 1 proof 1", ["proof"]]])

    def test_an_outdated_thread_of_a_claim_still_there_shows_at_its_end_with_the_copy_of_what_the_reviewer_saw(self):
        # The released transcript's: its proof's text is no longer in desk-check.md
        outdated = next(t for t in CLAIM_THREADS if t["acAnchor"]["proof"])
        listed = dict(outdated, outdated=True)

        places, card = self.page(f"[{PLACES}, claim(2).threads[0]]", given=poll([listed]))

        self.assertEqual(places, [["claim 2", [outdated["id"]]]])
        self.assertIn("Outdated", [label["text"] for label in card["labels"]])
        self.assertEqual(card["written"], {"text": "Asked about, as it was then:", "code": (
            "Title: Long numbers\nSource: ticket line 2\nResult: OPEN; verified at <hash-8>\n"
            "Proof: PASS: the page [shot](/tmp/runs/1/greet.png)")})

    def test_a_gone_claims_thread_shows_its_copy_too(self):
        got = self.page("tab().gone[0].written.code", given=poll([claim_thread("gone", "Old title", outdated=True)]))

        self.assertEqual(got, "Title: Old title\nSource: ticket line 9\nResult: FAILED; verified at <hash-8>")

    def test_counts_follow_the_threads_on_each_claim_and_proof_a_folded_claim_s_too(self):
        threads = [claim_thread("whole", "Greets in an f-string"), claim_thread("proof", "Greets in an f-string", PROOF),
                   claim_thread("done", "Greets in an f-string", PROOF, status="resolved")]

        got = self.page("[claim(1).folded, claim(1).count, claim(1).proofs.map((p) => p.count), claim(2).count]",
                        given=poll(threads))

        self.assertEqual(got, [True, 3, [2, 0], 0])


class InConversation(ClaimThreads):
    def test_a_claim_thread_says_claim_n_and_its_title_and_the_proof_s_verdict_where_a_code_thread_says_its_lines(self):
        threads = [claim_thread("whole", "Greets in an f-string"), claim_thread("proof", "Greets in an f-string", PROOF),
                   claim_thread("gone", "Old title", outdated=True)]

        got = self.page("tab().threads.map((t) => [t.id, t.where.text, t.where.target])",
                        "s = st.showTab(s, 'conversation');", given=poll(threads))

        self.assertEqual(got, [["whole", "AC 1 · Greets in an f-string", {"claim": 1}],
                               ["proof", "AC 1 · Greets in an f-string · PASS", {"claim": 1}],
                               ["gone", "Gone AC · Old title", None]])

    def test_another_branch_s_claims_give_no_link_their_tab_shows_no_threads(self):
        other = dict(CLAIMS, deskCheck=dict(CLAIMS["deskCheck"], branch="old", checkedOut="feature", anotherBranch=True))

        got = self.page("tab().threads.map((t) => t.where)", "s = st.showTab(s, 'conversation');",
                        given=poll([claim_thread("whole", "Greets in an f-string")], claims=other))

        self.assertEqual(got, [{"text": "AC 1 · Greets in an f-string", "target": None}])

    def test_a_box_written_in_stays_after_a_rerun_writes_the_proof_s_media_to_a_new_path(self):
        rerun = {"verdict": "PASS", "text": "the page [shot](/tmp/runs/2/greet.png)"}
        before = with_items(dict(CLAIMS["deskCheck"]["items"][1], proofs=[{"verdict": "PASS", "text": "the page [shot](/tmp/runs/1/greet.png)"}]))
        after = with_items(dict(CLAIMS["deskCheck"]["items"][1], proofs=[rerun]))

        got = self.page("claim(2).proofs[0].box.text", f'ask(claim(2).proofs[0].ask, "Half"); s = st.polled(s, {json.dumps(poll(claims=after))});',
                        given=poll(claims=before))

        self.assertEqual(got, "Half")

    def test_its_link_shows_the_claims_tab_with_the_claim_and_a_resolved_thread_open(self):
        threads = [claim_thread("done", "Greets in an f-string", PROOF, status="resolved")]

        got = self.page("[m.pageModel(s).tab, claim(1).folded, claim(1).proofs[0].threads[0].folded]",
                        "s = st.showTab(s, 'conversation'); s = followClaim(s, 'done', 1);", given=poll(threads))

        self.assertEqual(got, ["desk-check", False, False])


# The Claims tab of a poll's <POLL>, drawn (drawClaims) in browser.py's DOCUMENT. asked lists the
# asks pressed; find(name) gives the nodes of that class in the tab, and text(n) all of n's text
DRAWN = """
import * as st from "{STATE}";
import { claimsTab } from "{CLAIMS}";
DOCUMENT
globalThis.IntersectionObserver = class { observe() {} unobserve() {} };
// resized() runs each ResizeObserver's callback, as the browser does when a node it watches changes size
const watchers = [];
globalThis.ResizeObserver = class { constructor(f) { watchers.push(f); } observe() {} };
const resized = () => watchers.forEach((f) => f());
const asked = [];
const draw = (s) => m.drawClaims(claimsTab(s, []), {
  media: () => new Promise(() => {}), threadPicture: () => new Promise(() => {}), openMedia() {}, followCode() {}, setOpen() {}, ask: (a) => asked.push(a.key),
});
let s = st.polled(st.initialState("desk-check"), POLL);
draw(s);
const tabNodes = () => ["claims-list", "claims-gone"].flatMap((id) => all(document.getElementById(id)));
const find = (name) => tabNodes().filter((n) => n.className.split(" ").includes(name));
const text = (n) => n.textContent + n.children.map(text).join("");
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class Drawn(unittest.TestCase):
    def drawn(self, show, given, steps=""):
        script = DRAWN.replace("DOCUMENT", DOCUMENT).replace("POLL", json.dumps(given))
        return run_js("draw_claims", f"{script}{steps}\nconsole.log(JSON.stringify({show}));")

    def test_ask_and_answer_are_buttons_the_question_s_always_shown_and_a_press_opens_its_box(self):
        question = {"verdict": "QUESTION", "text": "Blank names?"}
        items = [dict(CLAIMS["deskCheck"]["items"][1], proofs=[CLAIMS["deskCheck"]["items"][1]["proofs"][0], question])]

        got = self.drawn('[find("ask").map((b) => [b.textContent, b.className]), asked.length]',
                         poll(claims=with_items(*items)), steps='find("ask")[2].click();')

        self.assertEqual(got, [[["Ask", "btn ask always"], ["Ask", "btn ask"], ["Answer", "btn ask always"]], 1])

    def test_a_folded_claim_shows_its_count_and_threads_show_under_their_proof_and_in_the_gone_list(self):
        threads = [claim_thread("proof", "Greets in an f-string", PROOF), claim_thread("gone", "Old title", outdated=True)]

        got = self.drawn('[find("thread-count").map(text), find("proof").length, find("thread").map((n) => n.attrs["data-thread"])]',
                         poll(threads))

        self.assertEqual(got, [["1 thread"], 1, ["gone"]], "claim 1 folded: its proofs aren't drawn; claim 2's one is")

    def test_an_open_claim_draws_its_proof_s_threads_under_the_proof(self):
        threads = [claim_thread("proof", "Greets in an f-string", PROOF)]

        got = self.drawn('find("proof").map((li) => [all(li).filter((n) => n.attrs["data-thread"]).map((n) => n.attrs["data-thread"]), all(li).filter((n) => n.className === "thread-count").map(text)])',
                         poll(threads), steps='const { claimKey } = await import("{CLAIMS}"); draw(st.setOpen(s, claimKey(1), true));')

        # claim 2 (OPEN) first, then claim 1's two proofs
        self.assertEqual(got, [[[], []], [["proof"], ["1 thread"]], [[], []]])

    def test_a_box_on_a_proof_s_video_is_drawn_on_its_thumbnail_with_its_frame_time(self):
        video = "/tmp/runs/1/e2e.webm"
        items = [dict(CLAIMS["deskCheck"]["items"][1], proofs=[{"verdict": "PASS", "text": f"the e2e [video]({video})"}])]
        threads = [claim_thread("range", "Long numbers")]
        threads[0]["acAnchor"].update(media={"path": video}, box={"x": 4, "y": 8, "w": 30, "h": 20}, picture="ab" * 32,
                                         frame={"start": 1, "end": 4.5})

        got = self.drawn('find("proof-thumb").flatMap(all).filter((n) => ["rect", "text"].includes(n.tag)).map((n) => [n.tag, n.attrs.width ?? n.textContent])',
                         poll(threads, claims=with_items(*items)))

        self.assertEqual(got, [["rect", 30], ["text", "Frames 0:01.00–0:04.50"]])

    def test_a_frame_label_reads_at_the_thumbnail_s_size_once_shown_and_stays_inside_it(self):
        video = "/tmp/runs/1/e2e.webm"
        items = [dict(CLAIMS["deskCheck"]["items"][1], proofs=[{"verdict": "PASS", "text": f"the e2e [video]({video})"}])]
        threads = [claim_thread(id, "Long numbers") for id in ("left", "right")]
        for t, x in zip(threads, (4, 500)):
            t["acAnchor"].update(media={"path": video}, box={"x": x, "y": 8, "w": 30, "h": 20}, picture="ab" * 32,
                                    frame={"start": 1, "end": 1})

        # The 640×360 video loaded while its tab is hidden (0 pixels wide), then shown 96 pixels wide
        got = self.drawn('[svg.attrs["font-size"], all(svg).filter((n) => n.tag === "text").map((n) => [n.attrs.x, n.attrs["text-anchor"] ?? "start"])]',
                         poll(threads, claims=with_items(*items)), steps='''
const [video, svg] = find("proof-thumb")[0].children[0].children;
Object.assign(video, { videoWidth: 640, videoHeight: 360, clientWidth: 0 });
video.listeners.loadedmetadata();
video.clientWidth = 96;
resized();''')

        self.assertEqual(got, [f"{10 * 640 / 96}", [[4, "start"], [530, "end"]]], "10 pixels high on screen; one right of the middle ends at its box's right")


class Batched(ClaimThreads):
    def test_the_submit_panel_names_a_held_one_by_its_ac(self):
        held = claim_thread("a", "Greets in an f-string", state="held", held=True)
        held["comments"][0]["held"] = True
        given = dict(poll([held]), mode={"mode": "batched", "held": ["a"]})

        panel = self.page("m.pageModel(s).header.submit.panel.held", "s = st.openSubmit(s, true);", given=given)

        self.assertEqual(panel, [{"id": "a", "where": "AC 1 · Greets in an f-string",
                                  "comments": ["About Greets in an f-string"]}])


class ClosingFromTheDeskCheck(ClaimThreads):
    def test_resolved_its_card_folds_under_its_ac_at_once_and_reopened_it_reads_open(self):
        steps = """
import { setStatus } from "{ACTIONS}";
const patched = { ...use, api: async (method, path, payload) => (method === "PATCH"
  ? { id: "a", status: payload.status, statusBy: "Ada" } : { id: s.server.review.id }) };
const card = () => { const t = claim(1).threads[0]; return [t.folded, t.labels.map((l) => l.text), claim(1).count]; };
const before = card();
await setStatus(patched, "a", "resolved");
const resolved = card();
await setStatus(patched, "a", "open");"""

        got = self.page("[before, resolved, card()]", steps,
                        given=poll([claim_thread("a", "Greets in an f-string")]))

        self.assertEqual(got, [[False, ["Waiting"], 1], [True, ["Resolved by Ada"], 1], [False, ["Open"], 1]])


if __name__ == "__main__":
    unittest.main()
