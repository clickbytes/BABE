"""Every check of the validator, seen to fail.

A check that has not been seen to fail is not a check. Each case below copies
the repository, breaks one input, runs the validator on the copy and requires
it to fail with the name of the check and of the file. One more test requires
that every check in tools/check.py has a case here, so a rule cannot be added
without its failure.

A case breaks the rule, not a fact about the data: each one writes the record
it needs, so it keeps testing when the records of the project change.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import check  # noqa: E402

CLAIM = """---
id: C-9001
kind: claim
title: "A claim written by the test"
type: computation
status: computed
novelty: unknown
statement_check: not compared
introduced: 0.1.0
sources: []
assumes: []
evidence: [tools/check.py]
proof:
---

## Statement

A statement.

## Evidence

## Alternative explanation

## What would end it

A counterexample.

## Against the source
"""

QUESTION = """---
id: Q-9001
kind: question
title: "A question written by the test"
status: open
needs: [data]
blocks: []
blocked_by: []
answered_by: []
introduced: 0.1.0
---

## The question

A question.

## What would close it

An answer.

## Where it stands
"""


ITERATION = """---
id: I-9001
kind: iteration
title: "An iteration written by the test"
status: planned
question: Q-9001
version: 0.1
opened: 2026-12-03
closed:
---

## Question

A question.

## Prediction, written before the result

A prediction.

## Method

A method.

## Result

## Decision

