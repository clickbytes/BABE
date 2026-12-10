"""Synthetic checks of the acquisition simulator and its label boundary."""

import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analysis.binding_energy import formula
from atlas.acquisition_data import Coordinate, Partition, order_key

if importlib.util.find_spec("numpy") is not None:
    from atlas import acquisition
    from atlas.acquisition import Episode, curve_area, episode_score, evaluate_episode, random_policy
    from atlas.acquisition_policy import uncertainty_choice


class ProtocolHashTests(unittest.TestCase):
    def test_hash_uses_only_canonical_public_coordinate_fields(self):
        digest = hashlib.sha256(b"babe-acq-v1|random|19|8|11").hexdigest()
        self.assertEqual(order_key("random", 19, *Coordinate(8, 11)), digest)
        self.assertNotEqual(order_key("random", 19, 11, 8), digest)
        with self.assertRaises(ValueError):
            order_key("random", -19, 8, 11)
        with self.assertRaises(ValueError):
            order_key("random", True, 8, 11)


@unittest.skipUnless(importlib.util.find_spec("numpy") is not None, "optional NumPy for acquisition")
class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        pool = tuple(Coordinate(z, n) for z in range(8, 20) for n in range(11, 15))
        scoring = (Coordinate(8, 15), Coordinate(8, 16), Coordinate(19, 18))
        self.partition = Partition("synthetic", pool, scoring)
        self.start = pool[::2]
        self.targets = {
            coordinate: formula((15.0, 17.0, 0.7, 23.0, 11.0), *coordinate)
            + ((coordinate.z * coordinate.n) % 13 - 6) / 5
            for coordinate in (*pool, *scoring)
        }

    def evaluate(self, targets, policy, budget=4):
        return evaluate_episode(self.partition, targets, self.start, policy, seed=19, budget=budget)

    def test_command_round_trip_preserves_coordinate_manifest(self):
        manifest = {"scoring": (Coordinate(8, 15), Coordinate(19, 18))}
        prepared = {"manifest": manifest, "protocol_sha256": "synthetic"}
        development = {"decision": "proceed", "baseline": "random"}
        frozen = [0.0, 0.1, 0.2, 0.3]
        with tempfile.TemporaryDirectory(dir=acquisition.ROOT) as directory:
            baseline_path, freeze_path, final_path = (str(Path(directory) / f"{name}.json")
                                                      for name in ("development", "freeze", "final"))
            with (patch.object(acquisition, "prepare", side_effect=lambda root: dict(prepared)),
                  patch.object(acquisition, "load_acquisition", return_value=self.partition),
                  patch.object(acquisition, "compare_development", return_value=development),
                  patch.object(acquisition, "ledger_sha256", return_value="test ledger"),
                  patch.object(acquisition, "review_development") as review,
                  patch.object(acquisition, "train_policy", return_value=frozen),
                  patch.object(acquisition, "compare_final", return_value={"decision": "no detected advantage"}) as score):
                acquisition.main(["development", "--output", baseline_path])
                acquisition.main(["train", baseline_path, "--output", freeze_path])
                self.assertEqual(review.call_args.args[0]["development"], development)
                acquisition.main(["final", freeze_path, "--output", final_path])
                score.assert_called_once_with(self.partition, "random", frozen)
                self.assertEqual(json.loads(Path(final_path).read_text())["final"]["decision"], "no detected advantage")

    def test_command_does_not_train_after_stop_or_manually_changed_protocol(self):
        prepared = {"manifest": {}, "protocol_sha256": "synthetic"}
        with tempfile.TemporaryDirectory(dir=acquisition.ROOT) as directory:
            baseline_path = Path(directory) / "development.json"
            freeze_path = Path(directory) / "freeze.json"
            with (patch.object(acquisition, "prepare", side_effect=lambda root: dict(prepared)),
                  patch.object(acquisition, "load_acquisition", return_value=self.partition),
                  patch.object(acquisition, "ledger_sha256", return_value="test ledger"),
                  patch.object(acquisition, "compare_development", return_value={"decision": "stop", "baseline": "random"}),
                  patch.object(acquisition, "train_policy") as train):
                acquisition.main(["development", "--output", str(baseline_path)])
                with self.assertRaises(SystemExit):
                    acquisition.main(["train", str(baseline_path), "--output", str(freeze_path)])
                prepared["protocol_sha256"] = "changed"
                with self.assertRaises(SystemExit):
                    acquisition.main(["train", str(baseline_path), "--output", str(freeze_path)])
                train.assert_not_called()
                self.assertFalse(freeze_path.exists())

    def test_random_policy_follows_hash_order_independently_of_input_order(self):
        expected = sorted(set(self.partition.pool) - set(self.start), key=lambda coordinate: (
            hashlib.sha256(("babe-acq-v1|random|19|%d|%d" % coordinate).encode()).hexdigest(),
            coordinate,
        ))
        self.assertEqual(self.evaluate(self.targets, random_policy).actions, tuple(expected[:4]))
        self.assertEqual(random_policy({}, tuple(reversed(expected)), 19, 0), expected[0])

    def test_perturbing_unrevealed_pool_labels_preserves_prefix(self):
        reference = self.evaluate(self.targets, uncertainty_choice)
        protected = {*self.start, *reference.actions[:2]}
        changed = {
            coordinate: value + 1000 if coordinate in self.partition.pool and coordinate not in protected else value
            for coordinate, value in self.targets.items()
        }
        self.assertEqual(self.evaluate(changed, uncertainty_choice).actions[:2], reference.actions[:2])

    def test_scoring_labels_never_change_actions(self):
        def probed_policy(visible, candidates, seed, step):
            self.assertTrue(set(visible).isdisjoint(candidates))
            self.assertTrue(set(visible).isdisjoint(self.partition.scoring))
            self.assertTrue(set(candidates).isdisjoint(self.partition.scoring))
            self.assertEqual(len(visible), len(self.start) + step)
            return uncertainty_choice(visible, candidates, seed, step)

        reference = self.evaluate(self.targets, probed_policy)
        changed = dict(self.targets)
        for coordinate in self.partition.scoring:
            changed[coordinate] += 1000
        reevaluated = self.evaluate(changed, probed_policy)
        self.assertEqual(reevaluated.actions, reference.actions)
        self.assertNotEqual(reevaluated.chain_curves, reference.chain_curves)
        self.assertGreater(episode_score(reevaluated), episode_score(reference))

    def test_policy_cannot_reveal_scoring_or_already_visible_rows(self):
        for forbidden in (self.partition.scoring[0], self.start[0]):
            with self.subTest(forbidden=forbidden), self.assertRaisesRegex(ValueError, "unavailable"):
                self.evaluate(self.targets, lambda *args: forbidden)

    def test_curve_includes_budget_zero_and_weights_each_chain_equally(self):
        result = self.evaluate(self.targets, random_policy)
        self.assertEqual(set(result.chain_curves), {8, 19})
        self.assertTrue(all(len(curve) == 5 for curve in result.chain_curves.values()))
        self.assertEqual(curve_area([10, 4, 2]), 5)
        self.assertEqual(episode_score(Episode((), {8: [10, 4, 2], 19: [2, 2, 2]})), 3.5)
        with self.assertRaises(ValueError):
            curve_area([0])

    def test_paired_score_uses_same_chains_and_favors_lower_error(self):
        baseline = {100: Episode((), {8: [4, 4], 9: [8, 8]}),
                    101: Episode((), {8: [7, 7], 9: [9, 9]})}
        candidate = {100: Episode((), {8: [2, 2], 9: [6, 6]}),
                     101: Episode((), {8: [5, 5], 9: [7, 7]})}
        report = acquisition.paired_comparison(baseline, candidate)
        self.assertEqual(report["difference_mev"], 2)
        self.assertEqual(report["conditional_interval_mev"], [2, 2])
        self.assertEqual(report["agreeing_seeds"], 2)
        candidate[101] = Episode((), {8: [5, 5]})
        with self.assertRaisesRegex(ValueError, "same scoring chains"):
            acquisition.paired_comparison(baseline, candidate)

    def test_rounding_scale_differences_do_not_open_training(self):
        rounding_only = {"conditional_interval_mev": [1e-14, 1e-12], "agreeing_seeds": 20,
                         "difference_mev": 1e-13}
        self.assertEqual(acquisition.development_decision(rounding_only), ("stop", "random"))
        reversed_rounding = {"conditional_interval_mev": [-1e-12, -1e-14], "agreeing_seeds": 20,
                             "difference_mev": -1e-13}
        self.assertEqual(acquisition.development_decision(reversed_rounding), ("stop", "random"))
        clear_effect = {"conditional_interval_mev": [0.1, 0.3], "agreeing_seeds": 20, "difference_mev": 0.2}
        self.assertEqual(acquisition.development_decision(clear_effect), ("proceed", "uncertainty"))
        for interval in ([1e-8, 0.1], [-0.1, -1e-8], [-1e-9, 1e-9]):
            self.assertEqual(acquisition.final_decision({"conditional_interval_mev": interval}), "no detected advantage")
        self.assertEqual(acquisition.final_decision(clear_effect), "learned advantage")
        self.assertEqual(acquisition.final_decision({"conditional_interval_mev": [-0.3, -0.1]}), "baseline advantage")

    def test_report_review_rejects_an_observation_outside_the_pool(self):
        pool = [(z, 20) for z in range(1, 41)]
        chains = list(range(1, 9))
        seeds = range(100, 120)
        starts = {str(seed): pool[:4] for seed in seeds}
        candidates = pool[4:]
        traces = {}
        for policy in ("random", "uncertainty"):
            traces[policy] = {
                str(seed): {"actions": sorted(candidates, key=lambda c: (order_key("random", seed, *c), c))[:32],
                            "chain_curves": {str(chain): [1.0] * 33 for chain in chains}}
                for seed in seeds
            }
        partition = {"pool": pool, "chains": chains}
        episodes = acquisition.stored_episodes(traces["random"], starts, partition, random_trace=True)
        stage = {"completed": traces, "baseline": "random", "decision": "stop",
                 "comparison": acquisition.paired_comparison(episodes, episodes),
                 "isolation_checks": [{"seed": seed, "policy": policy} for seed in seeds for policy in traces]}
        report = {"development": stage, "starts": {"development": starts},
                  "manifest": {"partitions": {"development": partition}}}
        self.assertEqual(acquisition.review_development(report)["difference_mev"], 0)
        traces["random"]["100"]["actions"][0] = (199, 300)
        with self.assertRaisesRegex(ValueError, "invalid stored episode"):
            acquisition.review_development(report)
