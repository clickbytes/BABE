import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analysis import cri3_qe_dry_run as dry
from analysis import cri3_qe_verify as verifier


class QEInputTest(unittest.TestCase):
    def test_completion_cannot_be_confused_with_initialization(self):
        setup = """Program PWSCF v.7.6 starts
number of atoms/cell = 16
Hubbard projectors: ortho-atomic
Writing config-init to output data dir
JOB DONE.
"""
        self.assertTrue(all(verifier.inspect_log(setup).values()))
        self.assertFalse(all(verifier.inspect_log("JOB DONE.").values()))
        for invalid in ("convergence has been achieved", "!    total energy = -1.0 Ry", "JOB DONE."):
            self.assertFalse(all(verifier.inspect_log(setup + invalid).values()))

    def test_tracked_runtime_report_has_four_successful_syntax_checks(self):
        path = dry.ROOT / "data/materials/qe76-initialization-20261211.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(report["qe_executable_sha256"], verifier.QE_SHA256)
        self.assertTrue(report["passed"])
        self.assertEqual({row["name"] for row in report["jobs"]},
                         {f"{a}_{s}" for a in dry.ANCHOR_ORDER for s in dry.STATE_ORDER})
        for row in report["jobs"]:
            self.assertEqual(row["exit_code"], 0)
            self.assertTrue(row["passed"])
            self.assertTrue(all(row["checks"].values()))
            for key in ("deck_sha256", "stdout_sha256", "stderr_sha256"):
                self.assertRegex(row[key], r"^[0-9a-f]{64}$")

    def test_bad_pseudopotential_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            (path / dry.PSEUDOPOTENTIALS["Cr"]["filename"]).write_bytes(b"bad")
            with self.assertRaisesRegex(dry.DryRunError, "SHA256 mismatch"):
                dry.build_output(path)

    def test_four_decks_are_dry_and_only_change_seed_within_anchor(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            mock = {}
            for element, info in dry.PSEUDOPOTENTIALS.items():
                contents = element.encode()
                (path / info["filename"]).write_bytes(contents)
                mock[element] = {**info, "sha256": hashlib.sha256(contents).hexdigest()}
            with patch.object(dry, "PSEUDOPOTENTIALS", mock):
                manifest, decks, extras = dry.build_output(path)
            self.assertEqual(len(decks), 4)
            self.assertEqual(json.loads(extras["manifest.json"]), manifest)
            self.assertIsNone(manifest["scores_or_energies"])
            self.assertFalse(manifest["formal_settings_approved"])
            for job in manifest["jobs"]:
                deck = decks[job["deck"]]
                self.assertEqual(job["deck_sha256"], hashlib.sha256(deck).hexdigest())
                self.assertIn(b"nstep = 0", deck)
                self.assertIn(b"restart_mode = 'from_scratch'", deck)
                self.assertIn(b"occupations = 'smearing'", deck)
                self.assertNotIn(b"tot_magnetization", deck)
                self.assertIn(b"U Cr1-3d", deck)
                self.assertIn(b"U Cr2-3d", deck)
            for anchor in ("AB", "ABprime"):
                fm = decks[f"{anchor}_parallel/input.in"]
                afm = decks[f"{anchor}_antiparallel/input.in"]
                drop_identifier = lambda deck: re.sub(rb"^ +prefix = .*?\n", b"", deck, flags=re.M)
                self.assertEqual(
                    drop_identifier(fm).replace(b"magnetization(2) = 0.3", b"magnetization(2) = -0.3"),
                    drop_identifier(afm),
                )
            out = path / "packet"
            dry.write_output(out, {**decks, **extras})
            self.assertTrue((out / "AB_parallel/input.in").is_file())
            self.assertTrue((out / "pseudo" / mock["Cr"]["filename"]).is_file())
            with self.assertRaisesRegex(dry.DryRunError, "existing output"):
                dry.write_output(out, {**decks, **extras})
