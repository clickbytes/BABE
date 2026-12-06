"""The growth calculation that refuted C-0009, checked on every run of the suite.

A claim refuted by a script needs that script to keep saying so: a conclusion that
holds only on the machine it was first run on is not a result. The cases below
cover three things.

1. The script's own self-test, which includes the conclusion stated as a test.
2. The figures quoted in the records, so that editing the script cannot silently
   change what C-0017 and the refutation of C-0009 say.
3. The direction of the argument: that every assumption in the script is the one
   generous to the claim it tests, so the shortfall it reports is a floor.

Standard library only, like the rest of the suite: the continuous integration
installs nothing.
"""

import math
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "analysis", "eddington_growth.py")

sys.path.insert(0, os.path.join(ROOT, "analysis"))
import eddington_growth as eg  # noqa: E402


class SelfTest(unittest.TestCase):
    def test_script_self_test_passes_in_a_subprocess(self):
        """As a reader would run it, and as the analysis guide records it."""
        done = subprocess.run([sys.executable, SCRIPT, "--self-test"],
                              capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("every check passed", done.stdout)

    def test_self_test_returns_nonzero_when_it_fails(self):
        """A self-test that cannot fail is not a test. Break an input and see."""
        # The self-test compares what a remnant reaches against `mass_low`, the
        # bottom of the measured range, because that is the comparison that has to
        # hold for the refutation to stand. So that is the field to break.
        kept = eg.OBJECTS[0]["mass_low"]
        try:
            # A mass an ordinary remnant can reach removes the conclusion.
            eg.OBJECTS[0]["mass_low"] = 1.0e3
            self.assertEqual(eg.self_test(), 1)
        finally:
            eg.OBJECTS[0]["mass_low"] = kept
        self.assertEqual(eg.self_test(), 0)

    def test_the_report_runs(self):
        done = subprocess.run([sys.executable, SCRIPT],
                              capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("The required seed is larger by a factor", done.stdout)


class TheFiguresInTheRecords(unittest.TestCase):
    """Each figure here is quoted in a record; if one changes, a record is wrong."""

    def test_e_folding_time_is_50_myr_at_efficiency_0_1(self):
        # Quoted in C-0017, T-0006 statement 7, S-0004 and docs.
        self.assertAlmostEqual(eg.salpeter_time_myr(0.1), 50.1, delta=0.1)

    def test_e_folding_time_is_86_myr_at_the_measured_efficiency(self):
        # S-0004 gives 0.16; C-0017 quotes 85.8 Myr.
        self.assertAlmostEqual(eg.salpeter_time_myr(0.16), 85.8, delta=0.1)

    def test_remembered_estimate_in_T_0006_statement_7_was_right(self):
        """100 to 10^9 solar masses is about 16 e-foldings, about 800 Myr."""
        foldings = math.log(1e9 / 100.0)
        self.assertAlmostEqual(foldings, 16.1, delta=0.1)
        self.assertAlmostEqual(foldings * eg.salpeter_time_myr(0.1), 807.0, delta=5.0)

    def test_seed_required_for_each_object(self):
        """The two figures C-0017's statement gives, to two significant figures."""
        generous = {"efficiency": 0.1}
        wanted = {"J1504+6252": 9.2e3, "J0313-1806": 1.8e4}
        for obj in eg.OBJECTS:
            need = eg.seed_required(obj["mass"],
                                    obj["age_myr"] - min(eg.SEED_TIMES_MYR),
                                    generous["efficiency"])
            self.assertAlmostEqual(need / wanted[obj["name"]], 1.0, delta=0.03,
                                   msg="%s needs %.3e" % (obj["name"], need))

    def test_the_shortfall_is_a_factor_of_at_least_250(self):
        """C-0017's headline: at least about 250, from the heaviest simulated star."""
        worst = min(
            eg.seed_required(obj["mass"], obj["age_myr"] - min(eg.SEED_TIMES_MYR), 0.1)
            for obj in eg.OBJECTS)
        self.assertGreater(worst / eg.POPIII_SIMULATED_MAX, 240.0)

    def test_a_heavier_first_star_narrows_the_gap_but_does_not_close_it(self):
        """S-0003's Limits says: at 1000 solar masses, about 9 rather than 250."""
        worst = min(
            eg.seed_required(obj["mass"], obj["age_myr"] - min(eg.SEED_TIMES_MYR), 0.1)
            for obj in eg.OBJECTS)
        self.assertAlmostEqual(worst / 1000.0, 9.2, delta=0.5)
        self.assertGreater(worst / 1000.0, 1.0, "the gap would have closed")

    def test_the_claim_is_not_refuted_for_a_galaxy_with_time_to_grow(self):
        """C-0009's Against the source: the Milky Way's own is no difficulty."""
        needed = math.log(4.3e6 / 10.0)
        allowed = eg.e_foldings(13600.0, 0.1)
        self.assertLess(needed, allowed)
        self.assertAlmostEqual(needed, 13.0, delta=0.1)
        self.assertAlmostEqual(allowed, 272.0, delta=1.0)


class TheAssumptionsRunOneWay(unittest.TestCase):
    """The argument only works if every free assumption favours the refuted claim.

    These are not checks of arithmetic but of the shape of the argument, and they
    are the ones that would catch the script being quietly made to say more than
    the inputs support.
    """

    def test_a_lower_efficiency_grows_faster_so_0_1_is_the_generous_choice(self):
        self.assertLess(eg.salpeter_time_myr(min(eg.EFFICIENCIES)),
                        eg.salpeter_time_myr(max(eg.EFFICIENCIES)))
        for obj in eg.OBJECTS:
            available = obj["age_myr"] - min(eg.SEED_TIMES_MYR)
            self.assertLess(eg.seed_required(obj["mass"], available, 0.1),
                            eg.seed_required(obj["mass"], available, 0.16))

    def test_an_earlier_seed_is_the_generous_choice(self):
        for obj in eg.OBJECTS:
            needs = [eg.seed_required(obj["mass"], obj["age_myr"] - t0, 0.1)
                     for t0 in sorted(eg.SEED_TIMES_MYR)]
            self.assertEqual(needs, sorted(needs),
                             "a later seed must need a heavier one")

    def test_the_full_eddington_rate_is_the_generous_choice(self):
        obj = next(o for o in eg.OBJECTS if o["eddington_ratio"])
        available = obj["age_myr"] - min(eg.SEED_TIMES_MYR)
        at_full = eg.seed_required(obj["mass"], available, 0.1)
        for ratio in obj["eddington_ratio"]:
            self.assertLess(at_full,
                            eg.seed_required(obj["mass"], available, 0.1,
                                             eddington_ratio=ratio))

    def test_an_interrupted_duty_cycle_is_worse(self):
        obj = eg.OBJECTS[0]
        available = obj["age_myr"] - min(eg.SEED_TIMES_MYR)
        self.assertLess(eg.seed_required(obj["mass"], available, 0.1),
                        eg.seed_required(obj["mass"], available, 0.1, duty_cycle=0.5))

    def test_the_lower_end_of_the_measured_mass_still_refutes_the_claim(self):
        """The uncertainties are nowhere near large enough to save C-0009."""
        for obj in eg.OBJECTS:
            available = obj["age_myr"] - min(eg.SEED_TIMES_MYR)
            need = eg.seed_required(obj["mass_low"], available, 0.1)
            self.assertGreater(need, eg.POPIII_SIMULATED_MAX,
                               "%s at its lowest measured mass" % obj["name"])

    def test_growing_and_working_back_are_inverse(self):
        for seed in (1.0, 37.0, 1e4):
            there = eg.mass_reached(seed, 500.0, 0.1)
            self.assertAlmostEqual(eg.seed_required(there, 500.0, 0.1), seed, places=6)

    def test_an_impossible_efficiency_is_an_error(self):
        for bad in (0.0, 1.0, -0.1, 1.5):
            with self.assertRaises(ValueError):
                eg.salpeter_time_myr(bad)


if __name__ == "__main__":
    unittest.main()
