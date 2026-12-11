import unittest

from analysis.cri3_grid_design import ANCHORS, GRID, IDENTITY, guard, report


class GridDesignTest(unittest.TestCase):
    def test_guard_crosses_both_periodic_seams(self):
        self.assertEqual(len(guard({(0, 0)})), 9)
        self.assertIn((5, 5), guard({(0, 0)}))
        self.assertNotIn((4, 0), guard({(0, 0)}))
        self.assertEqual(guard(GRID), GRID)

    def test_identity_only_allocates_without_labels_or_seam_leakage(self):
        design = report()
        self.assertEqual(design, report())
        self.assertEqual(design["evidence"], "design-diagnostic-only")
        self.assertTrue(design["requires_solver_symmetry_audit"])
        self.assertEqual(design["identity_only"]["feasible_allocations"], 1)
        example = design["identity_only"]["example_only"]
        test = set().union(*example["held_out_groups"])
        dev = set(example["development"])
        self.assertEqual(len(test), 8)
        self.assertEqual(len(dev), 8)
        self.assertTrue(ANCHORS <= dev)
        self.assertFalse(guard(test) & dev)
        self.assertFalse(test & ANCHORS)

    def test_decorated_rotation_candidates_can_block_the_split(self):
        design = report()
        candidates = design["structural_candidates"]
        self.assertEqual(len(candidates), 3)
        self.assertIn(IDENTITY, {item["matrix"] for item in candidates})
        for item in candidates:
            p = item["site_permutation_zero_based"]
            self.assertEqual(set(p), set(range(8)))
            self.assertEqual(p[:2], [0, 1])
        blocked = design["conditional_on_all_structural_candidates"]
        self.assertEqual(blocked["tile_orbit_sizes"], [36])
        self.assertEqual(blocked["feasible_allocations"], 0)
        self.assertIsNone(blocked["example_only"])

    def test_an_expanded_rotation_closed_design_keeps_seals(self):
        design = report()
        six, nine = design["rotation_closed_patch_alternatives"]
        self.assertEqual(six["feasible_allocations"], 0)
        self.assertEqual(nine["feasible_allocations"], 1)
        example = nine["example_only"]
        dev = {tuple(p) for p in example["development"]}
        self.assertEqual(len(dev), 8)
        self.assertTrue({(3, 0), (6, 3)} <= dev)
        self.assertEqual([len(g) for g in example["held_out_groups"]], [7, 7])
        self.assertEqual(example["distinct_development_orbit_capacity"], 9)
        self.assertEqual(example["single_point_scf_jobs_before_repeats"], 44)
        self.assertEqual(example["representative_scf_jobs_if_solver_equivalence_verified"], 28)
        self.assertEqual([len(g) for g in example["held_out_representatives_if_solver_equivalence_verified"]],
                         [3, 3])
        for matrix in (item["matrix"] for item in design["structural_candidates"]):
            a, b, c, d = matrix
            moved = lambda u, v: ((a * u + b * v) % 9, (c * u + d * v) % 9)
            for group in example["held_out_groups"]:
                self.assertEqual({moved(u, v) for u, v in group}, set(group))
                for u, v in group:
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            self.assertNotIn(moved(u + dx, v + dy), dev)
