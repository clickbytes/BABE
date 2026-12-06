"""The findings the clickbytes index reads: a document that parses, has every key of its schema, and reports
every claim once, in the words of its record. Holds with or without the worked example."""

import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import findings as F  # noqa: E402
import records as R  # noqa: E402


class Findings(unittest.TestCase):
    def setUp(self):
        self.data = F.collect()

    def test_every_key_of_the_schema_is_there(self):
        self.assertEqual(self.data["schema"], F.SCHEMA)
        for key in F.KEYS:
            self.assertIn(key, self.data, "the findings lack the key '%s'" % key)

    def test_every_claim_is_reported_once(self):
        recorded = sorted(r["id"] for r in R.load("claim") if r["fields"] is not None)
        reported = [c["id"] for c in self.data["claims"]]
        self.assertEqual(sorted(reported), recorded)
        self.assertEqual(len(reported), len(set(reported)), "a claim is reported twice")

    def test_counts_agree_with_the_claims(self):
        self.assertEqual(sum(self.data["counts"]["claims"].values()), len(self.data["claims"]))
        for c in self.data["claims"]:
            self.assertIn(c["status"], R.KINDS["claim"]["enums"]["status"], c["id"])

    def test_overturned_are_the_refuted_and_the_withdrawn(self):
        fallen = sorted(c["id"] for c in self.data["claims"] if c["status"] in ("refuted", "withdrawn"))
        self.assertEqual(sorted(self.data["overturned"]), fallen)

    def test_the_command_prints_the_document(self):
        r = subprocess.run([sys.executable, os.path.join("tools", "findings.py")], cwd=ROOT, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        printed = json.loads(r.stdout.decode("utf-8"))
        self.assertEqual(printed, json.loads(F.render()))


if __name__ == "__main__":
    unittest.main()
