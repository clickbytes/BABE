#!/usr/bin/env python3
"""The validator. Standard library only. A warning (`branch`, `readme`) is shown and fails nothing.

    python tools/check.py                 run every check
    python tools/check.py --no-generated  skip the comparison of generated files
    python tools/check.py --list          print the names of the checks

Every rule is a named check, and tests/test_check.py breaks an input for each
one and requires it to fail with a message naming the file. A check that has
not been seen to fail is not a check. To add a rule: write the function, add it
to CHECKS, add its breaking case to the test.
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import records as R  # noqa: E402

# Prose in which a mention of a record's id must name a record that exists.
PROSE = ["HYPOTHESIS.md", "CHANGELOG.md", "analysis/README.md"]

import generate  # noqa: E402

MARKERS = generate.MARKERS
MARKER_RE = generate.ANY_MARKER_RE

# What the README template must carry, so that every part of the page has its computed source.
README_MARKERS = ["statement", "state", "now", "overturned", "standing", "open", "versions"]
# A template states a form and no judgement. This is a lint for the common words of a verdict, not a proof.
JUDGEMENT = re.compile(r"\b(best|better|worse|excellent|robust|significant(ly)?|promising|novel|important|strong(ly)?|"
                       r"remarkable|breakthrough|state-of-the-art|groundbreaking|convincing|proven|unprecedented)\b", re.I)


class State:
    def __init__(self):
        self.records = []
        for kind in R.KINDS:
            self.records.extend(R.load(kind))
        self.good = [r for r in self.records if r["fields"] is not None]
        self.by_id = {r["id"]: r for r in self.good}
        self.errors = []
        self.warnings = []

    def warn(self, check, where, message):
        """A rule of form, not of fact: it is shown and never fails the build."""
        self.warnings.append("[%s] %s: %s" % (check, where, message))

    def err(self, check, where, message):
        self.errors.append("[%s] %s: %s" % (check, where, message))

    def of(self, kind):
        return [r for r in self.good if r["kind"] == kind]


def check_frontmatter(s):
    """Every record file parses, sits in the folder of its kind and is named by its id."""
    for r in s.records:
        prefix = R.KINDS[r["kind"]]["prefix"]
        if not re.match(r"^%s-\d{4}$" % prefix, r["id"]):
            s.err("frontmatter", r["path"], "a %s is named %s-NNNN.md" % (r["kind"], prefix))
        if r["fields"] is None:
            s.err("frontmatter", r["path"], "no frontmatter block between two --- lines")
            continue
        if r["fields"].get("kind") != r["kind"]:
            s.err("frontmatter", r["path"], "kind is '%s', and this folder holds kind '%s'"
                  % (r["fields"].get("kind", ""), r["kind"]))
        if r["fields"].get("id") != r["id"]:
            s.err("frontmatter", r["path"], "id is '%s', and the file is named %s"
                  % (r["fields"].get("id", ""), r["id"]))


def check_fields(s):
    """Required fields are present, lists are lists, and every enumerated value is a known one."""
    for r in s.good:
        spec, f = R.KINDS[r["kind"]], r["fields"]
        for key in spec["required"]:
            if key not in f:
                s.err("fields", r["path"], "field '%s' is missing" % key)
        for key in spec["lists"]:
            if key in f and not isinstance(f[key], list):
                s.err("fields", r["path"], "field '%s' is a list, written [a, b] or []" % key)
        for key, allowed in spec["enums"].items():
            if key in f and f[key] not in allowed:
                s.err("fields", r["path"], "%s is '%s'; it is one of: %s"
                      % (key, f[key], ", ".join(allowed)))
        if not f.get("title"):
            s.err("fields", r["path"], "the title is empty")
        for key in ("introduced", "raised"):
            if key in f and not R.VERSION_RE.match(str(f[key])):
                s.err("fields", r["path"], "%s is '%s'; it is a version, X.Y.Z" % (key, f[key]))
        if "version" in spec["required"] and r["kind"] == "iteration" and "version" in f                 and not R.MINOR_RE.match(str(f["version"])):
            s.err("fields", r["path"], "version is '%s'; an iteration's version is 0.Y" % f["version"])
        for key in ("date", "accessed", "opened"):
            if key in f and not R.DATE_RE.match(str(f[key])):
                s.err("fields", r["path"], "%s is '%s'; it is a date, YYYY-MM-DD" % (key, f[key]))
        if f.get("closed") and not R.DATE_RE.match(str(f["closed"])):
            s.err("fields", r["path"], "closed is '%s'; it is a date, YYYY-MM-DD, or empty" % f["closed"])
        if "needs" in spec["lists"] and isinstance(f.get("needs"), list):
            if not f["needs"]:
                s.err("fields", r["path"], "needs is empty; it holds at least one of: %s" % ", ".join(R.NEEDS))
            for n in f["needs"]:
                if n not in R.NEEDS:
                    s.err("fields", r["path"], "needs holds '%s'; the values are: %s" % (n, ", ".join(R.NEEDS)))


def check_sections(s):
    """Every record has the sections of its kind, and those that carry the record are not empty."""
    for r in s.good:
        spec = R.KINDS[r["kind"]]
        for name in spec["sections"]:
            text = R.section(r["body"], name)
            if text is None:
                s.err("sections", r["path"], "section '## %s' is missing" % name)
            elif name in spec["nonempty"] and not text:
                s.err("sections", r["path"], "section '## %s' is empty" % name)


def check_ledger(s):
    """The ledger of identifiers and the record files agree: nothing deleted, nothing unregistered, nothing reused."""
    listed = R.ledger()
    seen = set()
    for i in listed:
        if i in seen:
            s.err("ledger", R.LEDGER, "%s is listed twice; an identifier is never reused" % i)
        seen.add(i)
    present = {r["id"] for r in s.records}
    for i in sorted(seen - present):
        s.err("ledger", R.LEDGER, "%s is in the ledger and has no file; a record is never deleted, "
              "it changes status" % i)
    for r in s.records:
        if r["id"] not in seen:
            s.err("ledger", r["path"], "%s is not in %s; make records with `python research.py new`"
                  % (r["id"], R.LEDGER))


def _refs(s, r, key, kinds, check="links"):
    out = []
    for i in R.aslist(r, key):
        target = s.by_id.get(i)
        if i == r["id"]:
            s.err(check, r["path"], "%s names the record itself" % key)
        elif target is None:
            s.err(check, r["path"], "%s names %s, which does not exist" % (key, i))
        elif target["kind"] not in kinds:
            s.err(check, r["path"], "%s names %s, which is a %s and not a %s"
                  % (key, i, target["kind"], " or ".join(kinds)))
        else:
            out.append(target)
    return out


def check_links(s):
    """Every reference from one record to another names a record of the right kind, and paired fields agree."""
    for r in s.of("claim"):
        _refs(s, r, "assumes", ["claim"])
        _refs(s, r, "sources", ["source"])
    for r in s.of("question"):
        for t in _refs(s, r, "blocks", ["question"]):
            if r["id"] not in R.aslist(t, "blocked_by"):
                s.err("links", r["path"], "blocks %s, whose blocked_by does not name %s" % (t["id"], r["id"]))
        for t in _refs(s, r, "blocked_by", ["question"]):
            if r["id"] not in R.aslist(t, "blocks"):
                s.err("links", r["path"], "is blocked by %s, whose blocks does not name %s" % (t["id"], r["id"]))
        _refs(s, r, "answered_by", ["claim", "decision", "iteration"])
    for r in s.of("decision"):
        for t in _refs(s, r, "supersedes", ["decision"]):
            if t["fields"].get("superseded_by") != r["id"]:
                s.err("links", r["path"], "supersedes %s, whose superseded_by does not name %s" % (t["id"], r["id"]))
        if r["fields"].get("superseded_by"):
            _refs(s, r, "superseded_by", ["decision"])
    for r in s.of("iteration"):
        _refs(s, r, "question", ["question"])


def check_status(s):
    """A status carries what it requires: a proof, evidence, an answer, a date, a line saying by what."""
    for r in s.of("claim"):
        f = r["fields"]
        status, kind = f.get("status"), f.get("type")
        if status == "assumed" and kind != "assumption":
            s.err("status", r["path"], "status 'assumed' is for a claim of type 'assumption'")
        if kind == "assumption" and status not in ("assumed", "refuted", "withdrawn"):
            s.err("status", r["path"], "an assumption is 'assumed', 'refuted' or 'withdrawn'; "
                  "a result has another type")
        if status == "derived" and not f.get("proof"):
            s.err("status", r["path"], "status 'derived' requires a written proof in the field 'proof'")
        if status in ("checked", "reproduced", "computed") and not R.aslist(r, "evidence"):
            s.err("status", r["path"], "status '%s' requires evidence: a test or a script" % status)
        if status == "refuted" and not (R.aslist(r, "evidence") or f.get("proof")):
            s.err("status", r["path"], "status 'refuted' requires the counterexample as evidence or a proof")
    for r in s.of("question"):
        if r["fields"].get("status") == "answered":
            if not R.aslist(r, "answered_by"):
                s.err("status", r["path"], "status 'answered' requires answered_by to name what answers it")
            if not R.section(r["body"], "Where it stands"):
                s.err("status", r["path"], "status 'answered' requires '## Where it stands' to say how")
    for r in s.of("task"):
        if r["fields"].get("status") != "open" and not R.section(r["body"], "Where it stands"):
            s.err("status", r["path"], "a task that is no longer open says by what under '## Where it stands'")
    for r in s.of("decision"):
        if r["fields"].get("status") == "superseded" and not r["fields"].get("superseded_by"):
            s.err("status", r["path"], "status 'superseded' requires superseded_by")
    for r in s.of("iteration"):
        f = r["fields"]
        if f.get("status") == "closed":
            if not f.get("closed"):
                s.err("status", r["path"], "a closed iteration carries the date it was closed")
            for name in ("Result", "Decision"):
                if not R.section(r["body"], name):
                    s.err("status", r["path"], "a closed iteration fills '## %s'" % name)
        elif f.get("status") in ("planned", "running") and f.get("closed"):
            s.err("status", r["path"], "an iteration that is %s has no closing date" % f.get("status"))


def check_evidence(s):
    """Every piece of evidence a claim names is a file that exists, and a named test is in it."""
    for r in s.of("claim"):
        for item in R.aslist(r, "evidence"):
            rel, _, name = item.partition("::")
            if not os.path.isfile(R.path(rel)):
                s.err("evidence", r["path"], "evidence names %s, which does not exist" % rel)
            elif name and not re.search(r"^\s*def %s\b" % re.escape(name), R.read_text(R.path(rel)), re.M):
                s.err("evidence", r["path"], "evidence names %s in %s, and no such function is there" % (name, rel))
        proof = r["fields"].get("proof")
        if proof and not os.path.isfile(R.path(proof)):
            s.err("evidence", r["path"], "proof names %s, which does not exist" % proof)


def check_sources(s):
    """A source record has its entry in references.bib, and a claim is marked as compared only with a source that was read."""
    keys = R.bibkeys()
    seen = {}
    for r in s.of("source"):
        key = r["fields"].get("bibkey", "")
        if key not in keys:
            s.err("sources", r["path"], "bibkey '%s' is not an entry of references.bib" % key)
        if key in seen:
            s.err("sources", r["path"], "bibkey '%s' already has the record %s" % (key, seen[key]))
        seen[key] = r["id"]
    for r in s.of("claim"):
        mark = r["fields"].get("statement_check")
        if mark in (None, "not compared"):
            continue
        read = [t for t in (s.by_id.get(i) for i in R.aslist(r, "sources"))
                if t and t["fields"].get("reading_level") in R.READ_ENOUGH]
        if not read:
            s.err("sources", r["path"], "statement_check is '%s', and no source it cites was read at least "
                  "as an extract; the honest value is 'not compared'" % mark)
        if not R.section(r["body"], "Against the source"):
            s.err("sources", r["path"], "statement_check is '%s'; '## Against the source' says what text it "
                  "was compared with and what was missing" % mark)


def check_ids(s):
    """An identifier mentioned in a record or in the prose names a record that exists."""
    texts = [(r["path"], R.read_text(R.path(r["path"]))) for r in s.records]
    texts += [(p, R.read_text(R.path(p))) for p in PROSE if os.path.isfile(R.path(p))]
    mdir = R.path("manuscript")
    if os.path.isdir(mdir):
        texts += [("manuscript/" + n, R.read_text(os.path.join(mdir, n)))
                  for n in sorted(os.listdir(mdir)) if n.endswith(".md")]
    known = {r["id"] for r in s.records}
    for where, text in texts:
        for m in R.ID_RE.finditer(text):
            if m.group(0) not in known:
                s.err("ids", where, "mentions %s, and no such record exists" % m.group(0))


def check_version(s):
    """One version number, stated alike in every file; released or in progress, which the changelog decides."""
    v = R.version()
    if not R.VERSION_RE.match(v):
        s.err("version", "pyproject.toml", "version is '%s'; it is X.Y.Z" % v)
        return
    m = re.search(r"^\*\*Version:\*\* (\S+)", R.read_text(R.path("HYPOTHESIS.md")), re.M)
    if not m or m.group(1) != v:
        s.err("version", "HYPOTHESIS.md", "the line '**Version:** %s' is missing or states another version" % v)
    cff = R.read_text(R.path("CITATION.cff"))
    m = re.search(r'^version:\s*"?([^"\s]+)"?', cff, re.M)
    if not m or m.group(1) != v:
        s.err("version", "CITATION.cff", "version is not %s" % v)
    done = R.released()
    dated = re.search(r'^date-released:\s*"?([^"\s]*)"?', cff, re.M)
    if R.state() == "released":
        if done[0][0] != v:
            s.err("version", "CHANGELOG.md", "the newest released section is not %s" % v)
        elif not dated or dated.group(1) != done[0][1]:
            s.err("version", "CITATION.cff", "date-released is not %s, the date of the section for %s" % (done[0][1], v))
    else:
        if done and R.vkey(done[0][0]) >= R.vkey(v):
            s.err("version", "CHANGELOG.md", "version %s is in progress, and the changelog already releases %s"
                  % (v, done[0][0]))
        if dated:
            s.err("version", "CITATION.cff", "version %s is in progress, so date-released is not set yet" % v)
    for r in s.of("iteration"):
        w = str(r["fields"].get("version", ""))
        if R.MINOR_RE.match(w) and R.vkey(w) > R.vkey(R.minor_of(v)):
            s.err("version", r["path"], "the iteration belongs to version %s, which is newer than %s" % (w, v))


def check_branch(s):
    """On a branch version/0.Y the version is 0.Y.Z; on main it is always released."""
    name = R.branch()
    v = R.version()
    if name.startswith("version/"):
        m = R.BRANCH_RE.match(name)
        if not m:
            s.warn("branch", "pyproject.toml", "branch '%s' is not version/0.Y" % name)
        elif R.minor_of(v) != m.group(1):
            s.warn("branch", "pyproject.toml", "branch '%s' holds version %s; on version/0.Y the version is 0.Y.Z"
                  % (name, v))
    elif name == "main" and R.state() != "released":
        s.warn("branch", "CHANGELOG.md", "main holds version %s, which is in progress; main only ever holds a "
              "released version" % v)


def check_changelog(s):
    """Every changelog entry says which way it cut for the hypothesis."""
    log = R.changelog()
    if not log or log[0][0] != "Unreleased":
        s.err("changelog", "CHANGELOG.md", "the first section is '## Unreleased'")
    for heading, entries in log:
        if heading != "Unreleased" and not re.match(r"^\d+\.\d+\.\d+ \(\d{4}-\d{2}-\d{2}\)$", heading):
            s.err("changelog", "CHANGELOG.md", "heading '%s' is not 'X.Y.Z (YYYY-MM-DD)'" % heading)
        for e in entries:
            if not re.match(r"^\[(%s)\] \S" % "|".join(R.DIRECTIONS), e):
                s.err("changelog", "CHANGELOG.md", "an entry under '%s' does not start with [for], "
                      "[against] or [neutral]: %s" % (heading, R.one_line(e, 60)))


def check_manuscript(s):
    """The manuscript's order names files that exist, every section is in it, and every marker is a known one."""
    order_path = R.path("manuscript", "ORDER.txt")
    if not os.path.isfile(order_path):
        s.err("manuscript", "manuscript/ORDER.txt", "is missing")
        return
    order = [x.strip() for x in R.read_text(order_path).split("\n") if x.strip() and not x.startswith("#")]
    for name in order:
        if not os.path.isfile(R.path("manuscript", name)):
            s.err("manuscript", "manuscript/ORDER.txt", "names %s, which does not exist" % name)
    for name in sorted(os.listdir(R.path("manuscript"))):
        if name.endswith(".md") and name not in order:
            s.err("manuscript", "manuscript/" + name, "is not in ORDER.txt, so it reaches no reader")
    files = [("manuscript/" + n) for n in order] + ["tools/readme-template.md"]
    for rel in files:
        if not os.path.isfile(R.path(rel)):
            continue
        for m in MARKER_RE.finditer(R.read_text(R.path(rel))):
            if m.group(1) not in MARKERS:
                s.err("manuscript", rel, "marker '%s' is not known; the markers are: %s"
                      % (m.group(1), ", ".join(MARKERS)))


