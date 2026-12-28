"""The browser view's Share and Import (#412; GLOSSARY.md, Share and Import), in the header's overflow
menu: the calls, the file, and what the page says (web/sharing.js). Node runs it, with a fake API,
download and file."""
import json
import os
import shutil
import unittest

from browser import WEB, answers, run_js

SHARED = {"version": 1, "branch": "feature/x", "threads": [
    {"id": "t1", "anchor": None, "comments": [{"id": "c1", "body": "Why “this”?", "time": "2026-01-02T03:04:05Z", "reviewer": "Sam"},
                                             {"id": "c2", "body": "And that", "time": "2026-01-02T03:04:06Z", "reviewer": "Sam"}]},
    {"id": "t2", "anchor": None, "comments": [{"id": "c3", "body": "Also", "time": "2026-01-02T03:04:07Z", "reviewer": None}]},
]}
LEFT_OUT = {"resolved": 1, "dismissed": 0, "deskCheck": 1, "replies": 2, "notes": 0}
IMPORTED = {"threads": 2, "comments": 3, "reviewers": ["Sam (imported)"], "closed": 0, "outdated": 0}


@unittest.skipUnless(shutil.which("node"), "needs node")
class Sharing(unittest.TestCase):
    def run_page(self, steps, mode="batched", replies=None, on_branch=None):
        """What <steps> in node give, of {asked (the API's calls), saved (the downloads), toasts,
        took}. <replies>: "<METHOD path>" -> {status, body}. <on_branch>: the review id the folder
        is on now, when it isn't the page's."""
        poll = answers(threads=[], mode={"mode": mode, "held": []})
        poll["review"] = dict(poll["review"], branch="feature/x", folder="/repo")
        replies = dict({"GET /api/share": {"status": 200, "body": {"shared": SHARED, "leftOut": LEFT_OUT}},
                        "POST /api/import": {"status": 200, "body": IMPORTED}}, **(replies or {}))
        return run_js("sharing", f"""
import * as st from "{{STATE}}";
import {{ pageModel }} from "{{PAGE}}";
import {{ reviewApi }} from "{{API}}";
const replies = {json.dumps(replies)}, asked = [], saved = [], sent = [];
let now = {json.dumps(on_branch or poll["review"]["id"])}, refreshed = 0;
const api = reviewApi(async (url, options) => {{
  const path = url.split("?")[0], call = `${{options.method}} ${{path}}`;
  if (call !== "GET /api/review") asked.push(call);
  if (options.body) sent.push(JSON.parse(options.body));
  const {{ status, body }} = call === "GET /api/review" ? {{ status: 200, body: {{ id: now }} }} : replies[call];
  return {{ ok: status < 400, status, headers: new Headers({{ "Content-Type": "application/json" }}), text: async () => JSON.stringify(body) }};
}}, "/repo");
let s = st.polled(st.initialState("files"), {json.dumps(poll)});
const id = s.server.review.id;
const use = {{
  api, state: () => s, update: (change) => {{ s = change(s); }}, refresh: async () => {{ refreshed += 1; }},
  download: (name, text) => saved.push([name, text]),
}};
const file = (text, name = "theirs.json") => ({{ name, arrayBuffer: async () => new TextEncoder().encode(text).buffer }});
const toasts = () => pageModel(s).toasts.map((t) => [t.id, t.kind, t.text]);
{steps}""")

    def share(self, **how):
        return self.run_page("const took = await m.shareReview(use);\n"
                             "console.log(JSON.stringify({ took, asked, saved, toasts: toasts() }));", **how)

    def import_file(self, content=None, review="id", **how):
        content = json.dumps(SHARED) if content is None else content
        return self.run_page(f"const took = await m.importReview(use, file({json.dumps(content)}), {review});\n"
                             "console.log(JSON.stringify({ took, asked, sent, refreshed, toasts: toasts() }));", **how)

    def test_share_downloads_the_shared_file_unchanged_under_a_name_with_the_branch(self):
        out = self.share()

        self.assertEqual(out["asked"], ["GET /api/share"])
        [[name, text]] = out["saved"]
        self.assertEqual(name, "difftate-review-feature-x.json")
        self.assertEqual(json.loads(text), SHARED)
        self.assertEqual(out["toasts"], [["result", "info", "Shared 2 open threads (3 comments) in difftate-review-feature-x.json. "
                                          "Left out: 1 resolved thread, 1 desk check thread, 2 replies."]])

    def test_every_character_a_file_name_cant_have_is_replaced(self):
        names = self.run_page('console.log(JSON.stringify(m.shareName(\'a/b\\\\c:d*e?f"g<h>i|j\\tk-é.1\')));')

        self.assertEqual(names, "difftate-review-a-b-c-d-e-f-g-h-i-j-k-é.1.json")

    def test_with_no_open_threads_share_says_so_and_downloads_nothing(self):
        nothing = {"shared": dict(SHARED, threads=[]), "leftOut": dict(LEFT_OUT, replies=0)}

        out = self.share(replies={"GET /api/share": {"status": 200, "body": nothing}})

        self.assertEqual((out["took"], out["saved"]), (False, []))
        self.assertEqual(out["toasts"], [["result", "info", "There are no open threads to share: nothing was downloaded. "
                                          "Left out: 1 resolved thread, 1 desk check thread."]])

    def test_share_works_in_a_live_review(self):
        self.assertEqual(len(self.share(mode="live")["saved"]), 1)

    def test_share_after_a_checkout_downloads_nothing(self):
        out = self.share(on_branch="other-12345678")

        self.assertEqual((out["took"], out["asked"], out["saved"]), (False, [], []))
        self.assertEqual(out["toasts"], [["refused", "error", "Could not share: another branch is checked out now."]])

    def test_a_shared_file_of_another_branch_is_not_downloaded_as_this_ones(self):
        other = {"shared": dict(SHARED, branch="main"), "leftOut": LEFT_OUT}

        out = self.share(replies={"GET /api/share": {"status": 200, "body": other}})

        self.assertEqual((out["took"], out["saved"]), (False, []))

    def test_a_refused_share_downloads_nothing_and_shows_the_watchers_message(self):
        out = self.share(replies={"GET /api/share": {"status": 409, "body": {"error": "too large"}}})

        self.assertEqual((out["took"], out["saved"]), (False, []))
        self.assertEqual(out["toasts"], [["refused", "error", "Could not share: too large"]])

    def test_import_sends_the_files_content_shows_what_was_added_and_polls_at_once(self):
        out = self.import_file()

        self.assertEqual((out["took"], out["asked"], out["sent"]), (True, ["POST /api/import"], [{"shared": SHARED}]))
        self.assertEqual(out["refreshed"], 1)
        self.assertEqual(out["toasts"], [["result", "info", "Imported 3 comments from Sam (imported): 2 new threads. "
                                          "All are held: read them before you submit."]])

    def test_import_says_how_many_are_on_closed_threads_or_outdated(self):
        answer = {"threads": 1, "comments": 2, "reviewers": ["A (imported)", "B (imported)"], "closed": 1, "outdated": 1}

        [[_, _, text]] = self.import_file(replies={"POST /api/import": {"status": 200, "body": answer}})["toasts"]

        self.assertEqual(text, "Imported 2 comments from A (imported), B (imported): 1 new thread. "
                               "All are held: read them before you submit. "
                               "1 comment is on a resolved or dismissed thread, which stays so: to send it, open that "
                               "thread, then submit it. 1 new thread is outdated: its code isn't in this checkout.")

    def test_a_file_with_nothing_new_says_so(self):
        answer = {"threads": 0, "comments": 0, "reviewers": [], "closed": 0, "outdated": 0}

        out = self.import_file(replies={"POST /api/import": {"status": 200, "body": answer}})

        self.assertEqual(out["toasts"], [["result", "info", "Nothing to import: the review has every comment in theirs.json already."]])

    def test_a_refused_import_shows_the_watchers_message(self):
        why = "the shared file is of branch main, not feature/x"

        out = self.import_file(replies={"POST /api/import": {"status": 409, "body": {"error": why}}})

        self.assertFalse(out["took"])
        self.assertEqual(out["toasts"], [["refused", "error", f"Nothing was imported: {why}"]])

    def test_a_file_that_isnt_json_is_said_so_and_not_sent(self):
        out = self.import_file("not { json")

        self.assertEqual((out["took"], out["asked"]), (False, []))
        self.assertEqual(out["toasts"], [["refused", "error", "Nothing was imported: theirs.json is not a shared file: it is no JSON."]])

    def test_import_after_a_checkout_adds_nothing(self):
        for how in ({"on_branch": "other-12345678"}, {"review": '"the-review-the-picker-opened-on"'}):
            out = self.import_file(**how)

            self.assertEqual((out["took"], out["asked"]), (False, []), how)
            self.assertEqual(out["toasts"], [["refused", "error", "Nothing was imported: another branch is checked out now."]])

    def test_an_import_that_ends_after_a_checkout_is_still_said_naming_its_branch(self):
        out = self.run_page("""
use.api = async (method, ...rest) => {
  const answer = await api(method, ...rest);
  if (method === "POST") s = st.polled(s, { ...s.server, review: { ...s.server.review, id: "other-12345678", branch: "other" } });
  return answer;
};
await m.importReview(use, file("{}"), id);
console.log(JSON.stringify(toasts().filter((t) => t[0] === "result").map((t) => t[2])));""")

        self.assertEqual(out, ["In the review of feature/x: Imported 3 comments from Sam (imported): 2 new threads. "
                               "All are held: read them before you submit."])

    def test_the_result_stays_until_closed(self):
        out = self.run_page(f"""
import {{ toastTimes }} from {json.dumps("file://" + os.path.join(WEB, "toasts.js"))};
await m.importReview(use, file("{{}}"), id);
const timed = [];
toastTimes({{ set: (does, ms) => timed.push(ms), clear: () => {{}} }}, () => {{}})(pageModel(s).toasts);
const before = toasts().length;
s = st.closeToast(s, "result");
console.log(JSON.stringify([timed, before, toasts()]));""")

        self.assertEqual(out, [[], 1, []])

    def test_import_is_off_in_a_live_review_and_says_why(self):
        off = 'console.log(JSON.stringify(pageModel(s).header.importItem));'

        self.assertEqual(self.run_page(off, mode="batched"), {"off": False, "why": ""})
        self.assertEqual(self.run_page(off, mode="live"),
                         {"off": True, "why": "Import needs a Batched review: change to Batched first."})

    def test_import_is_off_while_one_is_under_way_and_text_being_typed_is_kept(self):
        out = self.run_page("""
const { typeIn } = await import("{DRAFTS}");
s = typeIn(s, "general:" + id, "half a thought");
const run = m.importReview(use, file("{}"), id);
const during = pageModel(s).header.importItem.off;
await run;
console.log(JSON.stringify([during, pageModel(s).header.importItem.off, s.own.boxes["general:" + id].text]));""")

        self.assertEqual(out, [True, False, "half a thought"])


if __name__ == "__main__":
    unittest.main()
