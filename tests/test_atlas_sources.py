import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analysis.binding_energy import SAMPLE
from atlas.datasets import (
    _verified_bytes,
    parse_ionization,
    parse_nuclides,
    sulfur_experiment,
)


NIST_HEADER = (
    b"At. num\tSp. Name\tIon Charge\tPrefix\tIonization Energy (eV)\t"
    b"Suffix\tUncertainty (a) (eV)\t\r\n"
)


class AtlasSourceTests(unittest.TestCase):
    def test_nist_export_status_uncertainty_and_footer(self):
        source = NIST_HEADER + (
            b'"1"\t"H I"\t"0"\t"("\t"13.6"\t")"\t"0"\t\r\n'
            b'"2"\t"He I"\t"0"\t""\t"24.6"\t""\t""\t\r\n'
            b'"2"\t"He II"\t"1"\t""\t"54.4"\t""\t""\t\r\n'
            b'"59"\t"Pr I"\t"0"\t"["\t"5.47"\t"]"\t"0.01"\t\r\n'
            b"Notes:\r\n(a) Uncertainty of some values is unknown.\r\n"
        )
        rows = {row["z"]: row for row in parse_ionization(source)}
        self.assertEqual(len(rows), 118)
        self.assertEqual((rows[1]["status"], rows[1]["value"], rows[1]["uncertainty"]),
                         ("theoretical", 13.6, 0))
        self.assertEqual((rows[2]["status"], rows[2]["value"], rows[2]["uncertainty"]),
                         ("evaluated", 24.6, None))
        self.assertEqual((rows[59]["status"], rows[59]["value"], rows[59]["uncertainty"]),
                         ("estimated", 5.47, 0.01))
        self.assertEqual((rows[3]["status"], rows[3]["value"]), ("missing", None))

    def test_malformed_or_unknown_nist_rows_fail(self):
        cases = {
            "unknown neutral atom": b"119\tX I\t0\t\t6.0\t\t\n",
            "nonfinite energy": b"1\tH I\t0\t\tNaN\t\t\n",
            "invalid energy": b"1\tH I\t0\t\tunknown\t\t\n",
            "duplicate atom": b"1\tH I\t0\t\t13.6\t\t\n" * 2,
        }
        for description, rows in cases.items():
            with self.subTest(description=description), self.assertRaises(ValueError):
                parse_ionization(NIST_HEADER + rows)
        with self.assertRaisesRegex(ValueError, "energy in eV"):
            parse_ionization(NIST_HEADER.replace(b"Energy (eV)", b"Energy (keV)"))

    def test_prediction_with_reference_withheld_or_estimated(self):
        inputs = [
            {"z": 7, "value": 14.5, "status": "evaluated"},
            {"z": 8, "value": 13.5, "status": "evaluated"},
            {"z": 15, "value": 10.5, "status": "evaluated"},
        ]
        for status, value in (("missing", None), ("estimated", 10.3)):
            with self.subTest(status=status):
                result = sulfur_experiment([*inputs, {"z": 16, "value": value, "status": status}])
                self.assertEqual(result["prediction"], 9.5)
                self.assertEqual(result["persistence"], 10.5)
                self.assertIsNone(result["reference"])
                self.assertIsNone(result["residual"])
                self.assertIsNone(result["persistence_residual"])

    def test_snapshot_rejects_changed_bytes_even_at_same_size(self):
        original = b"snapshot"
        path = "snapshot.tsv"
        manifest = {path: {"size": len(original), "sha256": hashlib.sha256(original).hexdigest()}}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / path).write_bytes(original)
            self.assertEqual(_verified_bytes(root, path, manifest), original)
            (root / path).write_bytes(b"Snapshot")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                _verified_bytes(root, path, manifest)

    def test_ame_estimated_binding_is_visible_but_excluded_from_fit(self):
        content = "\n".join((SAMPLE[2], SAMPLE[3])).encode("ascii")
        # Two rows exercise the source flags, so no numerical fit is possible.
        with patch("atlas.datasets.binding_energy.fit", return_value=[0.0] * 5) as fit:
            rows = {row["symbol"]: row for row in parse_nuclides(content)}
        self.assertEqual(rows["Li"]["status"], "estimated")
        self.assertAlmostEqual(rows["Li"]["b"], -6.801)
        self.assertEqual(rows["Fe"]["status"], "measured")
        self.assertAlmostEqual(rows["Fe"]["b"], 492.2599528)
        self.assertEqual(len(fit.call_args_list), 2)
        self.assertEqual([row["el"] for row in fit.call_args_list[0].args[0]], ["Fe"])
        self.assertEqual(fit.call_args_list[1].args[0], [])
