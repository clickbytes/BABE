import copy
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import tempfile
import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from analysis.cri3_ladder import (
    NUMERICAL_RUNGS,
    TOOLCHAIN_ROLES,
    FrozenLadder,
    FrozenRung,
    LadderError,
    canonical_numerics,
    freeze_ladder,
    replay_ladder,
    reviewed_anchor_sha256,
    reviewed_toolchain_sha256,
)
from analysis.cri3_pair_packet import PairError, RY_TO_MEV_CODATA_2022, attest_pair
from tests.cri3_pair_fixture import artifact, synthetic_packet


_NUMERIC = {
    "A": (8, 50, 460, 18, "0.005", "1e-8"),
    "K": (12, 50, 460, 18, "0.005", "1e-8"),
    "W": (12, 60, 460, 18, "0.005", "1e-8"),
    "R": (12, 60, 552, 18, "0.005", "1e-8"),
    "V": (12, 60, 552, 24, "0.005", "1e-8"),
    "S": (12, 60, 552, 24, "0.0025", "1e-8"),
    "C": (14, 70, 644, 28, "0.00125", "1e-10"),
}
_DELTAS = dict(zip(NUMERICAL_RUNGS, ("0.000100", "0.000103", "0.000100", "0.000102",
                                     "0.000103", "0.000104", "0.000103")))
_FACTOR = RY_TO_MEV_CODATA_2022 / Decimal(4)


def expected_numerics(rung):
    k, wfc, rho, vacuum, sigma, conv = _NUMERIC[rung]
    return {"k_grid": f"{k} {k} 1 0 0 0", "ecutwfc_ry": str(wfc), "ecutrho_ry": str(rho),
            "degauss_ry": sigma, "conv_thr_ry": conv, "vacuum_angstrom": str(vacuum)}


def build_rung(base, rung, *, sign=1, **overrides):
    k, wfc, rho, vacuum, sigma, conv = _NUMERIC[rung]
    return synthetic_packet(base, **{
        "rung": rung, "vacuum": vacuum,
        "internal_delta": str(sign * Decimal(_DELTAS[rung])),
        "tagged_delta": str(sign * Decimal(_DELTAS[rung])),
        "edits": (
            ("K_POINTS gamma", f"K_POINTS automatic\n{k} {k} 1 0 0 0"),
            ("ecutwfc = 50.0", f"ecutwfc = {wfc}.0"),
            ("ecutrho = 460.0", f"ecutrho = {rho}.0"),
            ("degauss = 0.01", f"degauss = {sigma}"),
            ("&ELECTRONS\n", f"&ELECTRONS\n  conv_thr = {conv},\n"),
        ),
        **overrides,
    })


def _read(packet, base):
    return attest_pair(packet, base, min_abs_cr_moment=Decimal("1"))


def exercise(base, *, sign=1, **kwargs):
    pairs = {key: _read(build_rung(base / key, key, sign=sign, **kwargs), base / key)
             for key in NUMERICAL_RUNGS}
    specs = []
    for key, pair in pairs.items():
        role = pair.artifact_sha256_by_role
        specs.append(FrozenRung(key, pair.pair_id, role["geometry"],
                                (role["parallel_input"], role["antiparallel_input"]),
                                canonical_numerics(expected_numerics(key))))
    first = pairs["A"]
    first_roles = first.artifact_sha256_by_role
    # This construction is permissible only for artificial data. A real plan
    # derives these fields from frozen input files, not from parsed results.
    frozen = FrozenLadder(first.anchor_id, first.spacing_angstrom, first.structure_sha256,
                          first.model_sha256, tuple((key, first_roles[key]) for key in TOOLCHAIN_ROLES),
                          tuple(specs), Decimal("0.025"), Decimal("1"))
    return frozen, pairs


class LadderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.plan, self.pairs = exercise(self.root)

    def test_numeric_changes_and_outside_vacuum_are_not_model_changes(self):
        bindings = [pair.artifact_sha256_by_role for pair in self.pairs.values()]
        self.assertEqual(len({item["geometry"] for item in bindings}), 3)
        self.assertEqual(len({pair.structure_sha256 for pair in self.pairs.values()}), 1)
        self.assertEqual(len({pair.model_sha256 for pair in self.pairs.values()}), 1)
        report = replay_ladder(self.plan, self.pairs)
        self.assertEqual(report.status, "resolved", report.reasons)
        self.assertEqual(report.sign, "parallel")
        # Absolute sequential variation does not let the K and W moves cancel.
        prior = [Decimal(_DELTAS[key]) for key in NUMERICAL_RUNGS]
        variation = sum(abs(a - b) for a, b in zip(prior, prior[1:]))
        self.assertEqual(report.tested_envelope_mev_per_cr, (variation + Decimal("6e-9")) * _FACTOR)

    def test_no_literature_sign_is_built_in(self):
        plan, pairs = exercise(self.root / "negative", sign=-1, anchor_id="ABprime")
        result = replay_ladder(plan, pairs)
        self.assertEqual(result.status, "resolved", result.reasons)
        self.assertEqual(result.sign, "antiparallel")

    def test_missing_and_commissioning_runs_cannot_substitute(self):
        missing = dict(self.pairs)
        missing.pop("C")
        missing["commissioning"] = self.pairs["C"]
        report = replay_ladder(self.plan, missing)
        self.assertEqual(report.status, "incomplete")
        self.assertIsNone(report.sign)
        self.assertIsNone(report.tested_envelope_mev_per_cr)
        self.assertIn("C: eligible pair missing", report.reasons)
        self.assertIn("unexpected rungs: commissioning", report.reasons)
        with self.assertRaises(LadderError):
            replay_ladder(replace(self.plan, rungs=self.plan.rungs[::-1]), self.pairs)

    def test_threshold_equality_and_internal_sign_flip_never_publish_sign(self):
        reached = self.pairs["C"].delta_mev_per_cr
        report = replay_ladder(replace(self.plan, floor_mev_per_cr=reached), self.pairs)
        self.assertEqual(report.status, "unresolved", report.reasons)
        self.assertIsNone(report.sign)
        self.pairs["S"] = _read(build_rung(self.root / "S", "S", internal_delta="-0.000104"), self.root / "S")
        report = replay_ladder(self.plan, self.pairs)
        self.assertEqual(report.status, "unresolved", report.reasons)
        self.assertTrue(any("signs disagree" in reason for reason in report.reasons))

    def test_exact_envelope_equality_is_not_merely_the_floor_case(self):
        # Every rung clears its own SCF error, and the final two values agree.
        # The accumulated change plus C's SCF estimate exactly equals C.
        pairs = {key: replace(pair,
                             delta_mev_per_cr=Decimal("2.2") if key == "A" else Decimal("1.2"),
                             summed_accuracy_mev_per_cr=Decimal(".2"))
                 for key, pair in self.pairs.items()}
        observed = replay_ladder(self.plan, pairs)
        self.assertEqual(observed.tested_envelope_mev_per_cr, Decimal("1.2"))
        self.assertEqual(observed.reasons, ("tested sensitivity envelope or numerical floor reaches zero",))
        self.assertIsNone(observed.sign)

    def test_last_widths_require_clear_tagged_and_internal_signs(self):
        for tagged in ("0", "-0.000103"):
            with self.subTest(tagged=tagged):
                self.pairs["C"] = _read(build_rung(self.root / "C", "C", tagged_delta=tagged), self.root / "C")
                report = replay_ladder(self.plan, self.pairs)
                self.assertEqual(report.status, "unresolved")
                self.assertTrue(any("tagged energy" in reason for reason in report.reasons))

    def test_frozen_decks_detect_unplanned_numerical_setting(self):
        root = self.root / "V"
        packet = build_rung(root, "V")
        for run in packet["runs"].values():
            path = run["input"]["path"]
            deck = (root / path).read_text(encoding="utf-8").replace("ecutrho = 552", "ecutrho = 554")
            run["input"] = artifact(root, path, deck)
        pair = _read(packet, root)
        self.assertEqual(pair.model_sha256, self.plan.model_sha256)
        self.pairs["V"] = pair
        result = replay_ladder(self.plan, self.pairs)
        self.assertIn("V: geometry or deck not in the freeze", result.reasons)

    def test_coherently_rehashed_physical_changes_still_fail_the_freeze(self):
        root = self.root / "V"
        self.pairs["V"] = _read(build_rung(root, "V", spacing=6.8), root)
        result = replay_ladder(self.plan, self.pairs)
        self.assertEqual(result.status, "incomplete")
        self.assertIn("V: frozen pair, anchor or spacing mismatch", result.reasons)
        packet = build_rung(root, "V")
        for run in packet["runs"].values():
            path = run["input"]["path"]
            deck = (root / path).read_text(encoding="utf-8").replace("-3d 3.0", "-3d 2.0")
            run["input"] = artifact(root, path, deck)
        self.pairs["V"] = _read(packet, root)
        result = replay_ladder(self.plan, self.pairs)
        self.assertIn("V: structure or physical-model fingerprint changed", result.reasons)

    def test_rehashed_atom_coordinate_and_decks_are_not_a_reviewed_anchor(self):
        root = self.root / "V"
        packet = build_rung(root, "V")
        manifest_path = packet["geometry"]["path"]
        geom = json.loads((root / manifest_path).read_text(encoding="utf-8"))
        anchor = next(row for row in geom["anchors"] if row["id"] == "AB")
        atom = anchor["atoms"][2]
        old_x = atom["cartesian_angstrom"][0]
        new_x = old_x + .012
        atom["cartesian_angstrom"][0] = new_x
        atom["fractional"][0] += .012 / anchor["cell_angstrom"][0][0]
        packet["geometry"] = artifact(root, manifest_path, json.dumps(geom))
        for run in packet["runs"].values():
            path = run["input"]["path"]
            original = (root / path).read_text(encoding="utf-8")
            needle = f"I    {old_x:.12f}"
            self.assertIn(needle, original)
            run["input"] = artifact(root, path, original.replace(needle, f"I    {new_x:.12f}", 1))
        # Internal consistency is not the same as reviewed composition and
        # geometry: the pair layer accepts, but the reviewed freeze rejects.
        self.pairs["V"] = _read(packet, root)
        self.assertNotEqual(reviewed_anchor_sha256("AB", Decimal("6.70")), self.pairs["V"].structure_sha256)
        self.assertIn("V: structure or physical-model fingerprint changed",
                      replay_ladder(self.plan, self.pairs).reasons)

    def test_replay_does_not_allow_changing_the_moment_threshold(self):
        self.pairs["V"] = replace(self.pairs["V"], min_abs_cr_moment_used=Decimal(".1"))
        result = replay_ladder(self.plan, self.pairs)
        self.assertIn("V: local moment floor changed", result.reasons)

    def test_stdout_from_another_rung_cannot_be_used_twice(self):
        root = self.root / "V"
        packet = build_rung(root, "V")
        for state, run in packet["runs"].items():
            path = run["stdout"]["path"]
            run["stdout"] = artifact(root, path, (self.root / "K" / path).read_bytes())
        self.pairs["V"] = _read(packet, root)
        result = replay_ladder(self.plan, self.pairs)
        self.assertIn("V: reused or unbound stdout", result.reasons)


