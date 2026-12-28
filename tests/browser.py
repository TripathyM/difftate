"""What the tests of the browser view share: node runs one of the page's DOM-free modules (web/), and
gets API answers shaped like the released transcript of the review API."""
import json
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "lib", "difftate", "adapters", "inbound", "review_api", "web")
RELEASED = os.path.join(ROOT, "tests", "fixtures", "review_api_released.json")
# What the toasts of a page's model say (web/toasts.js), "" for nothing: its errors, and what
# the reviewer's last change did
TOASTED = """const toastText = (page, which) => page.toasts.filter(which).map((t) => t.text).join(" ");
const problemOf = (page) => toastText(page, (t) => t.kind === "error");
const noticeOf = (page) => toastText(page, (t) => t.id === "notice");
"""


# As much of a document as drawing the page needs: a tree of nodes, each with its attributes, and
# click() runs its "click" listener. all(n) is <n> and every node inside it
DOCUMENT = """
const node = (tag) => ({
  tag, children: [], parent: null, className: "", textContent: "", dataset: {}, attrs: {}, listeners: {},
  setAttribute(k, v) { this.attrs[k] = v; }, addEventListener(k, f) { this.listeners[k] = f; }, click() { this.listeners.click?.(); },
  contains: () => false, replaceWith() {},
  getBoundingClientRect: () => ({ top: 0, bottom: 0 }),
  get classList() {
    const names = () => this.className.split(" ").filter(Boolean);
    return {
      contains: (name) => names().includes(name),
      toggle: (name, on) => { this.className = [...names().filter((n) => n !== name), ...(on ? [name] : [])].join(" "); },
    };
  },
  append(...added) { for (const c of added) if (typeof c !== "string") this.insertBefore(c, null); },
  insertBefore(c, ref) { c.remove(); c.parent = this; this.children.splice(ref ? this.children.indexOf(ref) : this.children.length, 0, c); },
  replaceChildren(...added) { for (const c of [...this.children]) c.remove(); this.append(...added); },
  remove() { if (this.parent) this.parent.children.splice(this.parent.children.indexOf(this), 1); this.parent = null; },
});
const byId = new Map();
globalThis.document = {
  createElement: node, createElementNS: (_, tag) => node(tag), activeElement: null,
  getElementById: (id) => byId.get(id) ?? byId.set(id, node("div")).get(id),
};
const all = (n) => [n, ...n.children.flatMap(all)];
"""


def run_js(module, body):
    """Run <body> in node with web/<module>.js imported as m; "{DIFF}",
    "{STATE}", "{API}", "{DRAFTS}", "{ACTIONS}", "{PAGE}", "{POLL}", "{FILES}", "{SETTINGS}",
    "{PICKER}", "{UNREAD}", "{CLAIMS}" and "{LONG}" in it name web/diff.js and web/state.js, api.js, drafts.js,
    actions.js, page.js, poll.js, files_changed.js, settings.js, picker.js, unread.js, claims.js and long_threads.js. <body> may use TOASTED's functions, and prints
    JSON: what it printed."""
    path = "file://" + os.path.join(WEB, module + ".js")
    for name, other in (("DIFF", "diff.js"), ("STATE", "state.js"),
                        ("API", "api.js"), ("DRAFTS", "drafts.js"),
                        ("ACTIONS", "actions.js"), ("PAGE", "page.js"),
                        ("POLL", "poll.js"), ("FILES", "files_changed.js"),
                        ("SETTINGS", "settings.js"), ("PICKER", "picker.js"),
                        ("UNREAD", "unread.js"), ("CLAIMS", "claims.js"), ("LONG", "long_threads.js")):
        body = body.replace(f'"{{{name}}}"', json.dumps("file://" + os.path.join(WEB, other)))
    script = f"import * as m from {json.dumps(path)};\n{TOASTED}{body}"
    run = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30)
    if run.returncode:
        raise AssertionError(run.stderr)
    return json.loads(run.stdout)


def released(method, path, having=bool):
    """The first answer the released transcript shows for <method> <path> that <having> accepts
    (default: not empty)."""
    with open(RELEASED) as f:
        steps = json.load(f)
    return next(s["answer"] for s in steps if s["request"][:2] == [method, path] and s["status"] == 200
                and having(s["answer"]))


def changed(path, *lines):
    """One modified file of a unified diff, as the changeset's "diff" has it."""
    return "".join(line + "\n" for line in (f"diff --git a/{path} b/{path}", f"--- a/{path}", f"+++ b/{path}",
                                            *(lines or ("@@ -1 +1 @@", "-old", "+new"))))


def answers(**changes):
    """One poll's answers, as web/poll.js gives them: the released transcript's, with <changes>."""
    return dict({
        "review": dict(released("GET", "/api/review"), warnings=[]),
        "mode": released("GET", "/api/mode"),
        "agent": released("GET", "/api/agent"),
        "changeset": released("GET", "/api/changeset"),
        "threads": released("GET", "/api/threads"),
        "viewed": [],
        "reviewPath": None,
        "claims": {"deskCheck": None, "problem": None},
        "reviewPathRun": None,
        "done": released("GET", "/api/done", lambda a: not a["done"]),
    }, **changes)
