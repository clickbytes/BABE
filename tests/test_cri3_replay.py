import json
import tempfile
import unittest
from pathlib import Path

from analysis import cri3_replay


class CrI3ReplayTest(unittest.TestCase):
    def test_reference_has_both_signs_and_preserves_distinct_frames(self):
        data = cri3_replay.load_reference(cri3_replay.DEFAULT)
        by_id = {row["id"]: row for row in data["anchors"]}
        self.assertEqual(by_id["AB"]["babe_sign"], 1)
        self.assertEqual(by_id["ABprime"]["babe_sign"], -1)
        self.assertEqual(by_id["ABprime"]["sensitivity"], "changes-with-U-in-source")
        self.assertNotEqual(*[row["frame"] for row in by_id["ABprime"]["registries"]])
        self.assertTrue(all(not row["geometry_ready"] for row in by_id.values()))

    def test_reversed_sign_is_rejected(self):
        data = cri3_replay.load_reference(cri3_replay.DEFAULT)
        data["anchors"][0]["babe_sign"] *= -1
        with tempfile.TemporaryDirectory(dir=cri3_replay.ROOT) as directory:
            path = Path(directory) / "reversed.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "reversed BABE sign"):
                cri3_replay.load_reference(path)

    def test_plausible_but_unreviewed_shift_is_rejected(self):
        data = cri3_replay.load_reference(cri3_replay.DEFAULT)
        data["anchors"][1]["registries"][0]["shift"][0] = "1/2"
        with tempfile.TemporaryDirectory(dir=cri3_replay.ROOT) as directory:
            path = Path(directory) / "changed.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "differ from the reviewed"):
                cri3_replay.load_reference(path)