def _prose(text):
    """What a template says in its own voice: no code, no link targets, no comments."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"`[^`]*`", "", text)
    return re.sub(r"\]\([^)]*\)", "]", text)


def check_readme(s):
    """The README template holds the markers of every part, no number, no date and no verdict."""
    rel = "tools/readme-template.md"
    text = R.read_text(R.path(rel))
    for name in README_MARKERS:
        if "<!-- %s -->" % name not in text:
            s.warn("readme", rel, "marker '%s' is missing: that part of the README has no source" % name)
    prose = _prose(text)
    digit = re.search(r"\S*\d\S*", prose)
    if digit:
        s.warn("readme", rel, "'%s' is a number or a date typed into the template; it comes from the records" % digit.group(0))
    word = JUDGEMENT.search(prose)
    if word:
        s.warn("readme", rel, "'%s' is a judgement; the template states a form, and the records state the rest" % word.group(0))


def check_generated(s):
    """The generated files are what the sources produce now."""
    try:
        import generate
        outputs = generate.outputs()
    except Exception as e:  # a source too broken to generate from is reported, not raised
        s.err("generated", "tools/generate.py", "could not generate from these sources: %s" % e)
        return
    for rel, text in sorted(outputs.items()):
        p = R.path(rel)
        if not os.path.isfile(p):
            s.err("generated", rel, "is missing; run `python build.py`")
        elif R.read_text(p).replace("\r\n", "\n") != text:
            s.err("generated", rel, "is not what the sources produce; run `python build.py` "
                  "and never edit it by hand")


def check_iteration_plans(s):
    """New iterations have valid plans, and closed iterations have no unfinished work."""
    import iteration_plan
    for where, message in iteration_plan.record_errors(R.ROOT, s.by_id):
        s.err("iteration_plans", where, message)


CHECKS = [
    ("frontmatter", check_frontmatter),
    ("fields", check_fields),
    ("sections", check_sections),
    ("ledger", check_ledger),
    ("links", check_links),
    ("status", check_status),
    ("evidence", check_evidence),
    ("sources", check_sources),
    ("ids", check_ids),
    ("version", check_version),
    ("branch", check_branch),
    ("changelog", check_changelog),
    ("manuscript", check_manuscript),
    ("readme", check_readme),
    ("iteration_plans", check_iteration_plans),
    ("generated", check_generated),
]


def run(generated=True):
    s = State()
    for name, fn in CHECKS:
        if name == "generated" and not generated:
            continue
        fn(s)
    return s


def main(argv):
    if "--list" in argv:
        for name, fn in CHECKS:
            print("%-12s %s" % (name, fn.__doc__))
        return 0
    s = run(generated="--no-generated" not in argv)
    for line in s.warnings:
        print("warning " + line)
    for line in s.errors:
        print(line)
    if s.errors:
        print("\n%d problem(s). Nothing was written." % len(s.errors))
        return 1
    print("ok: %d records, %d checks" % (len(s.records), len(CHECKS)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
