"""The two ways to change a record, `new` and `set`, and the queries.

Run on a copy; the repository is not touched. Every test makes the records it
needs, so the suite keeps passing when the project's own records change.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PROBE = """import unittest


class Probe(unittest.TestCase):
    def test_probe(self):
        self.assertEqual(1 + 1, 2)
"""


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cli-test-")
        self.copy = os.path.join(self.tmp, "copy")
        shutil.copytree(ROOT, self.copy, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".venv"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_py(self, *args):
        return subprocess.run([sys.executable] + list(args), cwd=self.copy, capture_output=True, text=True)

    def read(self, rel):
        with open(os.path.join(self.copy, rel), encoding="utf-8") as f:
            return f.read()

    def write(self, rel, text):
        with open(os.path.join(self.copy, rel), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def new(self, *args):
        """Make a record, fill its empty sections, and return (id, path)."""
        r = self.run_py("research.py", "new", *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rel = re.search(r"^made (\S+)", r.stdout, re.M).group(1)
        return os.path.basename(rel)[:-3], rel

    def fill(self, rel, *sections):
        text = self.read(rel)
        for name in sections:
            text = text.replace("## %s\n" % name, "## %s\n\nText written by the test.\n" % name, 1)
        self.write(rel, text)

    def test_new_takes_the_next_identifier_and_registers_it(self):
        first, _ = self.new("task", "One")
        second, rel = self.new("task", 'Check the "second" reading', "--sort", "decide", "--needs", "author, person")
        self.assertEqual(int(second[2:]), int(first[2:]) + 1)
        text = self.read(rel)
        self.assertIn("id: %s" % second, text)
        self.assertIn("title: \"Check the 'second' reading\"", text)
        self.assertIn("sort: decide", text)
        self.assertIn("needs: [author, person]", text)
        ledger = self.read("IDS.txt").split("\n")
        self.assertEqual(ledger.count(first), 1)
        self.assertEqual(ledger.count(second), 1)

    def test_a_new_record_is_refused_until_its_sections_are_filled(self):
        ident, rel = self.new("claim", "An empty claim")
        r = self.run_py("build.py", "--check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("[sections] %s" % rel, r.stdout)
        self.fill(rel, "Statement", "What would end it")
        self.assertEqual(self.run_py("build.py").returncode, 0)
        self.assertEqual(self.run_py("build.py", "--check").returncode, 0)

    def test_set_changes_one_field_and_rebuilds(self):
        ident, rel = self.new("question", "A question")
        self.fill(rel, "The question", "What would close it")
        r = self.run_py("research.py", "set", ident, "status", "open")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("status: open", self.read(rel))
        self.assertIn(ident, self.read("OPEN_QUESTIONS.md"))
        self.assertEqual(self.run_py("build.py", "--check").returncode, 0)

    def test_set_is_undone_when_the_validator_refuses_it(self):
        ident, rel = self.new("task", "A task")
        self.fill(rel, "The item")
        before = self.read(rel)
        r = self.run_py("research.py", "set", ident, "status", "done")
        self.assertNotEqual(r.returncode, 0, "a task was closed without a line saying by what")
        self.assertIn("[status] %s" % rel, r.stdout)
        self.assertEqual(before, self.read(rel))

    def test_an_identifier_is_never_changed(self):
        ident, rel = self.new("task", "A task")
        r = self.run_py("research.py", "set", ident, "id", "T-9009")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("id: %s" % ident, self.read(rel))

    def test_the_queries_run(self):
        ident, rel = self.new("question", "A question")
        self.fill(rel, "The question", "What would close it")
        for args in (["stat"], ["work"], ["context", ident], ["show", ident]):
            r = self.run_py("research.py", *args)
            self.assertEqual(r.returncode, 0, "%s: %s" % (args, r.stdout + r.stderr))
            self.assertTrue(r.stdout.strip())
        self.assertIn(ident, self.run_py("research.py", "work").stdout)

    def test_the_evidence_of_a_claim_runs(self):
        self.write("tests/test_probe.py", PROBE)
        ident, rel = self.new("claim", "A claim with a test", "--type", "computation", "--status", "computed",
                              "--evidence", "tests/test_probe.py::test_probe")
        self.fill(rel, "Statement", "What would end it")
        r = self.run_py("research.py", "check", ident)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("test_probe", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