## What it opens
"""


def read(root, rel):
    with open(os.path.join(root, rel), encoding="utf-8") as f:
        return f.read()


def write(root, rel, text):
    with open(os.path.join(root, rel), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def add(root, rel, text, ident):
    write(root, rel, text)
    write(root, "IDS.txt", read(root, "IDS.txt") + ident + "\n")


def sub(root, rel, old, new):
    text = read(root, rel)
    assert old in text, "%s does not hold %r: the case no longer breaks anything" % (rel, old)
    write(root, rel, text.replace(old, new, 1))


def claim(root, old=None, new=None):
    text = CLAIM if old is None else CLAIM.replace(old, new)
    assert old is None or text != CLAIM
    add(root, "claims/C-9001.md", text, "C-9001")


# Checks that warn and fail nothing: the case requires the warning, and a zero exit.
WARNINGS = ["branch", "readme"]

def current_version(root):
    """The version the copy states in pyproject.toml, so that a case built on it holds at any version."""
    return re.search(r'^version\s*=\s*"([^"]+)"', read(root, "pyproject.toml"), re.M).group(1)


def in_progress(root):
    """Put the copy in the state 'version in progress', whatever state the repository is in."""
    write(root, "CHANGELOG.md", re.sub(r"^## \d+\.\d+\.\d+ \(\d{4}-\d{2}-\d{2}\)\n", "", read(root, "CHANGELOG.md"), flags=re.M))
    write(root, "CITATION.cff", re.sub(r"^date-released:.*\n?", "", read(root, "CITATION.cff"), flags=re.M))


def released(root):
    """Put the copy in the state 'released'."""
    in_progress(root)
    write(root, "CHANGELOG.md", read(root, "CHANGELOG.md").replace("## Unreleased\n", "## Unreleased\n\n## %s (2026-12-03)\n" % current_version(root), 1))
    write(root, "CITATION.cff", read(root, "CITATION.cff").rstrip("\n") + '\ndate-released: "2026-12-03"\n')


# check name -> (function that breaks a copy, file the message must name)
CASES = {
    "frontmatter": (lambda r: claim(r, "kind: claim", "kind: question"), "claims/C-9001.md"),
    "fields": (lambda r: claim(r, "novelty: unknown", "novelty: surprising"), "claims/C-9001.md"),
    "sections": (lambda r: claim(r, "A counterexample.\n", ""), "claims/C-9001.md"),
    "ledger": (lambda r: write(r, "claims/C-9001.md", CLAIM), "claims/C-9001.md"),
    "links": (lambda r: claim(r, "assumes: []", "assumes: [C-9999]"), "claims/C-9001.md"),
    "status": (lambda r: claim(r, "evidence: [tools/check.py]", "evidence: []"), "claims/C-9001.md"),
    "evidence": (lambda r: claim(r, "tools/check.py", "tools/check.py::no_such_function"), "claims/C-9001.md"),
    "sources": (lambda r: claim(r, "statement_check: not compared", "statement_check: found"), "claims/C-9001.md"),
    "ids": (lambda r: write(r, "HYPOTHESIS.md", read(r, "HYPOTHESIS.md") + "\nSee T-9999.\n"), "HYPOTHESIS.md"),
    "version": (lambda r: sub(r, "HYPOTHESIS.md", "**Version:** ", "**Version:** 9."), "HYPOTHESIS.md"),
    "changelog": (lambda r: sub(r, "CHANGELOG.md", "## Unreleased", "## Unreleased\n\n- An entry with no direction."),
                  "CHANGELOG.md"),
    "manuscript": (lambda r: write(r, "manuscript/99-stray.md", "## A section nobody listed\n"),
                   "manuscript/99-stray.md"),
    "generated": (lambda r: write(r, "TODO.md", read(r, "TODO.md") + "\n- a line typed by hand\n"), "TODO.md"),
    # the repository is in progress at 0.1.0; a branch that is another version must refuse it
    "branch": (released, "pyproject.toml", {"RESEARCH_BRANCH": "version/0.98"}),
    "readme": (lambda r: write(r, "tools/readme-template.md", read(r, "tools/readme-template.md") + "\nIt has 37 claims.\n"),
               "tools/readme-template.md"),
    "iteration_plans": (lambda r: add(r, "iterations/I-9001.md", ITERATION, "I-9001"), "plans/I-9001.json"),
}

# Rules inside a check that the table above does not reach, each seen to fail too.
MORE = [
    ("branch", in_progress, "CHANGELOG.md", {"RESEARCH_BRANCH": "main"}),
    ("branch", released, "pyproject.toml", {"RESEARCH_BRANCH": "version/zero"}),
    ("version", lambda r: (in_progress(r), write(r, "CITATION.cff", read(r, "CITATION.cff") + 'date-released: "2026-12-03"\n')),
     "CITATION.cff"),
    ("version", lambda r: (in_progress(r), sub(r, "CHANGELOG.md", "## Unreleased\n", "## Unreleased\n\n## %s (2026-12-03)\n" % current_version(r))),
     "CITATION.cff"),
    ("fields", lambda r: add(r, "iterations/I-9001.md", ITERATION.replace("version: 0.1", "version: one"), "I-9001"),
     "iterations/I-9001.md"),
    ("version", lambda r: add(r, "iterations/I-9001.md", ITERATION.replace("version: 0.1", "version: 0.98"), "I-9001"),
     "iterations/I-9001.md"),
    ("readme", lambda r: write(r, "tools/readme-template.md",
                               read(r, "tools/readme-template.md").replace("<!-- open -->\n", "")), "tools/readme-template.md"),
    ("readme", lambda r: write(r, "tools/readme-template.md",
                               read(r, "tools/readme-template.md") + "\nA promising project.\n"), "tools/readme-template.md"),
    ("generated", lambda r: write(r, "VERSIONS.md", read(r, "VERSIONS.md") + "\n| 9.9.9 | typed by hand |\n"), "VERSIONS.md"),
    ("ledger", lambda r: write(r, "IDS.txt", read(r, "IDS.txt") + "T-9001\n"), "IDS.txt"),
    ("links", lambda r: (add(r, "questions/Q-9001.md", QUESTION.replace("blocks: []", "blocks: [Q-9002]"), "Q-9001"),
                         add(r, "questions/Q-9002.md", QUESTION.replace("Q-9001", "Q-9002"), "Q-9002")),
     "questions/Q-9001.md"),
    ("status", lambda r: add(r, "questions/Q-9001.md", QUESTION.replace("status: open", "status: answered"), "Q-9001"),
     "questions/Q-9001.md"),
    ("status", lambda r: claim(r, "status: computed", "status: derived"), "claims/C-9001.md"),
    ("fields", lambda r: add(r, "questions/Q-9001.md", QUESTION.replace("needs: [data]", "needs: [luck]"), "Q-9001"),
     "questions/Q-9001.md"),
    ("manuscript", lambda r: write(r, "tools/readme-template.md",
                                   read(r, "tools/readme-template.md") + "\n<!-- table: clues -->\n"),
     "tools/readme-template.md"),
    ("evidence", lambda r: claim(r, "proof:", "proof: proofs/C-9001.md"), "claims/C-9001.md"),
]


class Validator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="check-test-")
        cls.clean = os.path.join(cls.tmp, "_base")
        shutil.copytree(ROOT, cls.clean, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".venv"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_on(self, breaker, label, env=None):
        copy = os.path.join(self.tmp, re.sub(r"\W", "-", label))
        shutil.copytree(self.clean, copy)
        if breaker:
            breaker(copy)
        # The branch is injected, never read from the runner: "" means that no branch is known.
        r = subprocess.run([sys.executable, os.path.join(copy, "tools", "check.py")],
                           cwd=copy, capture_output=True, text=True, env={**os.environ, "RESEARCH_BRANCH": "", **(env or {})})
        shutil.rmtree(copy, ignore_errors=True)
        return r

    def test_the_repository_as_it_stands_passes(self):
        r = self.run_on(None, "clean")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_an_added_record_that_breaks_nothing_passes_validation(self):
        # The control for every case built on CLAIM: unbroken, it trips only the generated files.
        r = self.run_on(lambda root: claim(root), "control")
        other = [line for line in r.stdout.split("\n") if line.startswith("[") and not line.startswith("[generated]")]
        self.assertEqual(other, [], r.stdout)

    def test_every_check_has_a_case(self):
        self.assertEqual(sorted(CASES), sorted(name for name, _ in check.CHECKS))

    def test_every_check_is_seen_to_fail(self):
        cases = [(name, *case) for name, case in CASES.items()] + MORE
        for n, (name, breaker, where, *env) in enumerate(cases):
            with self.subTest(check=name, file=where):
                r = self.run_on(breaker, "%s-%d" % (name, n), env[0] if env else None)
                soft = name in WARNINGS
                if not soft:
                    self.assertNotEqual(r.returncode, 0, "the '%s' check let a broken input through" % name)
                prefix = ("warning " if soft else "") + "[%s] %s:" % (name, where)
                hits = [line for line in r.stdout.split("\n") if line.startswith(prefix)]
                self.assertTrue(hits, "no message from '%s' naming %s:\n%s" % (name, where, r.stdout))


if __name__ == "__main__":
    unittest.main()