class ProspectiveFreezeTest(unittest.TestCase):
    def setUp(self):
        from analysis.cri3_pair_packet import attest_pair_inputs

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.inputs = []
        self.packets = {}
        self.prospective = attest_pair_inputs
        for rung in NUMERICAL_RUNGS:
            path = self.root / rung
            packet = build_rung(path, rung)
            for run in packet["runs"].values():
                for removed in ("stdout", "stderr"):
                    (path / run.pop(removed)["path"]).unlink()
                for removed in ("exit_code", "started_utc", "finished_utc"):
                    del run[removed]
            self.packets[rung] = packet
            self.inputs.append((rung, attest_pair_inputs(packet, path)))
        anchor = self.inputs[0][1]
        self.policy = {
            "anchor_id": "AB",
            "spacing_angstrom": Decimal("6.70"),
            "expected_structure_sha256": reviewed_anchor_sha256("AB", Decimal("6.70")),
            "reviewed_model_sha256": anchor.model_sha256,
            # Use explicit synthetic pins, not the policy for a real solver.
            "expected_toolchain_sha256": tuple((key, anchor.artifact_sha256_by_role[key])
                                               for key in TOOLCHAIN_ROLES),
            "expected_numerics": {key: expected_numerics(key) for key in NUMERICAL_RUNGS},
            "floor_mev_per_cr": Decimal(".025"),
            "min_abs_cr_moment": Decimal("1"),
        }

    def test_freeze_is_derived_before_any_output_and_roundtrips(self):
        from analysis.cri3_ladder_cli import _dump, encode_freeze, decode_freeze

        self.assertFalse(any(self.root.rglob("stdout.txt")))
        self.assertFalse(any(self.root.rglob("stderr.txt")))
        frozen = freeze_ladder(self.inputs, **self.policy)
        self.assertEqual(frozen, decode_freeze(json.loads(_dump(encode_freeze(frozen)))))
        tampered = json.loads(_dump(encode_freeze(frozen)))
        tampered["rungs"][0]["unexpected_output"] = "post-result data"
        with self.assertRaisesRegex(LadderError, "frozen rung objects"):
            decode_freeze(tampered)
        with self.assertRaisesRegex(LadderError, "differs from its pin"):
            freeze_ladder(self.inputs, **(self.policy | {"expected_toolchain_sha256": reviewed_toolchain_sha256()}))

    def test_freeze_refuses_outcome_metadata(self):
        packet = copy.deepcopy(self.packets["A"])
        packet["runs"]["parallel"]["exit_code"] = 0
        with self.assertRaises(PairError):
            self.prospective(packet, self.root / "A")

    def test_mislabeled_rung_with_coherently_rehashed_settings_cannot_freeze(self):
        root = self.root / "K"
        packet = self.packets["K"]
        for run in packet["runs"].values():
            path = run["input"]["path"]
            text = (root / path).read_text(encoding="utf-8").replace("12 12 1 0 0 0", "8 8 1 0 0 0")
            run["input"] = artifact(root, path, text)
        self.inputs[1] = ("K", self.prospective(packet, root))
        with self.assertRaisesRegex(LadderError, "declared numerical settings"):
            freeze_ladder(self.inputs, **self.policy)
        changed_schedule = self.policy["expected_numerics"] | {"K": expected_numerics("A")}
        with self.assertRaisesRegex(LadderError, "changes do not match"):
            freeze_ladder(self.inputs, **(self.policy | {"expected_numerics": changed_schedule}))

    def test_cli_inspects_then_freezes_then_replays_without_a_solver(self):
        from analysis import cri3_ladder_cli as cli

        for key, packet in self.packets.items():
            path = self.root / key / "inputs.json"
            path.write_text(json.dumps(packet), encoding="utf-8")
        design = self.root / "design.json"
        design.write_text(json.dumps({
            "schema": cli.DESIGN, "anchor_id": "AB", "spacing_angstrom": "6.70",
            "reviewed_model_sha256": self.policy["reviewed_model_sha256"],
            "floor_mev_per_cr": "0.025", "min_abs_cr_moment": "1",
            "rungs": [{"rung": key, "packet": f"{key}/inputs.json", "numerics": expected_numerics(key)}
                      for key in NUMERICAL_RUNGS],
        }), encoding="utf-8")
        inspected = StringIO()
        with redirect_stdout(inspected):
            self.assertEqual(cli.main(["inspect", str(self.root / "A" / "inputs.json")]), 0)
        self.assertEqual(json.loads(inspected.getvalue())["numerics"]["k_grid"], "8 8 1 0 0 0")

        freeze_path = self.root / "frozen.json"
        with self.assertRaisesRegex(LadderError, "differs from its pin"):
            cli.freeze_from_design(design)
        with patch.object(cli, "reviewed_toolchain_sha256", return_value=self.policy["expected_toolchain_sha256"]):
            with redirect_stdout(StringIO()):
                self.assertEqual(cli.main(["freeze", str(design), str(freeze_path)]), 0)
            before = freeze_path.read_bytes()
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                cli.main(["freeze", str(design), str(freeze_path)])
            self.assertEqual(exc.exception.code, 1)
            self.assertEqual(freeze_path.read_bytes(), before)

        for rung in NUMERICAL_RUNGS:
            path = self.root / rung
            packet = build_rung(path, rung)
            (path / "outcome.json").write_text(json.dumps(packet), encoding="utf-8")
        outcomes = self.root / "outcomes.json"
        outcomes.write_text(json.dumps({
            "schema": cli.OUTCOMES,
            "rungs": [{"rung": key, "packet": f"{key}/outcome.json"} for key in NUMERICAL_RUNGS],
        }), encoding="utf-8")
        captured = StringIO()
        with redirect_stdout(captured):
            self.assertEqual(cli.main(["replay", str(freeze_path), str(outcomes)]), 0)
        self.assertEqual(json.loads(captured.getvalue())["status"], "resolved")

        (self.root / "C" / "outcome.json").unlink()
        frozen = cli.decode_freeze(json.loads(before))
        invalid = cli.replay_from_index(frozen, outcomes)
        self.assertEqual(invalid.status, "incomplete")
        self.assertIsNone(invalid.sign)
        self.assertIn("C: eligible pair missing", invalid.reasons)
