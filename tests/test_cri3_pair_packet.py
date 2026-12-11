import hashlib
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from analysis.cri3_pair_packet import PairError, attest_pair, resolution
from tests.cri3_pair_fixture import artifact, synthetic_packet
from tests.test_cri3_qe_result import fake_log


class PairedProvenanceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.packet = synthetic_packet(self.root)

    def attest(self):
        return attest_pair(self.packet, self.root, min_abs_cr_moment=Decimal("1"))

    def rewrite(self, state, artifact_name, before, after):
        entry = self.packet["runs"][state][artifact_name]
        text = (self.root / entry["path"]).read_text(encoding="utf-8")
        self.assertIn(before, text)
        entry.update(artifact(self.root, entry["path"], text.replace(before, after, 1)))

    def test_matched_pair_uses_internal_energy_and_per_cr_units(self):
        result = self.attest()
        self.assertEqual(result.parallel_order, "parallel")
        self.assertEqual(result.antiparallel_order, "antiparallel")
        self.assertLess(result.antiparallel_tagged_energy_ry, result.parallel_tagged_energy_ry)
        self.assertEqual(result.delta_energy_ry, Decimal("0.00010000"))
        self.assertEqual(result.delta_mev_per_cr, Decimal("0.34014232807475"))
        self.assertEqual(result.chromium_count, 4)
        self.assertEqual(result.summed_accuracy_ry, Decimal("6e-9"))

    def test_hash_binds_output_input_pseudo_and_geometry(self):
        paths = [
            self.packet["runs"]["parallel"]["stdout"],
            self.packet["runs"]["parallel"]["input"],
            self.packet["shared"]["pseudopotentials"][0],
            self.packet["shared"]["executable"],
            self.packet["shared"]["lock"],
            self.packet["geometry"],
        ]
        for item in paths:
            path = self.root / item["path"]
            original = path.read_bytes()
            with self.subTest(path=path.name):
                path.write_bytes(original + b" altered")
                try:
                    with self.assertRaises(PairError):
                        self.attest()
                finally:
                    path.write_bytes(original)

    def test_two_individually_valid_outputs_cannot_be_swapped(self):
        one = self.packet["runs"]["parallel"]["stdout"]
        two = self.packet["runs"]["antiparallel"]["stdout"]
        first = (self.root / one["path"]).read_bytes()
        second = (self.root / two["path"]).read_bytes()
        one.update(artifact(self.root, one["path"], second))
        two.update(artifact(self.root, two["path"], first))
        with self.assertRaises(PairError):
            self.attest()

    def test_magnetic_state_collapse_is_ineligible(self):
        two = self.packet["runs"]["antiparallel"]["stdout"]
        same_order = fake_log((Decimal("2.7"), Decimal("2.6")))
        two.update(artifact(self.root, two["path"], same_order))
        with self.assertRaises(PairError):
            self.attest()

    def test_other_settings_change_is_not_allowed_even_with_valid_hashes(self):
        self.rewrite("antiparallel", "input", "ecutwfc = 50.0", "ecutwfc = 70.0")
        with self.assertRaises(PairError):
            self.attest()

    def test_same_geometry_tampering_in_both_decks_is_rejected(self):
        geometry = json.loads((self.root / self.packet["geometry"]["path"]).read_text(encoding="utf-8"))
        anchor = next(row for row in geometry["anchors"] if row["id"] == "AB")
        cell = anchor["cell_angstrom"][0][0]
        for state in self.packet["runs"]:
            self.rewrite(state, "input", f"{cell:.12f}", f"{cell + 0.1:.12f}")
        with self.assertRaises(PairError):
            self.attest()

    def test_hash_valid_dry_run_and_restarted_decks_are_ineligible(self):
        for before, after in (("nstep = 1", "nstep = 0"), ("from_scratch", "restart")):
            with self.subTest(after=after):
                self.packet = synthetic_packet(self.root)
                for state in self.packet["runs"]:
                    self.rewrite(state, "input", before, after)
                with self.assertRaises(PairError):
                    self.attest()

    def test_matched_decks_still_reject_saved_state_and_constraints(self):
        edits = (
            ("&ELECTRONS\n", "&ELECTRONS\n  startingpot = 'file',\n"),
            ("&ELECTRONS\n", "&ELECTRONS\n  startingwfc = 'file',\n"),
            ("  nspin = 2,", "  nspin = 2,\n  tot_magnetization = 0,"),
            ("  nspin = 2,", "  nspin = 2,\n  constrained_magnetization = 'atomic',"),
            ("  ecutwfc = 50.0,", "  ecutwfc = 50.0, tot_magnetization = 0,"),
        )
        for before, after in edits:
            with self.subTest(after=after):
                self.packet = synthetic_packet(self.root)
                for state in self.packet["runs"]:
                    self.rewrite(state, "input", before, after)
                with self.assertRaises(PairError):
                    self.attest()

    def test_missing_internal_energy_cannot_fall_back_to_tagged_total(self):
        self.rewrite("parallel", "stdout", "internal energy E=F+TS", "other energy")
        with self.assertRaises(PairError):
            self.attest()

    def test_stderr_distinguishes_benign_note_from_fatal_marker(self):
        run = self.packet["runs"]["parallel"]
        path = run["stderr"]["path"]
        run["stderr"] = artifact(self.root, path, "Note: IEEE_UNDERFLOW_FLAG IEEE_DENORMAL\n")
        self.assertEqual(self.attest().parallel_order, "parallel")
        run["stderr"] = artifact(self.root, path, "Abort(1) on node 0: application called MPI_Abort()\n")
        with self.assertRaisesRegex(PairError, "stderr contains a fatal marker"):
            self.attest()

    def test_tampered_layer_map_and_denominator_rejected(self):
        geom = self.packet["geometry"]
        manifest = json.loads((self.root / geom["path"]).read_text(encoding="utf-8"))
        row = next(item for item in manifest["anchors"] if item["id"] == "AB")
        row["atoms"][0]["layer"] = "upper"
        geom.update(artifact(self.root, geom["path"], json.dumps(manifest)))
        with self.assertRaises(PairError):
            self.attest()
        self.packet = synthetic_packet(self.root)
        self.packet["target"]["normalization"]["cr_count"] = 16
        with self.assertRaises(PairError):
            self.attest()

    def test_relative_path_never_escapes_packet_root(self):
        for path in ("../outside.lock", "D:/outside.lock", r"\outside.lock", "/outside.lock"):
            with self.subTest(path=path):
                self.packet["shared"]["lock"]["path"] = path
                with self.assertRaises(PairError):
                    self.attest()

    def test_same_scratch_path_and_bad_pseudo_lookup_are_ineligible(self):
        for before, after in (("'./tmp'", "'../common'"), ("'../../shared/pseudo'", "'./no-pseudo'")):
            with self.subTest(after=after):
                self.packet = synthetic_packet(self.root)
                for state in self.packet["runs"]:
                    self.rewrite(state, "input", before, after)
                with self.assertRaises(PairError):
                    self.attest()

    def test_bad_whitespace_file_is_not_its_hashed_binary_equivalent(self):
        entry = self.packet["runs"]["parallel"]["input"]
        actual = (self.root / entry["path"]).read_bytes()
        self.assertEqual(hashlib.sha256(actual).hexdigest(), entry["sha256"])
        (self.root / entry["path"]).write_bytes(actual.replace(b"\n", b"\r\n"))
        with self.assertRaises(PairError):
            self.attest()


class ResolutionTest(unittest.TestCase):
    def test_uncertainty_or_resolution_dominates_both_signs_symmetrically(self):
        for delta, uncertainty, floor, expected in (
            ("0", "0", "0", "unresolved"),
            ("0.10", "0.10", "0.025", "unresolved"),
            ("-0.10", "0.10", "0.025", "unresolved"),
            ("0.024", "0.01", "0.025", "unresolved"),
            ("-0.025", "0.01", "0.025", "unresolved"),
            ("0.101", "0.10", "0.025", "parallel"),
            ("-0.101", "0.10", "0.025", "antiparallel"),
        ):
            with self.subTest(delta=delta):
                self.assertEqual(resolution(*(Decimal(x) for x in (delta, uncertainty, floor))), expected)

    def test_invalid_errors_rejected_not_silently_inverted(self):
        for uncertainty, floor in (("-1", "0"), ("0", "-1"), ("NaN", "0"), ("0", "Infinity")):
            with self.subTest(uncertainty=uncertainty, floor=floor):
                with self.assertRaises(PairError):
                    resolution(Decimal("1"), Decimal(uncertainty), Decimal(floor))
