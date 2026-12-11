import json
import unittest
from collections import Counter

from analysis.cri3_geometry import DEFAULT_ANCHORS, DEFAULT_MONOLAYER, GeometryError, build_manifest


class CrI3GeometryTest(unittest.TestCase):
    def setUp(self):
        self.anchors = json.loads(DEFAULT_ANCHORS.read_text(encoding="utf-8"))
        self.monolayer = json.loads(DEFAULT_MONOLAYER.read_text(encoding="utf-8"))

    def test_source_geometry_preserves_wrapped_slab_and_gap(self):
        model = build_manifest(self.anchors, self.monolayer, 6.8, 15)
        self.assertEqual(len(model["anchors"]), 2)
        for variant in model["anchors"]:
            atoms = variant["atoms"]
            cell = variant["cell_angstrom"]
            self.assertEqual(cell, model["common_cell_angstrom"])
            self.assertAlmostEqual(cell[2][2], 24.928180436)
            self.assertEqual(Counter((a["layer"], a["element"]) for a in atoms),
                             {("lower", "Cr"): 2, ("upper", "Cr"): 2,
                              ("lower", "I"): 6, ("upper", "I"): 6})
            z = [a["cartesian_angstrom"][2] for a in atoms]
            self.assertTrue(all(0 <= a["fractional"][2] < 1 for a in atoms))
            lower_cr_z = [z[i] for i, a in enumerate(atoms) if a["layer"] == "lower" and a["element"] == "Cr"]
            upper_cr_z = [z[i] for i, a in enumerate(atoms) if a["layer"] == "upper" and a["element"] == "Cr"]
            self.assertAlmostEqual(max(lower_cr_z) - min(lower_cr_z), 0.013599936)
            self.assertAlmostEqual((sum(upper_cr_z) - sum(lower_cr_z)) / 2, 6.8)
            self.assertAlmostEqual(cell[2][2] - max(z) + min(z), 15)
            self.assertAlmostEqual(max(z) + min(z), cell[2][2])
            self.assertNotIn("babe_sign", variant)
            self.assertNotIn("preference", variant)

    def test_only_upper_xy_changes_between_variants(self):
        model = build_manifest(self.anchors, self.monolayer, 6.8, 15)
        variants = {v["id"]: v for v in model["anchors"]}
        for label, shift in {"AB": (2/3, 1/3), "ABprime": (1/3, 0)}.items():
            variant = variants[label]
            lower, upper = variant["atoms"][:8], variant["atoms"][8:]
            for a, b in zip(lower, upper):
                self.assertEqual(a["element"], b["element"])
                for dim in range(2):
                    self.assertAlmostEqual(b["fractional"][dim], (a["fractional"][dim] + shift[dim]) % 1)
                self.assertAlmostEqual(b["cartesian_angstrom"][2] - a["cartesian_angstrom"][2], 6.8)
        self.assertEqual(variants["AB"]["atoms"][:8], variants["ABprime"]["atoms"][:8])

    def test_rejects_overlaps_and_wrong_registry(self):
        with self.assertRaisesRegex(GeometryError, "overlap"):
            build_manifest(self.anchors, self.monolayer, 2, 15)
        with self.assertRaisesRegex(GeometryError, "positive"):
            build_manifest(self.anchors, self.monolayer, 6.8, -15)
        self.anchors["anchors"][0]["registries"][0]["source"] = "S-0024"
        with self.assertRaisesRegex(GeometryError, "Wang"):
            build_manifest(self.anchors, self.monolayer, 6.8, 15)

    def test_refuses_a_permuted_basis_without_translation_transform(self):
        cell = self.monolayer["cell_angstrom"]
        cell[0], cell[1] = cell[1], cell[0]
        with self.assertRaisesRegex(GeometryError, "basis"):
            build_manifest(self.anchors, self.monolayer, 6.8, 15)
