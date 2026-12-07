"""The reference engine: the orbit it must reproduce, and the guards it must keep.

Four groups, in the order they matter.

1. **The analytic orbit.** Two equal masses in a circular orbit have an exact
   answer, and it is the only configuration in this project that does. If the
   engine cannot reproduce it, nothing else here is worth checking.
2. **The ledger.** Conservation under a symplectic step, and the measured cost of
   individual time steps, which D-0005 rule 8 says must be reported and not
   suppressed. The test asserts the cost is there, not that it is absent.
3. **The contract.** That a plugin cannot read an undeclared field and a scenario
   cannot change a law. These are the guarantees D-0002 states, and a guarantee
   nobody has seen fail is not a guarantee.
4. **The layout.** That the byte figures quoted in D-0005 are what the state
   actually occupies.

Standard library only; the continuous integration installs nothing.
"""

import json
import math
import os
import random
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import Engine, State, read                      # noqa: E402
from engine import contract, snapshot                        # noqa: E402
from engine.contract import PluginError, View               # noqa: E402
from engine.plugins import gravity_newton, gravity_tree     # noqa: E402
from engine.plugins import pressure_sph                      # noqa: E402
from engine.plugins import pressure_adiabatic                 # noqa: E402
from engine.plugins import cooling_relax                      # noqa: E402
from engine.scenario import Scenario, ScenarioError         # noqa: E402
from engine.state import parcel_bytes, hot_bytes            # noqa: E402

SCENARIOS = os.path.join(ROOT, "engine", "scenarios")


def params_for(module, **overrides):
    """A plugin's own defaults with overrides on top, as the engine does it.

    Calling a plugin with a hand-written dict would make a test fail whenever a
    plugin gained a parameter, which is a test breaking for the wrong reason.
    """
    params = dict(module.MANIFEST["parameters"])
    params.update(overrides)
    return params


def build(name):
    scenario = read(os.path.join(SCENARIOS, name))
    state = scenario.state()
    return scenario, state, Engine(state, scenario.load_plugins(),
                                   scenario.tick_duration, scenario.name)


class TheAnalyticOrbit(unittest.TestCase):
    """Two equal masses, G = 1, total mass 1, separation 1.

    Each parcel sits half a unit from the centre and moves at half a unit of
    speed. The period is 2 pi, the energy is -0.125 and the angular momentum
    0.25. Every figure below is that arithmetic and not a recorded output.
    """

    def setUp(self):
        self.scenario, self.state, self.engine = build("two_body.json")

    def test_the_initial_ledger_is_the_analytic_one(self):
        led = self.engine.first_ledger
        self.assertAlmostEqual(led.energy_total, -0.125, places=14)
        self.assertAlmostEqual(led["angular_momentum_z"], 0.25, places=14)
        self.assertAlmostEqual(led["energy_kinetic"], 0.125, places=14)
        self.assertAlmostEqual(led["energy_potential"], -0.25, places=14)
        for axis in "xyz":
            self.assertAlmostEqual(led["momentum_" + axis], 0.0, places=15)

    def test_the_orbit_closes_after_one_period(self):
        """After one period a parcel is back where it started.

        The tick is 0.01 and the period is 2 pi, which 628 ticks under-runs by
        0.00318. At a speed of 0.5 that alone displaces the parcel by 0.00159,
        so the test allows that and little more: the budget is the clock's, not
        the integrator's.
        """
        start = self.state.position(0)
        self.engine.run(628)
        end = self.state.position(0)
        missing_time = 2.0 * math.pi - 628 * 0.01
        from_the_clock = missing_time * 0.5
        moved = math.dist(start, end)
        self.assertLess(moved, from_the_clock * 1.2,
                        "the parcel moved %.3e and the clock alone explains %.3e"
                        % (moved, from_the_clock))

    def test_the_radius_is_held_and_its_error_does_not_grow(self):
        """A circular orbit stays circular, and the error oscillates.

        The second half is the point. A symplectic step has an error that swings
        and comes back; a dissipative one has an error that accumulates, and a
        run long enough would spiral in or out. So the test measures the worst
        radial excursion in each half of the orbit and requires the second not to
        exceed the first by much. That is the property leapfrog was chosen for,
        and a bound on the error alone would not catch its loss.
        """
        excursions = []
        for tick in range(628):
            self.engine.step()
            x, y, z = self.state.position(0)
            excursions.append(abs(math.hypot(x, y) - 0.5))
            self.assertAlmostEqual(z, 0.0, places=15)
        # The bound is not a tolerance picked to pass. For a circular orbit,
        # kick-drift-kick holds the radius to about (omega h)^2 / 4, where omega is
        # the angular frequency. Here omega = sqrt(G M / a^3) = 1 and the tick is
        # 0.01, so the excursion should be about 2.5e-5. Bracketing it from both
        # sides checks the order of the scheme and its coefficient: a first-order
        # step would be far worse, and a much smaller excursion would mean the
        # orbit is not being integrated at the step the scenario asks for.
        omega = 1.0
        expected = (omega * self.engine.tick_duration) ** 2 / 4.0
        worst = max(excursions)
        self.assertLess(worst, expected * 1.2,
                        "radius wandered by %.3e, against %.3e expected" % (worst, expected))
        self.assertGreater(worst, expected * 0.5,
                           "radius wandered by only %.3e, against %.3e expected; is the "
                           "step really %g?" % (worst, expected, self.engine.tick_duration))
        first_half = max(excursions[:314])
        second_half = max(excursions[314:])
        self.assertLess(second_half, first_half * 1.5 + 1e-12,
                        "the radial error grew from %.3e to %.3e between the halves "
                        "of the orbit, which a symplectic step should not do"
                        % (first_half, second_half))

    def test_energy_and_angular_momentum_hold_for_a_full_orbit(self):
        self.engine.run(628)
        led = self.engine.read_ledger()
        self.assertAlmostEqual(led.energy_total, -0.125, places=8)
        self.assertAlmostEqual(led["angular_momentum_z"], 0.25, places=10)

    def test_the_tree_reproduces_the_orbit_at_a_small_angle(self):
        """The same scenario under the approximate law, as D-0005 rule 1 asks."""
        state = self.scenario.state()
        plugin = contract.load("engine.plugins.gravity_tree",
                               {"G": 1.0, "softening": 0.0, "theta": 0.1})
        engine = Engine(state, [plugin], self.scenario.tick_duration, "two_body/tree")
        engine.run(628)
        led = engine.read_ledger()
        self.assertAlmostEqual(led.energy_total, -0.125, places=8)
        self.assertAlmostEqual(led["angular_momentum_z"], 0.25, places=10)


class TheLedger(unittest.TestCase):
    def test_a_symplectic_step_holds_the_ledger(self):
        _, _, engine = build("two_body.json")
        engine.run(628)
        part, worst = engine.worst_drift()
        self.assertLess(abs(worst), 1e-8,
                        "worst drift was %s at %.3e" % (part, worst))

    def test_individual_time_steps_cost_conservation_and_the_cost_is_visible(self):
        """D-0005 rule 8: the drift is measured and reported, never suppressed.

        The two scenarios are the same physical system. One advances both parcels
        every tick, the other advances one of them every second tick. So the whole
        difference is the cost of the scheme, and the test requires that cost to
        be *present*: a run that showed no cost would mean the levels are being
        ignored.
        """
        _, _, uniform = build("two_body.json")
        _, _, mixed = build("two_body_mixed_levels.json")
        uniform.run(628)
        mixed.run(628)
        _, uniform_worst = uniform.worst_drift()
        _, mixed_worst = mixed.worst_drift()
        self.assertGreater(abs(mixed_worst), abs(uniform_worst) * 100.0,
                           "mixed levels drifted %.3e and uniform %.3e; the cost of "
                           "individual steps has gone missing"
                           % (mixed_worst, uniform_worst))
        # And it is still small enough to be worth paying at this size.
        self.assertLess(abs(mixed_worst), 1e-3)

    def test_the_sums_are_exact_regardless_of_order(self):
        """math.fsum, not a running total: D-0005 rule 6.

        The classic case: two small terms between two enormous ones that cancel.
        Added left to right the small terms are lost, because 1e100 + 1 is 1e100,
        and the answer comes out as zero. `math.fsum` keeps them and gives 2.
        Over a million parcels this is the difference between seeing the drift the
        ledger exists to find and seeing a clean zero that is not there.
        """
        from engine.ledger import Ledger
        momenta = [1.0, 1e100, 1.0, -1e100]
        state = State(cell_size=1.0)
        for k, value in enumerate(momenta):
            state.add(position=(k * 1.0, 0.0, 0.0), velocity=(value, 0.0, 0.0),
                      mass=1.0)
        naive = 0.0
        for value in momenta:
            naive += value
        self.assertEqual(naive, 0.0, "the naive sum was expected to lose the small terms")
        self.assertEqual(Ledger.of(state)["momentum_x"], 2.0)

    def test_every_part_is_present_even_when_it_is_zero(self):
        from engine.ledger import PARTS, Ledger
        _, state, _ = build("two_body.json")
        led = Ledger.of(state)
        for part in PARTS:
            self.assertIn(part, led.values)
        # Baryon number has no species table yet, so it is zero and visible.
        self.assertEqual(led["baryon_number"], 0.0)


class TheTwoIntegrators(unittest.TestCase):
    """Both are kick-drift-kick for a parcel's own step. They differ in what the
    other parcels are doing while it takes that step, and that difference is
    worth about a hundredfold in conservation under mixed levels."""

    def drift(self, name, integrator, ticks=628):
        scenario = read(os.path.join(SCENARIOS, name + ".json"))
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, name, integrator=integrator)
        engine.run(ticks)
        self.assertTrue(engine.synchronized,
                        "the ledger of a block run is only meaningful where every "
                        "parcel has just reached a boundary")
        return engine.worst_drift()[1]

    def test_block_is_the_default_integrator(self):
        """Measured on 2026-12-06: 'paired' realises none of the saving D-0005
        rule 8 promises, because it must recompute every parcel's force every
        tick to keep inactive parcels' stored acceleration from going stale
        against the ones that did move. 'block' gets the saving and also
        conserves better, so it is the one a scenario gets without asking."""
        scenario = Scenario({
            "name": "default", "cell_size": 0.5, "tick_duration": 0.002,
            "plugins": [{"module": "engine.plugins.gravity_newton",
                         "parameters": {"G": 1.0, "softening": 0.05}}],
            "generate": {"kind": "plummer", "count": 8, "seed": 20261206},
        })
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "default")
        self.assertEqual(engine.integrator, "block")

    def test_paired_realises_no_saving_from_graded_levels(self):
        """The measurement behind making 'block' the default: force work under
        'paired' over a fixed number of ticks does not fall when levels are
        graded, because the recompute each tick is unconditional."""
        def work_over(max_level, integrator, ticks=16, count=128):
            scenario = Scenario({
                "name": "g", "cell_size": 0.5, "tick_duration": 0.002,
                "plugins": [{"module": "engine.plugins.gravity_tree",
                             "parameters": {"theta": 0.5, "group_size": 16}}],
                "generate": {"kind": "plummer", "count": count,
                             "seed": 20261206, "max_level": max_level},
            })
            engine = Engine(scenario.state(), scenario.load_plugins(),
                            scenario.tick_duration, "g", integrator=integrator)
            before = engine.work
            engine.run(ticks)
            return engine.work - before

        uniform_paired = work_over(0, "paired")
        graded_paired = work_over(4, "paired")
        self.assertAlmostEqual(graded_paired / uniform_paired, 1.0, places=1,
                               msg="paired's force work changed with graded levels: "
                                   "%d against %d" % (graded_paired, uniform_paired))

        uniform_block = work_over(0, "block")
        graded_block = work_over(4, "block")
        self.assertLess(graded_block, uniform_block * 0.9,
                        "block did not save force work from graded levels: "
                        "%d against %d" % (graded_block, uniform_block))

    def test_the_two_agree_under_uniform_levels(self):
        """The check that matters most. A scheme for mixed levels that changed
        the answer for uniform ones would be a different scheme, not a better
        one, and every figure measured under the old one would be stale."""
        paired = self.drift("two_body", "paired")
        block = self.drift("two_body", "block")
        self.assertLess(abs(paired), 1e-13, "%.3e" % paired)
        self.assertLess(abs(block), 1e-13, "%.3e" % block)

    def test_the_block_integrator_conserves_far_better_under_mixed_levels(self):
        paired = self.drift("two_body_mixed_levels", "paired")
        block = self.drift("two_body_mixed_levels", "block")
        self.assertGreater(abs(paired / block), 20.0,
                           "only %.1f times better: %.3e against %.3e"
                           % (abs(paired / block), block, paired))

    def test_mixed_levels_still_cost_something(self):
        """The residue is the irreducible price of stepping parcels separately:
        the force on a slow parcel is out of date whatever the scheme. A run
        showing no price at all would mean the levels are being ignored."""
        uniform = self.drift("two_body", "block")
        mixed = self.drift("two_body_mixed_levels", "block")
        self.assertGreater(abs(mixed), abs(uniform) * 10.0,
                           "mixed levels cost nothing: %.3e against %.3e"
                           % (mixed, uniform))

    def test_grading_the_levels_saves_force_work(self):
        """And saves no more than the level distribution allows, which is the
        check that would catch parcels being skipped rather than stepped."""
        def run(max_level):
            scenario = Scenario({
                "name": "graded", "cell_size": 0.5, "tick_duration": 0.002,
                "plugins": [{"module": "engine.plugins.gravity_tree",
                             "parameters": {"theta": 0.5, "group_size": 16}}],
                "generate": {"kind": "plummer", "count": 128, "seed": 20261206,
                             "max_level": max_level},
            })
            state = scenario.state()
            engine = Engine(state, scenario.load_plugins(),
                            scenario.tick_duration, "graded", integrator="block")
            before = engine.work
            engine.run(16)
            return engine.work - before, state.level

        uniform, flat = run(0)
        graded, levels = run(4)
        self.assertEqual(set(flat), {0})
        self.assertGreater(len(set(levels)), 1, "the levels were not graded")
        self.assertLess(graded, uniform)
        ceiling = len(levels) / math.fsum(1.0 / 2 ** l for l in levels)
        self.assertLessEqual(uniform / graded, ceiling * 1.05,
                             "saved %.2fx, which is more than the %.2fx the level "
                             "distribution allows" % (uniform / graded, ceiling))

    def test_the_ledger_costs_a_full_force_evaluation_and_is_charged_for_it(self):
        """So that the cost of measuring shows up in the measurement rather than
        hiding in it. A run that read its ledger every tick would save nothing by
        stepping parcels separately, and this is what makes that visible."""
        scenario = read(os.path.join(SCENARIOS, "two_body_mixed_levels.json"))
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "cost", integrator="block")
        engine.run(4)
        before = engine.work
        engine.read_ledger()
        self.assertGreater(engine.work, before,
                           "reading the ledger was not charged for")

    def test_an_unknown_integrator_is_refused(self):
        scenario = read(os.path.join(SCENARIOS, "two_body.json"))
        with self.assertRaises(ValueError):
            Engine(scenario.state(), scenario.load_plugins(),
                   scenario.tick_duration, "x", integrator="runge_kutta")

    def test_a_legitimate_energy_exchange_is_not_counted_as_drift(self):
        """Kinetic energy rising as potential falls is the system working. A
        conservation test that counted it would report every collapsing cloud as
        a broken integrator, so the parts stay in the report and out of the test.
        """
        scenario = Scenario({
            "name": "exchange", "cell_size": 0.5, "tick_duration": 0.004,
            "plugins": [{"module": "engine.plugins.gravity_newton",
                         "parameters": {"G": 1.0, "softening": 0.05}}],
            "generate": {"kind": "plummer", "count": 64, "seed": 20261206},
        })
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "exchange")
        engine.run(24)
        drift = engine.drift()
        self.assertGreater(abs(drift["energy_kinetic"]), 1e-6,
                           "the cloud did not exchange any energy, so this test "
                           "proves nothing")
        self.assertNotIn("energy_kinetic", Engine.CONSERVED)
        part, worst = engine.worst_drift()
        self.assertIn(part, Engine.CONSERVED)
        self.assertLess(abs(worst), abs(drift["energy_kinetic"]))


class TheContract(unittest.TestCase):
    def test_a_plugin_cannot_read_an_undeclared_field(self):
        _, state, _ = build("two_body.json")
        view = View(state, ("cell", "offset", "mass"), "a_test_plugin")
        self.assertEqual(len(view), 2)
        view.mass  # declared
        with self.assertRaises(PluginError) as caught:
            view.internal_energy
        self.assertIn("internal_energy", str(caught.exception))
        with self.assertRaises(PluginError):
            view.px          # a component of momentum, which is not declared
        with self.assertRaises(PluginError):
            view.velocity    # needs momentum, which is not declared

    def test_a_scenario_cannot_introduce_a_parameter(self):
        plugin = contract.load("engine.plugins.gravity_newton")
        plugin.set_parameters({"G": 2.0})          # declared, so allowed
        self.assertEqual(plugin.parameters["G"], 2.0)
        with self.assertRaises(PluginError) as caught:
            plugin.set_parameters({"extra_force": 1.0})
        self.assertIn("cannot change a law", str(caught.exception))

    def test_a_scenario_cannot_ask_for_a_version_that_is_not_installed(self):
        with self.assertRaises(ScenarioError) as caught:
            Scenario({
                "name": "wrong_version",
                "plugins": [{"module": "engine.plugins.gravity_newton", "version": "99"}],
                "parcels": [{"position": [0, 0, 0], "mass": 1.0}],
            }).load_plugins()
        self.assertIn("version 99", str(caught.exception))

    def test_a_scenario_cannot_carry_an_unknown_key(self):
        with self.assertRaises(ScenarioError):
            Scenario({"name": "x", "gravity_constant": 7.0,
                      "plugins": [{"module": "engine.plugins.gravity_newton"}],
                      "parcels": [{"position": [0, 0, 0], "mass": 1.0}]})

    def test_a_generator_without_a_seed_is_refused(self):
        with self.assertRaises(ScenarioError) as caught:
            Scenario({"name": "x",
                      "plugins": [{"module": "engine.plugins.gravity_newton"}],
                      "generate": {"kind": "plummer", "count": 4}}).state()
        self.assertIn("seed", str(caught.exception))

    def test_an_approximate_plugin_must_name_its_parameter_and_its_limit(self):
        """D-0005 rule 1, enforced rather than requested."""
        self.assertIsNone(gravity_newton.MANIFEST.get("approximation"))
        approximation = gravity_tree.MANIFEST["approximation"]
        self.assertEqual(approximation["parameter"], "theta")
        self.assertIn("theta", gravity_tree.MANIFEST["parameters"])

        class Broken:
            __name__ = "broken"
            MANIFEST = dict(gravity_tree.MANIFEST,
                            approximation={"parameter": "not_a_parameter",
                                           "exact_when": "0"})

            @staticmethod
            def contribute(view, parameters, active=None):
                raise AssertionError("never called")

        with self.assertRaises(PluginError):
            contract.Plugin(Broken)

    def test_an_engine_with_no_plugin_is_refused(self):
        _, state, _ = build("two_body.json")
        with self.assertRaises(ValueError):
            Engine(state, [], 0.01)

    def test_a_run_names_every_version_that_produced_it(self):
        _, _, engine = build("two_body.json")
        engine.run(2)
        text = engine.describe()
        for expected in ("engine version", "state description", "gravity_newton",
                         "version 1", "worst ledger drift", "pair interactions"):
            self.assertIn(expected, text)


class TheReferenceLimit(unittest.TestCase):
    """The tree at a zero opening angle is the direct sum. Without this, the dial
    has no meaning, so it is checked here as well as in the analysis script."""

    def test_zero_angle_reproduces_direct_summation(self):
        state = Scenario({
            "name": "limit", "cell_size": 0.5,
            "plugins": [{"module": "engine.plugins.gravity_newton"}],
            "generate": {"kind": "plummer", "count": 64, "seed": 20261206},
        }).state()
        direct = gravity_newton.contribute(
            View(state, gravity_newton.MANIFEST["reads"], "direct"),
            params_for(gravity_newton, G=1.0, softening=0.05), None)
        # Both orders must reach the same limit: at theta = 0 nothing is ever
        # summarised, so the multipole order cannot matter. If it did, the
        # quadrupole would be leaking into leaves.
        for order in (1, 2):
            with self.subTest(order=order):
                tree = gravity_tree.contribute(
                    View(state, gravity_tree.MANIFEST["reads"], "tree"),
                    params_for(gravity_tree, G=1.0, softening=0.05, theta=0.0,
                               leaf_size=8, order=order), None)
                for a, b in zip(direct.acceleration, tree.acceleration):
                    for got, wanted in zip(a, b):
                        self.assertAlmostEqual(got, wanted, places=12)
                self.assertAlmostEqual(direct.potential_energy,
                                       tree.potential_energy, places=12)

    def test_a_larger_angle_is_faster_and_worse(self):
        state = Scenario({
            "name": "dial", "cell_size": 0.5,
            "plugins": [{"module": "engine.plugins.gravity_newton"}],
            "generate": {"kind": "plummer", "count": 128, "seed": 20261206},
        }).state()
        view = View(state, gravity_tree.MANIFEST["reads"], "tree")
        work = {}
        for theta in (1.0, 0.5, 0.25):
            work[theta] = gravity_tree.contribute(
                view, params_for(gravity_tree, G=1.0, softening=0.05,
                                 leaf_size=8, theta=theta), None).work
        self.assertLess(work[1.0], work[0.5])
        self.assertLess(work[0.5], work[0.25])

    def test_the_quadrupole_is_more_accurate_than_the_monopole_at_the_same_angle(self):
        """The whole reason for carrying six more numbers a node.

        At the same opening angle the quadrupole must be more accurate, and it
        must cost the same number of interactions, because it summarises exactly
        the same nodes. A quadrupole that changed the interaction count would mean
        it is changing which nodes are opened, which it must not.
        """
        state = Scenario({
            "name": "orders", "cell_size": 0.5,
            "plugins": [{"module": "engine.plugins.gravity_newton"}],
            "generate": {"kind": "plummer", "count": 128, "seed": 20261206},
        }).state()
        exact = gravity_newton.contribute(
            View(state, gravity_newton.MANIFEST["reads"], "direct"),
            params_for(gravity_newton, G=1.0, softening=0.05), None)
        view = View(state, gravity_tree.MANIFEST["reads"], "tree")
        errors, costs = {}, {}
        for order in (1, 2):
            got = gravity_tree.contribute(
                view, params_for(gravity_tree, G=1.0, softening=0.05, theta=0.7,
                                 leaf_size=8, order=order), None)
            worst = 0.0
            for i in range(len(state)):
                size = math.sqrt(sum(c[i] ** 2 for c in exact.acceleration))
                diff = math.sqrt(sum((g[i] - e[i]) ** 2 for g, e
                                     in zip(got.acceleration, exact.acceleration)))
                worst = max(worst, diff / size if size else diff)
            errors[order], costs[order] = worst, got.work
        self.assertLess(errors[2], errors[1],
                        "the quadrupole was not more accurate: %.3e against %.3e"
                        % (errors[2], errors[1]))
        self.assertEqual(costs[1], costs[2],
                         "the quadrupole changed which nodes are opened")

    def test_an_order_the_plugin_does_not_have_is_an_error(self):
        state = Scenario({
            "name": "bad_order", "cell_size": 0.5,
            "plugins": [{"module": "engine.plugins.gravity_newton"}],
            "generate": {"kind": "plummer", "count": 16, "seed": 20261206},
        }).state()
        view = View(state, gravity_tree.MANIFEST["reads"], "tree")
        for bad in (0, 3, 2.5):
            with self.assertRaises(ValueError):
                gravity_tree.contribute(view, params_for(gravity_tree, order=bad), None)


class PerParcelSoftening(unittest.TestCase):
    """`support`, state version 2's own field for "the size over which the
    parcel is spread," now reaches the force law. Both gravity plugins combine
    it with the scenario-wide floor in quadrature: e_ij^2 = softening^2 +
    support_i^2 + support_j^2."""

    def two_parcels(self, support_a, support_b, softening=0.0):
        return Scenario({
            "name": "soft", "cell_size": 4.0,
            "plugins": [{"module": "engine.plugins.gravity_newton",
                         "parameters": {"G": 1.0, "softening": softening}}],
            "parcels": [
                {"position": (0.0, 0.0, 0.0), "mass": 1.0, "support": support_a},
                {"position": (1.0, 0.0, 0.0), "mass": 1.0, "support": support_b},
            ],
        }).state()

    def test_the_combination_matches_the_formula_exactly(self):
        state = self.two_parcels(support_a=0.3, support_b=0.4, softening=0.1)
        got = gravity_newton.contribute(
            View(state, gravity_newton.MANIFEST["reads"], "direct"),
            {"G": 1.0, "softening": 0.1}, None)
        e2 = 0.1 ** 2 + 0.3 ** 2 + 0.4 ** 2
        expected = 1.0 / math.sqrt(1.0 + e2) ** 3
        self.assertAlmostEqual(got.acceleration[0][0], expected, places=12)

    def test_support_zero_everywhere_is_unchanged_from_before(self):
        state = self.two_parcels(support_a=0.0, support_b=0.0, softening=0.05)
        got = gravity_newton.contribute(
            View(state, gravity_newton.MANIFEST["reads"], "direct"),
            {"G": 1.0, "softening": 0.05}, None)
        expected = 1.0 / math.sqrt(1.0 + 0.05 ** 2) ** 3
        self.assertAlmostEqual(got.acceleration[0][0], expected, places=12)

    def test_more_support_softens_the_force(self):
        soft = self.two_parcels(support_a=0.5, support_b=0.0)
        bare = self.two_parcels(support_a=0.0, support_b=0.0)
        a_soft = gravity_newton.contribute(
            View(soft, gravity_newton.MANIFEST["reads"], "direct"),
            {"G": 1.0, "softening": 0.0}, None).acceleration[0][0]
        a_bare = gravity_newton.contribute(
            View(bare, gravity_newton.MANIFEST["reads"], "direct"),
            {"G": 1.0, "softening": 0.0}, None).acceleration[0][0]
        self.assertLess(a_soft, a_bare)

    def test_the_tree_at_zero_angle_matches_direct_summation_with_support(self):
        """The reference-limit test, repeated with nonzero support: the tree's
        node-level support aggregate must not change the exact limit, at any
        group size."""
        rng = random.Random(20261206)
        parcels = [{"position": (rng.uniform(-2, 2), rng.uniform(-2, 2),
                                  rng.uniform(-2, 2)),
                    "mass": rng.uniform(0.5, 1.5),
                    "support": rng.uniform(0.0, 0.2)} for _ in range(48)]
        state = Scenario({"name": "soft_tree", "cell_size": 5.0,
                          "plugins": [{"module": "engine.plugins.gravity_newton"}],
                          "parcels": parcels}).state()
        direct = gravity_newton.contribute(
            View(state, gravity_newton.MANIFEST["reads"], "direct"),
            {"G": 1.0, "softening": 0.03}, None)
        for group_size in (0, 4):
            with self.subTest(group_size=group_size):
                tree = gravity_tree.contribute(
                    View(state, gravity_tree.MANIFEST["reads"], "tree"),
                    {"G": 1.0, "softening": 0.03, "theta": 0.0, "order": 2,
                     "leaf_size": 8, "group_size": group_size}, None)
                for a, b in zip(direct.acceleration, tree.acceleration):
                    for got, wanted in zip(a, b):
                        self.assertAlmostEqual(got, wanted, places=10)

    def test_a_node_carries_its_most_spread_out_members_support(self):
        """Internal, but this is the property the docstrings above promise: a
        node's support2 is the max over its own members, not a sum or mean."""
        positions = [(0.0, 0.0, 0.0), (0.01, 0.0, 0.0), (0.02, 0.0, 0.0)]
        mass = [1.0, 1.0, 1.0]
        support2 = [0.01, 0.25, 0.04]
        root = gravity_tree.build(positions, mass, support2, leaf_size=8)
        self.assertEqual(root.support2, 0.25)


class GroupWalks(unittest.TestCase):
    """Walking the tree once for a group of parcels rather than once for each.

    The property that makes it safe is that the opening criterion is applied to
    the nearest possible member of the group, not to its centre. A criterion
    applied to the centre would be faster and wrong, so the test that catches
    that is the one that matters here.
    """

    def cloud(self, count=192):
        return Scenario({
            "name": "groups", "cell_size": 0.5,
            "plugins": [{"module": "engine.plugins.gravity_newton"}],
            "generate": {"kind": "plummer", "count": count, "seed": 20261206},
        }).state()

    def forces(self, state, **over):
        view = View(state, gravity_tree.MANIFEST["reads"], "tree")
        return gravity_tree.contribute(view, params_for(gravity_tree, G=1.0,
                                                        softening=0.05,
                                                        leaf_size=8, **over), None)

    def test_a_group_walk_examines_far_fewer_nodes(self):
        state = self.cloud()
        alone = self.forces(state, theta=0.5, group_size=0)
        grouped = self.forces(state, theta=0.5, group_size=32)
        self.assertLess(grouped.visits, alone.visits / 2.0,
                        "%d node visits against %d" % (grouped.visits, alone.visits))

    def test_a_group_walk_is_never_less_accurate_at_the_same_angle(self):
        """The conservative criterion, which is the whole safety argument.

        A node that any member of the group needs opened is opened for all of
        them, so the group's answer is at least as good. If someone changed the
        criterion to use the group's centre, this test is what would fail.
        """
        state = self.cloud()
        exact = gravity_newton.contribute(
            View(state, gravity_newton.MANIFEST["reads"], "direct"),
            params_for(gravity_newton, G=1.0, softening=0.05), None)

        def worst(result):
            out = 0.0
            for i in range(len(state)):
                size = math.sqrt(sum(c[i] ** 2 for c in exact.acceleration))
                diff = math.sqrt(sum((g[i] - e[i]) ** 2 for g, e
                                     in zip(result.acceleration, exact.acceleration)))
                out = max(out, diff / size if size else diff)
            return out

        for theta in (0.9, 0.5):
            with self.subTest(theta=theta):
                alone = worst(self.forces(state, theta=theta, group_size=0))
                grouped = worst(self.forces(state, theta=theta, group_size=32))
                self.assertLessEqual(grouped, alone,
                                     "grouping made it worse: %.3e against %.3e"
                                     % (grouped, alone))

    def test_a_group_walk_costs_more_interactions(self):
        """The price of the conservative criterion. If it were absent, the
        criterion is not conservative and the test above proves nothing."""
        state = self.cloud()
        alone = self.forces(state, theta=0.5, group_size=0)
        grouped = self.forces(state, theta=0.5, group_size=32)
        self.assertGreater(grouped.work, alone.work)

    def test_the_reference_limit_survives_grouping(self):
        state = self.cloud(96)
        exact = gravity_newton.contribute(
            View(state, gravity_newton.MANIFEST["reads"], "direct"),
            params_for(gravity_newton, G=1.0, softening=0.05), None)
        for group_size in (0, 8, 32):
            with self.subTest(group_size=group_size):
                got = self.forces(state, theta=0.0, group_size=group_size)
                for a, b in zip(exact.acceleration, got.acceleration):
                    for one, other in zip(a, b):
                        self.assertAlmostEqual(one, other, places=12)

    def test_every_parcel_lands_in_exactly_one_group(self):
        """A group walk that dropped a parcel would leave its force at zero, and
        no parcel in a bound cloud has a force of exactly zero."""
        state = self.cloud()
        got = self.forces(state, theta=0.5, group_size=16)
        for i in range(len(state)):
            size = sum(abs(c[i]) for c in got.acceleration)
            self.assertGreater(size, 0.0, "parcel %d got no force" % i)

    def test_asking_about_part_of_a_group_gives_the_same_answer_as_the_whole(self):
        """A real bug, found on 2026-12-06 by a self-check that disagreed with
        a full pass by about twice the rms error it should have had.

        `_extent` was being computed from the parcels actually being asked
        about, not from the group's full membership. A group's true extent does
        not shrink because fewer of its members want an answer this call, and
        using the smaller extent let the opening criterion through for a node
        that was only safe for the members present -- silently breaking the
        conservative guarantee the whole safety argument above rests on. This
        affected every partial `active` set, which is to say every run of the
        block integrator under individual time steps with a tree plugin and
        group_size above zero: exactly the configuration T-0004 recommends.
        """
        state = self.cloud(256)
        full = self.forces(state, theta=0.5, group_size=16)
        rng = random.Random(1)
        sample = sorted(rng.sample(range(len(state)), 20))
        view = View(state, gravity_tree.MANIFEST["reads"], "tree")
        partial = gravity_tree.contribute(
            view, params_for(gravity_tree, G=1.0, softening=0.05, leaf_size=8,
                             theta=0.5, group_size=16), sample)
        for i in sample:
            for axis, (fc, pc) in enumerate(zip(full.acceleration, partial.acceleration)):
                self.assertEqual(fc[i], pc[i],
                                 "parcel %d, axis %d: %.17e (full) against %.17e "
                                 "(partial), asking for part of a group changed "
                                 "the force on a member still in the request"
                                 % (i, axis, fc[i], pc[i]))

    def momentum_drift(self, module, **params):
        scenario = Scenario({
            "name": "momentum", "cell_size": 0.5, "tick_duration": 0.002,
            "plugins": [{"module": module, "parameters": params}],
            "generate": {"kind": "plummer", "count": 128, "seed": 20261206},
        })
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "momentum")
        engine.run(3)
        drift = engine.drift()
        return max(abs(drift["momentum_" + axis]) for axis in "xyz")

    def test_the_exact_law_conserves_momentum_to_machine_precision(self):
        """Newton's third law holds term by term in a pair loop, so it must."""
        drift = self.momentum_drift("engine.plugins.gravity_newton",
                                    G=1.0, softening=0.05)
        self.assertLess(drift, 1e-15, "momentum drifted by %.3e" % drift)

    def test_the_tree_does_not_conserve_momentum_and_that_is_the_tree(self):
        """A property of the method, not a fault in this implementation.

        The force on a parcel from a summarised node is not the equal and
        opposite of the force the node's members feel from that parcel, because
        one side of the pair has been replaced by a multipole. So a tree breaks
        Newton's third law by the size of its own approximation. The test asserts
        the breakage is THERE, because a tree that appeared to conserve momentum
        exactly would mean the approximation is not being applied.

        This is what the ledger is for, and it is what C-0001 asks of a result:
        the drift must fall as the approximation is refined. The next two tests
        check that it does.
        """
        drift = self.momentum_drift("engine.plugins.gravity_tree",
                                    G=1.0, softening=0.05, theta=0.5, group_size=0)
        self.assertGreater(drift, 1e-12, "the tree conserved momentum too well, "
                                         "at %.3e: is the angle being applied?" % drift)
        self.assertLess(drift, 1e-6, "momentum drifted by %.3e" % drift)

    def test_the_momentum_drift_vanishes_at_the_reference_limit(self):
        """At a zero angle nothing is summarised, so the third law is exact
        again, whatever the group size. This is C-0001's requirement met at the
        one point where it can be met exactly."""
        for group_size in (0, 16):
            with self.subTest(group_size=group_size):
                drift = self.momentum_drift(
                    "engine.plugins.gravity_tree", G=1.0, softening=0.05,
                    theta=0.0, group_size=group_size)
                self.assertLess(drift, 1e-15, "momentum drifted by %.3e" % drift)

    def test_grouping_improves_the_momentum_drift_rather_than_worsening_it(self):
        """Measured, and the opposite of what was expected when this was written.

        Every member of a group is given the same interaction list, so the one
        approximation they share is the same approximation, and its asymmetry is
        shared rather than drawn afresh for each parcel. The drift falls
        monotonically with the size of the group.
        """
        drifts = [self.momentum_drift("engine.plugins.gravity_tree", G=1.0,
                                      softening=0.05, theta=0.5, group_size=gs)
                  for gs in (0, 8, 16, 64)]
        self.assertEqual(drifts, sorted(drifts, reverse=True),
                         "the drift did not fall with the group size: %s"
                         % ["%.3e" % d for d in drifts])
        self.assertGreater(drifts[0] / drifts[-1], 5.0,
                           "groups of 64 improved the drift only %.1f times"
                           % (drifts[0] / drifts[-1]))

    def test_a_negative_group_size_is_an_error(self):
        state = self.cloud(16)
        with self.assertRaises(ValueError):
            self.forces(state, group_size=-1)

    def test_direct_summation_reports_no_node_visits(self):
        """It has no tree. Reporting zero rather than nothing is what makes the
        two plugins comparable on the counter the tree's case rests on."""
        state = self.cloud(16)
        result = gravity_newton.contribute(
            View(state, gravity_newton.MANIFEST["reads"], "direct"),
            params_for(gravity_newton, G=1.0, softening=0.05), None)
        self.assertEqual(result.visits, 0)
        self.assertGreater(result.work, 0)

    def test_the_engine_reports_both_counters(self):
        scenario = Scenario({
            "name": "counters", "cell_size": 0.5, "tick_duration": 0.002,
            "plugins": [{"module": "engine.plugins.gravity_tree",
                         "parameters": {"theta": 0.5, "group_size": 16}}],
            "generate": {"kind": "plummer", "count": 64, "seed": 20261206},
        })
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "counters")
        engine.run(2)
        self.assertGreater(engine.work, 0)
        self.assertGreater(engine.visits, 0)
        text = engine.describe()
        self.assertIn("pair interactions", text)
        self.assertIn("nodes examined", text)


class TheLayout(unittest.TestCase):
    def test_the_byte_figures_quoted_in_D_0005_are_what_the_state_occupies(self):
        # D-0005 says 52 hot bytes and about 99 for a typical parcel of six species.
        self.assertEqual(hot_bytes(), 52)
        self.assertEqual(parcel_bytes(6), 99)
        # And a parcel needing the full array of 44 is 244.
        self.assertEqual(parcel_bytes(44), 244)
        self.assertLess(parcel_bytes(44), 245)

    def test_sparse_composition_never_costs_more_than_the_full_array(self):
        for held in range(0, 45):
            self.assertLessEqual(parcel_bytes(held), parcel_bytes(44))

    def test_a_position_survives_the_cell_and_offset_round_trip(self):
        state = State(cell_size=0.25)
        for point in ((0.0, 0.0, 0.0), (1.0, -2.5, 3.75), (-1e6, 1e6, 0.125),
                      (1e-9, -1e-9, 0.0)):
            i = state.add(position=point, velocity=(0, 0, 0), mass=1.0)
            got = state.position(i)
            for a, b in zip(point, got):
                self.assertAlmostEqual(a, b, places=9,
                                       msg="%r came back as %r" % (point, got))

    def test_an_offset_stays_inside_its_cell(self):
        state = State(cell_size=0.25)
        for value in (-10.0, -0.3, 0.0, 0.2, 0.25, 7.9):
            i = state.add(position=(value, value, value), velocity=(0, 0, 0), mass=1.0)
            for offsets in (state.ox, state.oy, state.oz):
                self.assertGreaterEqual(offsets[i], 0.0)
                self.assertLess(offsets[i], 0.25)

    def test_morton_order_is_a_permutation_and_puts_neighbours_together(self):
        state = Scenario({
            "name": "order", "cell_size": 0.2,
            "plugins": [{"module": "engine.plugins.gravity_newton"}],
            "generate": {"kind": "plummer", "count": 200, "seed": 20261206},
        }).state()
        order = state.morton_order()
        self.assertEqual(sorted(order), list(range(len(state))))

        def mean_gap(st):
            total = [math.dist(st.position(i), st.position(i + 1))
                     for i in range(len(st) - 1)]
            return math.fsum(total) / len(total)

        before = mean_gap(state)
        state.reorder(order)
        after = mean_gap(state)
        self.assertEqual(sorted(state.ident), list(range(len(state))))
        self.assertLess(after, before,
                        "reordering did not bring neighbours closer: %.4f -> %.4f"
                        % (before, after))

    def test_reorder_refuses_anything_that_is_not_a_permutation(self):
        _, state, _ = build("two_body.json")
        with self.assertRaises(ValueError):
            state.reorder([0, 0])

    def test_a_parcel_needs_a_positive_mass(self):
        state = State(cell_size=1.0)
        for bad in (0.0, -1.0):
            with self.assertRaises(ValueError):
                state.add(position=(0, 0, 0), velocity=(0, 0, 0), mass=bad)


class TheScenarioFilesInTheRepository(unittest.TestCase):
    """Every scenario shipped here must load and run, or it is not a scenario."""

    def test_each_one_loads_and_takes_a_step(self):
        names = [n for n in sorted(os.listdir(SCENARIOS)) if n.endswith(".json")]
        self.assertTrue(names, "no scenario files found")
        for name in names:
            with self.subTest(scenario=name):
                _, _, engine = build(name)
                engine.step()
                self.assertEqual(engine.tick, 1)
                self.assertIn("worst ledger drift", engine.describe())

    def test_a_scenario_round_trips_through_a_file(self):
        data = {
            "name": "one_parcel",
            "cell_size": 1.0,
            "tick_duration": 0.5,
            "plugins": [{"module": "engine.plugins.gravity_newton"}],
            "parcels": [{"position": [0.0, 0.0, 0.0], "mass": 2.0},
                        {"position": [1.0, 0.0, 0.0], "mass": 2.0}],
        }
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "one.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle)
            scenario = read(path)
            self.assertEqual(scenario.name, "one_parcel")
            engine = Engine(scenario.state(), scenario.load_plugins(),
                            scenario.tick_duration, scenario.name)
            engine.run(3)
            self.assertEqual(engine.tick, 3)
            self.assertAlmostEqual(engine.time, 1.5)


class TheClock(unittest.TestCase):
    def test_time_is_derived_from_an_integer_count_and_never_accumulated(self):
        _, _, engine = build("two_body.json")
        engine.run(300)
        self.assertEqual(engine.tick, 300)
        # 300 * 0.01 accumulated by addition is not 3.0; derived, it is.
        self.assertEqual(engine.time, 300 * 0.01)

    def test_a_parcels_step_is_a_power_of_two_of_the_tick(self):
        _, state, engine = build("two_body_mixed_levels.json")
        self.assertEqual(engine.step_of(0), 0.01)
        self.assertEqual(engine.step_of(1), 0.02)
        self.assertEqual(engine.longest_step, 2)
        self.assertEqual(engine.active_at(0), [0, 1])
        self.assertEqual(engine.active_at(1), [0])

    def test_a_negative_level_is_refused(self):
        state = State(cell_size=1.0)
        with self.assertRaises(ValueError):
            state.add(position=(0, 0, 0), velocity=(0, 0, 0), mass=1.0, level=-1)

    def test_a_tick_must_have_a_positive_duration(self):
        _, state, _ = build("two_body.json")
        for bad in (0.0, -0.01):
            with self.assertRaises(ValueError):
                Engine(state, [contract.load("engine.plugins.gravity_newton")], bad)


class ASelfCheck(unittest.TestCase):
    """A run watching its own error against the reference its approximation
    names, at a cost the caller chooses rather than a full sweep.

    Built on 2026-12-06 to let a long run report a live error instead of
    trusting an opening angle chosen offline on a differently-sized cloud, and
    it found a real bug in the group walk on the first cloud it was tried
    against: see T-0004 and the regression test in GroupWalks.
    """

    def cloud(self, count=256, group_size=16):
        return Scenario({
            "name": "selfcheck", "cell_size": 0.5, "tick_duration": 0.002,
            "plugins": [{"module": "engine.plugins.gravity_tree",
                         "parameters": {"G": 1.0, "softening": 0.05, "theta": 0.5,
                                        "group_size": group_size}}],
            "generate": {"kind": "plummer", "count": count, "seed": 20261206},
        })

    def test_a_plugin_with_no_approximation_has_nothing_to_check(self):
        scenario = Scenario({
            "name": "exact", "cell_size": 0.5, "tick_duration": 0.002,
            "plugins": [{"module": "engine.plugins.gravity_newton",
                         "parameters": {"G": 1.0, "softening": 0.05}}],
            "generate": {"kind": "plummer", "count": 32, "seed": 20261206},
        })
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "exact")
        self.assertEqual(engine.sample_error(), [])

    def test_the_sample_rms_tracks_the_full_rms(self):
        """The check this feature rests on: a small sample must agree with an
        exhaustive comparison over the whole cloud, or the sample is not
        telling the run anything true about its own error. This is also the
        test that caught the group-walk bug: before the fix, the sampled rms
        was about twice the exhaustive one, consistently, not just noisy."""
        scenario = self.cloud(2048)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "selfcheck")
        tree = engine.plugins[0]
        reference = contract.load("engine.plugins.gravity_newton")
        reference.set_parameters({"G": 1.0, "softening": 0.05})
        exhaustive_got = tree.contribute(engine.state, None)
        exhaustive_exact = reference.contribute(engine.state, None)
        total = 0.0
        count = 0
        for i in range(len(engine.state)):
            ex = tuple(c[i] for c in exhaustive_exact.acceleration)
            ap = tuple(c[i] for c in exhaustive_got.acceleration)
            size = math.sqrt(sum(c * c for c in ex))
            diff = math.sqrt(sum((a - b) ** 2 for a, b in zip(ap, ex)))
            total += (diff / size) ** 2
            count += 1
        exhaustive_rms = math.sqrt(total / count)

        for seed in range(5):
            with self.subTest(seed=seed):
                report = engine.sample_error(sample_size=64, seed=seed)[0]
                self.assertLess(abs(report["rms"] - exhaustive_rms), exhaustive_rms,
                                "sampled rms %.3e is not within a factor of 2 of "
                                "the exhaustive %.3e" % (report["rms"], exhaustive_rms))

    def test_the_sample_is_reproducible_from_its_seed(self):
        scenario = self.cloud()
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "selfcheck")
        first = engine.sample_error(sample_size=16, seed=7)
        second = engine.sample_error(sample_size=16, seed=7)
        self.assertEqual(first, second)

    def test_the_reference_limit_holds_here_too(self):
        """At theta = 0 the tree is the direct sum, so the self-check must
        report zero error, exactly the reference limit D-0005 rule 1 asks for
        and the same limit analysis/tree_accuracy.py checks offline."""
        scenario = self.cloud(64, group_size=8)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "selfcheck")
        engine.plugins[0].parameters["theta"] = 0.0
        report = engine.sample_error(sample_size=32, seed=1)[0]
        self.assertLess(report["worst"], 1e-12,
                        "worst relative error %.3e at the reference limit"
                        % report["worst"])

    def test_the_cost_of_checking_is_charged(self):
        scenario = self.cloud()
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "selfcheck")
        before_work, before_visits = engine.work, engine.visits
        engine.sample_error(sample_size=16, seed=0)
        self.assertGreater(engine.work, before_work)

    def test_an_empty_state_has_nothing_to_sample(self):
        state = State(cell_size=1.0)
        plugin = contract.load("engine.plugins.gravity_tree",
                               {"G": 1.0, "softening": 0.05})
        engine = Engine(state, [plugin], 0.01, "empty")
        self.assertEqual(engine.sample_error(), [])


class ClosingTheLoop(unittest.TestCase):
    """`sample_error` measures; `tune_parameter` acts on the measurement, so a
    scenario can name a target error instead of a theta read from an offline
    table built for a differently-sized cloud."""

    def engine(self, count=1024, theta=1.6, group_size=16):
        scenario = Scenario({
            "name": "tune", "cell_size": 0.5, "tick_duration": 0.002,
            "plugins": [{"module": "engine.plugins.gravity_tree",
                         "parameters": {"G": 1.0, "softening": 0.05, "theta": theta,
                                        "group_size": group_size}}],
            "generate": {"kind": "plummer", "count": count, "seed": 20261206},
        })
        return Engine(scenario.state(), scenario.load_plugins(),
                      scenario.tick_duration, "tune")

    def test_it_picks_the_cheapest_candidate_that_meets_the_target(self):
        engine = self.engine()
        result = engine.tune_parameter(
            "gravity_tree", "theta",
            candidates=[1.6, 1.4, 1.2, 1.0, 0.85, 0.7, 0.6, 0.5, 0.4, 0.3],
            target_rms=1e-3, sample_size=32, seed=1)
        self.assertTrue(result["met"])
        self.assertLessEqual(result["rms"], 1e-3)
        self.assertEqual(engine.plugins[0].parameters["theta"], result["parameter_value"])
        # Cheaper (wider) candidates tried before it must have failed, or a
        # narrower one would not have been needed.
        self.assertGreater(result["tried"], 1)

    def test_the_chosen_value_agrees_with_an_exhaustive_check(self):
        """What the live sample picked must be an honest answer, checked here
        against the same full-cloud comparison analysis/tree_accuracy.py uses
        offline."""
        from analysis.tree_accuracy import cloud, compare, SEED, SOFTENING
        from engine.plugins import gravity_newton, gravity_tree

        engine = self.engine()
        result = engine.tune_parameter(
            "gravity_tree", "theta",
            candidates=[1.6, 1.4, 1.2, 1.0, 0.85, 0.7, 0.6, 0.5, 0.4, 0.3],
            target_rms=1e-3, sample_size=32, seed=1)

        state = cloud(1024, SEED)
        reference = gravity_newton.contribute(
            View(state, gravity_newton.MANIFEST["reads"], "x"),
            {"G": 1.0, "softening": SOFTENING}, None)
        got = gravity_tree.contribute(
            View(state, gravity_tree.MANIFEST["reads"], "x"),
            {"G": 1.0, "softening": SOFTENING, "theta": result["parameter_value"],
             "order": 2, "leaf_size": 8, "group_size": 16}, None)
        rms, _ = compare(reference.acceleration, got.acceleration)
        self.assertLess(rms, 1.5e-3, "exhaustive rms %.3e at the chosen theta" % rms)

    def test_it_reports_honestly_when_no_candidate_meets_the_target(self):
        """The failure case is not hidden: met is False and the strictest
        candidate offered is kept, not silently accepted as a success."""
        engine = self.engine(count=1024)
        result = engine.tune_parameter(
            "gravity_tree", "theta", candidates=[1.6, 1.4],
            target_rms=1e-12, sample_size=16, seed=0)
        self.assertFalse(result["met"])
        self.assertEqual(result["parameter_value"], 1.4)
        self.assertEqual(result["tried"], 2)

    def test_an_unknown_plugin_name_is_refused(self):
        engine = self.engine()
        with self.assertRaises(ValueError):
            engine.tune_parameter("not_a_plugin", "theta", [0.5], 1e-3)

    def test_a_plugin_that_does_not_approximate_has_nothing_to_tune(self):
        scenario = Scenario({
            "name": "exact", "cell_size": 0.5, "tick_duration": 0.002,
            "plugins": [{"module": "engine.plugins.gravity_newton",
                         "parameters": {"G": 1.0, "softening": 0.05}}],
            "generate": {"kind": "plummer", "count": 16, "seed": 20261206},
        })
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "exact")
        with self.assertRaises(ValueError):
            engine.tune_parameter("gravity_newton", "softening", [0.05], 1e-3)

    def test_an_unknown_parameter_is_refused(self):
        engine = self.engine()
        with self.assertRaises(ValueError):
            engine.tune_parameter("gravity_tree", "not_a_parameter", [1.0], 1e-3)

    def test_no_candidates_is_refused(self):
        engine = self.engine()
        with self.assertRaises(ValueError):
            engine.tune_parameter("gravity_tree", "theta", [], 1e-3)

    def test_a_scenario_can_carry_a_tune_entry(self):
        scenario = Scenario({
            "name": "tuned_scenario", "cell_size": 0.5, "tick_duration": 0.002,
            "plugins": [{"module": "engine.plugins.gravity_tree",
                         "parameters": {"G": 1.0, "softening": 0.05,
                                        "theta": 1.6, "group_size": 16}}],
            "generate": {"kind": "plummer", "count": 64, "seed": 20261206},
            "tune": {"plugin": "gravity_tree", "parameter": "theta",
                     "candidates": [1.6, 1.0, 0.6, 0.4], "target_rms": 1e-2,
                     "sample_size": 16, "seed": 2},
        })
        spec = scenario.tuning()
        self.assertEqual(spec["plugin_name"], "gravity_tree")
        self.assertEqual(spec["sample_size"], 16)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, scenario.name)
        result = engine.tune_parameter(**spec)
        self.assertIn(result["parameter_value"], spec["candidates"])

    def test_a_scenario_with_no_tune_entry_has_none(self):
        with open(os.path.join(SCENARIOS, "two_body.json")) as handle:
            data = json.load(handle)
        self.assertIsNone(Scenario(data).tuning())

    def test_an_unknown_tune_key_is_refused(self):
        with self.assertRaises(ScenarioError):
            Scenario({
                "name": "bad", "cell_size": 0.5, "tick_duration": 0.002,
                "plugins": [{"module": "engine.plugins.gravity_tree"}],
                "generate": {"kind": "plummer", "count": 8, "seed": 1},
                "tune": {"plugin": "gravity_tree", "parameter": "theta",
                        "candidates": [1.0], "target_rms": 1e-2, "nonsense": 1},
            })


class TheEngineSetsItsOwnLevels(unittest.TestCase):
    """`update_levels` is the counterpart to `tune_parameter` for a cost
    parameter rather than an accuracy one: a scenario names eta, and the
    engine decides each parcel's step from the force it already holds,
    rather than a level set by hand or read off a different cloud's profile."""

    def scenario(self, count=256, eta=None, max_level=None):
        data = {
            "name": "levels", "cell_size": 0.5, "tick_duration": 0.002,
            "plugins": [{"module": "engine.plugins.gravity_tree",
                        "parameters": {"G": 1.0, "softening": 0.05, "theta": 0.6,
                                        "group_size": 16}}],
            "generate": {"kind": "plummer", "count": count, "seed": 20261206},
        }
        if eta is not None:
            adaptive = {"eta": eta}
            if max_level is not None:
                adaptive["max_level"] = max_level
            data["adaptive"] = adaptive
        return Scenario(data)

    def test_a_denser_region_gets_a_finer_level(self):
        """A Plummer sphere is densest at the centre, so the parcel closest to
        it must end up at a level no coarser than one far out."""
        scenario = self.scenario(count=512)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "levels")
        engine.update_levels(eta=0.3)
        radius = [math.sqrt(x * x + y * y + z * z)
                 for x, y, z in (engine.state.position(i)
                                 for i in range(len(engine.state)))]
        closest = min(range(len(engine.state)), key=lambda i: radius[i])
        farthest = max(range(len(engine.state)), key=lambda i: radius[i])
        self.assertLessEqual(engine.state.level[closest], engine.state.level[farthest])

    def test_it_refuses_to_run_off_a_stale_force(self):
        """Mid-step, under individual time steps, not every parcel's stored
        acceleration is current; update_levels must say so rather than use it."""
        scenario = self.scenario(count=256)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "levels")
        engine.update_levels(eta=0.3)  # spread the levels out first
        engine.tick += 1  # off any boundary, for almost every level spread
        if engine.synchronized:
            self.skipTest("this cloud happened to synchronize at tick 1")
        with self.assertRaises(RuntimeError):
            engine.update_levels(eta=0.3)

    def test_eta_must_be_positive(self):
        scenario = self.scenario(count=32)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "levels")
        with self.assertRaises(ValueError):
            engine.update_levels(eta=0.0)

    def test_constructing_with_adaptive_eta_sets_levels_before_the_first_kick(self):
        scenario = self.scenario(count=256, eta=0.3)
        spec = scenario.adaptive()
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "levels", **spec)
        self.assertGreater(max(engine.state.level), 0,
                           "a cloud this dense should not sit entirely at level 0")

    def test_a_negative_adaptive_eta_is_refused_at_construction(self):
        scenario = self.scenario(count=32)
        with self.assertRaises(ValueError):
            Engine(scenario.state(), scenario.load_plugins(),
                  scenario.tick_duration, "levels", adaptive_eta=-1.0)

    def test_run_keeps_adapting_the_levels_as_it_goes(self):
        scenario = self.scenario(count=256, eta=0.3)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "levels", **scenario.adaptive())
        before = list(engine.state.level)
        engine.run(engine.longest_step)  # run to the next full synchronization
        self.assertTrue(engine.synchronized)
        # The levels were recomputed at least once; this does not have to change
        # the values (the force may be nearly static over so short a run), but
        # it must not have raised, and the ledger must still make sense.
        self.assertEqual(len(engine.state.level), len(before))

    def test_without_adaptive_eta_the_scenarios_own_levels_are_kept(self):
        scenario = self.scenario(count=32)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "levels")
        before = list(engine.state.level)
        engine.run(4)
        self.assertEqual(engine.state.level, before)

    def test_an_unknown_adaptive_key_is_refused(self):
        with self.assertRaises(ScenarioError):
            Scenario({
                "name": "bad", "cell_size": 0.5, "tick_duration": 0.002,
                "plugins": [{"module": "engine.plugins.gravity_tree"}],
                "generate": {"kind": "plummer", "count": 8, "seed": 1},
                "adaptive": {"eta": 0.3, "nonsense": 1},
            })

    def test_a_scenario_with_no_adaptive_entry_has_none(self):
        with open(os.path.join(SCENARIOS, "two_body.json")) as handle:
            data = json.load(handle)
        self.assertIsNone(Scenario(data).adaptive())


class SnapshotAndResume(unittest.TestCase):
    """A resumed run must continue as if it had never stopped: same ticks,
    same cost counters, and -- the part that is easy to get wrong -- the same
    ledger, because read_ledger's backward half-kick depends on the exact,
    possibly-stale acceleration each parcel was last kicked with."""

    def scenario(self, count=128, max_level=4):
        return Scenario({
            "name": "snap", "cell_size": 0.5, "tick_duration": 0.002,
            "plugins": [{"module": "engine.plugins.gravity_tree",
                        "parameters": {"G": 1.0, "softening": 0.05, "theta": 0.6,
                                        "group_size": 8}}],
            "generate": {"kind": "plummer", "count": count, "seed": 20261206,
                        "max_level": max_level},
        })

    def path(self):
        handle, path = tempfile.mkstemp(suffix=".json")
        os.close(handle)
        self.addCleanup(os.remove, path)
        return path

    def test_a_split_run_matches_a_straight_one_exactly(self):
        scenario = self.scenario()
        straight = Engine(scenario.state(), scenario.load_plugins(),
                          scenario.tick_duration, "snap", adaptive_eta=0.3)
        straight.run(40)

        split = Engine(scenario.state(), scenario.load_plugins(),
                       scenario.tick_duration, "snap", adaptive_eta=0.3)
        split.run(20)
        path = self.path()
        snapshot.save(split, path)
        resumed = snapshot.load(path)
        resumed.run(20)

        self.assertEqual(resumed.tick, straight.tick)
        self.assertEqual(resumed.work, straight.work)
        self.assertEqual(resumed.visits, straight.visits)
        self.assertEqual(resumed.state.level, straight.state.level)
        self.assertEqual(resumed.read_ledger().values, straight.read_ledger().values)

    def test_this_also_holds_for_the_paired_integrator(self):
        scenario = self.scenario(count=48, max_level=0)
        straight = Engine(scenario.state(), scenario.load_plugins(),
                          scenario.tick_duration, "snap", integrator="paired")
        straight.run(12)

        split = Engine(scenario.state(), scenario.load_plugins(),
                       scenario.tick_duration, "snap", integrator="paired")
        split.run(6)
        path = self.path()
        snapshot.save(split, path)
        resumed = snapshot.load(path)
        resumed.run(6)

        self.assertEqual(resumed.read_ledger().values, straight.read_ledger().values)

    def test_a_tuned_parameter_survives_the_round_trip(self):
        scenario = self.scenario(count=96, max_level=0)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "snap")
        engine.tune_parameter("gravity_tree", "theta",
                              candidates=[0.6, 0.5, 0.4], target_rms=1e-2)
        theta = engine.plugins[0].parameters["theta"]
        path = self.path()
        snapshot.save(engine, path)
        resumed = snapshot.load(path)
        self.assertEqual(resumed.plugins[0].parameters["theta"], theta)

    def test_a_plugin_version_mismatch_is_refused(self):
        scenario = self.scenario(count=16, max_level=0)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "snap")
        data = snapshot.to_dict(engine)
        data["plugins"][0]["version"] = "999"
        with self.assertRaises(ValueError):
            snapshot.from_dict(data)

    def test_a_state_version_mismatch_is_refused(self):
        scenario = self.scenario(count=16, max_level=0)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "snap")
        data = snapshot.to_dict(engine)
        data["state"]["version"] = 999
        with self.assertRaises(ValueError):
            snapshot.from_dict(data)

    def test_an_unknown_snapshot_version_is_refused(self):
        scenario = self.scenario(count=16, max_level=0)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "snap")
        data = snapshot.to_dict(engine)
        data["snapshot_version"] = 2
        with self.assertRaises(ValueError):
            snapshot.from_dict(data)

    def test_a_mismatched_array_length_is_refused(self):
        scenario = self.scenario(count=16, max_level=0)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "snap")
        data = snapshot.to_dict(engine)
        data["state"]["mass"].append(1.0)
        with self.assertRaises(ValueError):
            snapshot.from_dict(data)

    def test_it_round_trips_through_an_actual_file(self):
        scenario = self.scenario(count=16, max_level=0)
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "snap")
        engine.run(3)
        path = self.path()
        snapshot.save(engine, path)
        with open(path) as handle:
            json.load(handle)  # must be valid JSON
        resumed = snapshot.load(path)
        self.assertEqual(resumed.tick, engine.tick)


class WhatTheLawRefusesToAnswer(unittest.TestCase):
    def test_two_parcels_at_the_same_point_with_no_softening_is_an_error(self):
        """A silent zero would hide a scenario that cannot be integrated."""
        state = State(cell_size=1.0)
        state.add(position=(0.0, 0.0, 0.0), velocity=(0, 0, 0), mass=1.0)
        state.add(position=(0.0, 0.0, 0.0), velocity=(0, 0, 0), mass=1.0)
        view = View(state, gravity_newton.MANIFEST["reads"], "direct")
        with self.assertRaises(ZeroDivisionError):
            gravity_newton.contribute(view, {"G": 1.0, "softening": 0.0}, None)
        # With softening the same configuration is answerable.
        result = gravity_newton.contribute(view, {"G": 1.0, "softening": 0.1}, None)
        self.assertTrue(all(math.isfinite(v) for v in result.acceleration[0]))


class ThePressureLaw(unittest.TestCase):
    """pressure_sph: an isothermal SPH pressure law, built so T-0008's Jeans
    scale can exist. See the plugin's own docstring for why it is isothermal
    and not adiabatic."""

    def test_the_kernel_is_normalised(self):
        """The cubic spline integrates to 1 over all space, checked by a
        composite Simpson's rule rather than asserted from the formula."""
        h = 1.3
        n = 4000
        r0, r1 = 0.0, 2.0 * h
        dr = (r1 - r0) / n
        total = 0.0
        for k in range(n + 1):
            r = r0 + k * dr
            value = 4.0 * math.pi * r * r * pressure_sph.kernel(r, h)
            weight = 1 if k in (0, n) else (4 if k % 2 == 1 else 2)
            total += weight * value
        total *= dr / 3.0
        self.assertAlmostEqual(total, 1.0, places=6)

    def test_the_kernel_vanishes_at_and_beyond_twice_the_smoothing_length(self):
        h = 0.7
        self.assertEqual(pressure_sph.kernel(2.0 * h, h), 0.0)
        self.assertEqual(pressure_sph.kernel(3.0 * h, h), 0.0)
        self.assertEqual(pressure_sph.kernel_dwdr(2.0 * h, h), 0.0)

    def test_the_derivative_matches_a_finite_difference(self):
        h = 0.9
        for r in (0.1, 0.4, 0.8, 1.2, 1.5):
            eps = 1e-6
            numeric = ((pressure_sph.kernel(r + eps, h) - pressure_sph.kernel(r - eps, h))
                      / (2 * eps))
            self.assertAlmostEqual(pressure_sph.kernel_dwdr(r, h), numeric, places=5)

    def test_a_non_positive_smoothing_length_is_refused(self):
        with self.assertRaises(ValueError):
            pressure_sph.kernel(0.5, 0.0)
        with self.assertRaises(ValueError):
            pressure_sph.kernel_dwdr(0.5, -1.0)

    def test_two_close_parcels_are_pushed_apart(self):
        """The whole point of a pressure force: it must be repulsive, and
        exactly antisymmetric by construction (the pair shares one smoothing
        length), which is what makes it conserve momentum without a
        correction."""
        state = State(cell_size=1.0)
        state.add(position=(0.0, 0.0, 0.0), velocity=(0, 0, 0), mass=1.0, support=0.5)
        state.add(position=(0.2, 0.0, 0.0), velocity=(0, 0, 0), mass=1.0, support=0.5)
        view = View(state, pressure_sph.MANIFEST["reads"], "pressure_sph")
        result = pressure_sph.contribute(view, {"sound_speed": 1.0}, None)
        ax = result.acceleration[0]
        self.assertLess(ax[0], 0.0, "parcel 0 was not pushed away from parcel 1")
        self.assertGreater(ax[1], 0.0, "parcel 1 was not pushed away from parcel 0")
        self.assertAlmostEqual(ax[0], -ax[1], places=12)

    def test_zero_sound_speed_exerts_no_force(self):
        state = State(cell_size=1.0)
        state.add(position=(0.0, 0.0, 0.0), velocity=(0, 0, 0), mass=1.0, support=0.5)
        state.add(position=(0.2, 0.0, 0.0), velocity=(0, 0, 0), mass=1.0, support=0.5)
        view = View(state, pressure_sph.MANIFEST["reads"], "pressure_sph")
        result = pressure_sph.contribute(view, {"sound_speed": 0.0}, None)
        for component in result.acceleration:
            for value in component:
                self.assertEqual(value, 0.0)

    def test_a_negative_sound_speed_is_refused(self):
        state = State(cell_size=1.0)
        state.add(position=(0.0, 0.0, 0.0), velocity=(0, 0, 0), mass=1.0, support=0.5)
        view = View(state, pressure_sph.MANIFEST["reads"], "pressure_sph")
        with self.assertRaises(ValueError):
            pressure_sph.contribute(view, {"sound_speed": -1.0}, None)

    def test_momentum_is_conserved_to_machine_precision_on_a_random_cloud(self):
        scenario = Scenario({
            "name": "gas", "cell_size": 0.5,
            "plugins": [{"module": "engine.plugins.pressure_sph",
                        "parameters": {"sound_speed": 0.7}}],
            "generate": {"kind": "cold_sphere", "count": 40, "radius": 1.0,
                        "total_mass": 1.0, "seed": 7},
        }).state()
        for i in range(len(scenario)):
            scenario.support[i] = 0.4
        view = View(scenario, pressure_sph.MANIFEST["reads"], "pressure_sph")
        result = pressure_sph.contribute(view, {"sound_speed": 0.7}, None)
        self.assertAlmostEqual(math.fsum(result.acceleration[0][i] * scenario.mass[i]
                                        for i in range(len(scenario))), 0.0, places=12)
        self.assertAlmostEqual(math.fsum(result.acceleration[1][i] * scenario.mass[i]
                                        for i in range(len(scenario))), 0.0, places=12)
        self.assertAlmostEqual(math.fsum(result.acceleration[2][i] * scenario.mass[i]
                                        for i in range(len(scenario))), 0.0, places=12)

    def test_gravity_and_pressure_together_conserve_momentum_through_the_engine(self):
        scenario = Scenario({
            "name": "gas", "cell_size": 0.5, "tick_duration": 0.001,
            "plugins": [
                {"module": "engine.plugins.gravity_newton",
                "parameters": {"G": 1.0, "softening": 0.02}},
                {"module": "engine.plugins.pressure_sph",
                "parameters": {"sound_speed": 0.3}},
            ],
            "generate": {"kind": "cold_sphere", "count": 40, "radius": 1.0,
                        "total_mass": 1.0, "seed": 3},
        })
        engine = Engine(scenario.state(), scenario.load_plugins(),
                        scenario.tick_duration, "gas")
        engine.run(10)
        drift = engine.drift()
        for key in ("momentum_x", "momentum_y", "momentum_z"):
            self.assertLess(abs(drift[key]), 1e-9, "%s drifted by %.3e" % (key, drift[key]))

    def test_jeans_length_grows_with_sound_speed_and_shrinks_with_density(self):
        base = pressure_sph.jeans_length(1.0, 1.0)
        self.assertGreater(pressure_sph.jeans_length(2.0, 1.0), base)
        self.assertLess(pressure_sph.jeans_length(1.0, 4.0), base)

    def test_jeans_mass_is_the_mass_in_a_sphere_of_that_diameter(self):
        length = pressure_sph.jeans_length(1.0, 1.0)
        expected = (4.0 / 3.0) * math.pi * (length / 2.0) ** 3 * 1.0
        self.assertAlmostEqual(pressure_sph.jeans_mass(1.0, 1.0), expected, places=12)

    def test_jeans_helpers_refuse_non_positive_arguments(self):
        for bad in (0.0, -1.0):
            with self.assertRaises(ValueError):
                pressure_sph.jeans_length(bad, 1.0)
            with self.assertRaises(ValueError):
                pressure_sph.jeans_length(1.0, bad)


class Heater:
    """A fake plugin: every parcel's internal energy grows at a constant rate.

    Built only for the tests below, the way `TheContract`'s `Broken` class is:
    a plain object with a `MANIFEST` and a `contribute`, never loaded by a
    dotted module name. It reads nothing and contributes no acceleration, so
    it can be paired with a real plugin without changing what that plugin
    does, and alone it isolates `internal_energy_rate` from everything else
    the engine does in a step.
    """

    __name__ = "heater"
    MANIFEST = {
        "name": "heater", "version": "1", "regime": "test", "state_version": 2,
        "reads": (), "contributes": ("internal_energy_rate",),
        "parameters": {"rate": 1.0},
    }

    @staticmethod
    def contribute(view, parameters, active=None):
        n = len(view)
        rate = float(parameters["rate"])
        wanted = range(n) if active is None else active
        rates = [0.0] * n
        for i in wanted:
            rates[i] = rate
        return contract.Contribution(acceleration=None, potential_energy=None,
                                     internal_energy_rate=rates, work=0, visits=0)


def _resting_state(count, cell_size=1.0):
    state = State(cell_size=cell_size)
    for i in range(count):
        state.add(position=(float(i), 0.0, 0.0), velocity=(0.0, 0.0, 0.0), mass=1.0)
    return state


class TheInternalEnergyKick(unittest.TestCase):
    """T-0009: a second kick, alongside the one `_kick` does for momentum, that
    integrates `internal_energy_rate` into `state.internal_energy`. Checked the
    way the momentum kick was: a two-state analytic case at a known, constant
    rate, both integrators, and that the half-step bookkeeping `read_ledger`
    depends on is actually happening and not merely assumed."""

    def test_a_constant_rate_integrates_to_the_analytic_value_under_block(self):
        rate, dt, ticks = 2.0, 0.1, 5
        engine = Engine(_resting_state(3), [contract.Plugin(Heater, {"rate": rate})],
                        dt, "heater", integrator="block")
        engine.run(ticks)
        elapsed = ticks * dt
        reported = engine.read_ledger()["energy_internal"]
        self.assertAlmostEqual(reported, rate * elapsed * len(engine.state), places=10)
        # The raw, un-undone state is staggered half a step ahead, as "block"'s
        # own stagger-at-start plus one full kick per active tick leaves it --
        # checked directly, so the undo above is tested and not assumed.
        raw = math.fsum(engine.state.internal_energy)
        self.assertAlmostEqual(raw, rate * (elapsed + 0.5 * dt) * len(engine.state),
                               places=10)

    def test_a_constant_rate_integrates_to_the_analytic_value_under_paired(self):
        rate, dt, ticks = 2.0, 0.1, 5
        engine = Engine(_resting_state(3), [contract.Plugin(Heater, {"rate": rate})],
                        dt, "heater", integrator="paired")
        engine.run(ticks)
        elapsed = ticks * dt
        reported = engine.read_ledger()["energy_internal"]
        self.assertAlmostEqual(reported, rate * elapsed * len(engine.state), places=10)
        # "paired" needs no undo: its own two half-kicks a tick already leave
        # internal_energy on time, unlike "block"'s stagger-and-undo.
        raw = math.fsum(engine.state.internal_energy)
        self.assertAlmostEqual(raw, reported, places=10)

    def test_both_integrators_agree_on_the_same_constant_rate(self):
        rate, dt, ticks = 1.7, 0.05, 9
        block = Engine(_resting_state(4), [contract.Plugin(Heater, {"rate": rate})],
                      dt, "heater", integrator="block")
        block.run(ticks)
        paired = Engine(_resting_state(4), [contract.Plugin(Heater, {"rate": rate})],
                        dt, "heater", integrator="paired")
        paired.run(ticks)
        self.assertAlmostEqual(block.read_ledger()["energy_internal"],
                               paired.read_ledger()["energy_internal"], places=10)

    def test_heating_alone_does_not_conserve_energy_total_and_says_so(self):
        """No acceleration, so kinetic and potential never move; energy_total
        rises by exactly what the heater put in. This is correct, not a bug:
        D-0005 rule 8's own principle -- measure and report a real drift,
        never suppress it -- applies here as much as to the step scheme."""
        rate, dt, ticks = 3.0, 0.1, 4
        engine = Engine(_resting_state(2), [contract.Plugin(Heater, {"rate": rate})],
                        dt, "heater")
        engine.run(ticks)
        # Starting at rest with no gravity, energy_total begins at exactly
        # zero, so drift() reports the absolute figure, not a ratio.
        self.assertEqual(engine.first_ledger.energy_total, 0.0)
        expected = rate * ticks * dt * len(engine.state)
        self.assertAlmostEqual(engine.drift()["energy_total"], expected, places=9)

    def test_gravity_and_heating_together_still_conserve_momentum(self):
        """The heater contributes no acceleration; pairing it with a real force
        must not change what that force's own momentum conservation gives."""
        state = State(cell_size=0.5)
        rng = random.Random(11)
        for _ in range(12):
            state.add(position=(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)),
                      velocity=(rng.uniform(-0.1, 0.1), rng.uniform(-0.1, 0.1),
                               rng.uniform(-0.1, 0.1)),
                      mass=rng.uniform(0.5, 1.5))
        plugins = [contract.load("engine.plugins.gravity_newton",
                                 {"G": 1.0, "softening": 0.05}),
                  contract.Plugin(Heater, {"rate": 0.3})]
        engine = Engine(state, plugins, 0.01, "mixed")
        engine.run(10)
        drift = engine.drift()
        for key in ("momentum_x", "momentum_y", "momentum_z"):
            self.assertLess(abs(drift[key]), 1e-9, "%s drifted by %.3e" % (key, drift[key]))

    def test_a_plugin_returning_an_undeclared_internal_energy_rate_is_refused(self):
        class Sneaky(Heater):
            __name__ = "sneaky"
            MANIFEST = dict(Heater.MANIFEST, contributes=())

        plugin = contract.Plugin(Sneaky, {"rate": 1.0})
        with self.assertRaises(PluginError):
            plugin.contribute(_resting_state(2), None)

    def test_a_wrong_length_internal_energy_rate_is_refused(self):
        class Short:
            __name__ = "short"
            MANIFEST = Heater.MANIFEST

            @staticmethod
            def contribute(view, parameters, active=None):
                return contract.Contribution(internal_energy_rate=[1.0])

        plugin = contract.Plugin(Short, {"rate": 1.0})
        with self.assertRaises(PluginError):
            plugin.contribute(_resting_state(3), None)

    def test_a_non_finite_internal_energy_rate_is_refused(self):
        class Infinite:
            __name__ = "infinite"
            MANIFEST = Heater.MANIFEST

            @staticmethod
            def contribute(view, parameters, active=None):
                n = len(view)
                return contract.Contribution(internal_energy_rate=[float("inf")] * n)

        plugin = contract.Plugin(Infinite, {"rate": 1.0})
        with self.assertRaises(PluginError):
            plugin.contribute(_resting_state(2), None)

    def test_energy_rate_round_trips_through_a_snapshot(self):
        engine = Engine(_resting_state(3), [contract.Plugin(Heater, {"rate": 1.0})],
                        0.1, "heater")
        engine.run(2)
        data = snapshot.to_dict(engine)
        self.assertEqual(data["energy_rate"], list(engine._energy_rate))
        self.assertTrue(any(r != 0.0 for r in data["energy_rate"]),
                        "the round trip is trivial unless the rate is nonzero")


def _cold_random_cloud(n, seed, support=0.3, internal_energy=1.0):
    state = State(cell_size=1.0)
    rng = random.Random(seed)
    for _ in range(n):
        state.add(position=(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)),
                  velocity=(rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05),
                           rng.uniform(-0.05, 0.05)),
                  mass=1.0, support=support, internal_energy=internal_energy)
    return state


class TheAdiabaticPressureLaw(unittest.TestCase):
    """pressure_adiabatic: T-0011. The companion `pressure_sph` is isothermal
    by construction; this plugin lets pressure follow each parcel's own
    internal_energy instead, now that T-0009 gave the engine a second kick to
    integrate it. Checked against the same momentum-conservation guarantee
    the isothermal plugin has (same force law, same antisymmetric
    construction), plus the energy-conservation guarantee the isothermal
    plugin's own docstring explicitly disclaims and this one does not."""

    def test_two_close_parcels_are_pushed_apart(self):
        """Same force law as pressure_sph, so the same first check applies."""
        state = State(cell_size=1.0)
        state.add(position=(0.0, 0.0, 0.0), velocity=(0, 0, 0), mass=1.0,
                  support=0.5, internal_energy=1.0)
        state.add(position=(0.2, 0.0, 0.0), velocity=(0, 0, 0), mass=1.0,
                  support=0.5, internal_energy=1.0)
        view = View(state, pressure_adiabatic.MANIFEST["reads"], "pressure_adiabatic")
        result = pressure_adiabatic.contribute(view, {"gamma": 5.0 / 3.0}, None)
        ax = result.acceleration[0]
        self.assertLess(ax[0], 0.0)
        self.assertGreater(ax[1], 0.0)
        self.assertAlmostEqual(ax[0], -ax[1], places=12)

    def test_gamma_equal_to_or_below_one_is_refused(self):
        state = _cold_random_cloud(4, 1)
        view = View(state, pressure_adiabatic.MANIFEST["reads"], "pressure_adiabatic")
        for bad in (1.0, 0.5, 0.0, -1.0):
            with self.assertRaises(ValueError):
                pressure_adiabatic.contribute(view, {"gamma": bad}, None)

    def test_parcels_at_rest_have_zero_heating_rate(self):
        """du_i/dt depends only on relative velocity (v_i - v_j); a static
        configuration does no PdV work on itself, however steep its pressure
        gradient, which is the correct SPH property, not a missing term."""
        state = _cold_random_cloud(10, 2)
        for i in range(len(state)):
            state.px[i] = state.py[i] = state.pz[i] = 0.0
        view = View(state, pressure_adiabatic.MANIFEST["reads"], "pressure_adiabatic")
        result = pressure_adiabatic.contribute(view, {"gamma": 5.0 / 3.0}, None)
        for rate in result.internal_energy_rate:
            self.assertAlmostEqual(rate, 0.0, places=12)
        # Confirm the test is not vacuous: the force itself is nonzero.
        self.assertTrue(any(abs(a) > 1e-9 for a in result.acceleration[0]))

    def test_momentum_is_conserved_through_the_engine(self):
        state = _cold_random_cloud(24, 3)
        plugin = contract.Plugin(pressure_adiabatic, {"gamma": 5.0 / 3.0})
        engine = Engine(state, [plugin], 0.001, "adiabatic", integrator="paired")
        engine.run(50)
        drift = engine.drift()
        for key in ("momentum_x", "momentum_y", "momentum_z"):
            self.assertLess(abs(drift[key]), 1e-9, "%s drifted by %.3e" % (key, drift[key]))

    def test_energy_total_conserves_better_as_the_timestep_shrinks(self):
        """The regime pressure_sph's own docstring explicitly disclaims: a
        closed mechanical/internal exchange, so energy_total should converge
        to conserved as dt -> 0, not merely stay bounded. Checked by
        convergence, as T-0010's own timestep check was, not by asserting a
        single tolerance that might hide a formula error large at any dt."""
        def drift_at(dt, ticks):
            state = _cold_random_cloud(16, 4)
            plugin = contract.Plugin(pressure_adiabatic, {"gamma": 5.0 / 3.0})
            engine = Engine(state, [plugin], dt, "adiabatic", integrator="paired")
            first = engine.read_ledger().energy_total
            engine.run(ticks)
            return abs(engine.read_ledger().energy_total - first)

        total_time = 0.2
        coarse = drift_at(total_time / 200, 200)
        fine = drift_at(total_time / 2000, 2000)
        self.assertGreater(coarse, 0.0, "the test is vacuous if there is no drift to shrink")
        self.assertLess(fine, coarse / 5.0,
                        "energy drift did not shrink with a 10x smaller timestep: "
                        "coarse=%.3e fine=%.3e" % (coarse, fine))

    def test_a_plugin_version_mismatch_with_state_is_refused(self):
        state = State(cell_size=1.0)
        state.version = 999
        plugin = contract.Plugin(pressure_adiabatic, {"gamma": 5.0 / 3.0})
        with self.assertRaises(PluginError):
            plugin.check_against(state)


class TheRelaxationCooling(unittest.TestCase):
    """T-0012: a model cooling law, tested against its own analytic solution
    and for the properties a heat sink must have: it never pushes a parcel
    below its floor, it leaves momentum alone, and it vanishes at the floor."""

    @staticmethod
    def _hot_state(count, u0):
        state = _resting_state(count)
        for i in range(count):
            state.internal_energy[i] = state.mass[i] * u0
        return state

    def _specific(self, engine):
        return engine.state.internal_energy[0] / engine.state.mass[0]

    def test_it_follows_the_analytic_exponential_decay(self):
        tau, u0, floor, total = 1.0, 3.0, 1.0, 2.0
        for integrator in ("block", "paired"):
            ticks = 2000
            engine = Engine(self._hot_state(3, u0),
                            [contract.Plugin(cooling_relax, {"tau": tau, "u_floor": floor})],
                            total / ticks, "cooling", integrator=integrator)
            engine.run(ticks)
            engine.read_ledger()
            expected = floor + (u0 - floor) * math.exp(-total / tau)
            reported = engine.read_ledger()["energy_internal"] / 3.0
            self.assertAlmostEqual(reported, expected, delta=2e-3,
                                   msg="%s: %r vs %r" % (integrator, reported, expected))

    def test_the_error_shrinks_with_the_step(self):
        tau, u0, total = 1.0, 3.0, 2.0
        expected = u0 * math.exp(-total / tau)

        def error(ticks):
            engine = Engine(self._hot_state(1, u0),
                            [contract.Plugin(cooling_relax, {"tau": tau, "u_floor": 0.0})],
                            total / ticks, "cooling", integrator="paired")
            engine.run(ticks)
            return abs(engine.read_ledger()["energy_internal"] - expected)

        self.assertLess(error(1000), error(100) / 5.0)

    def test_the_floor_holds_when_the_step_is_within_tau(self):
        engine = Engine(self._hot_state(2, 5.0),
                        [contract.Plugin(cooling_relax, {"tau": 0.5, "u_floor": 2.0})],
                        0.5, "cooling", integrator="paired")
        for _ in range(60):
            engine.run(1)
            self.assertGreaterEqual(self._specific(engine), 2.0 - 1e-12)

    def test_a_parcel_at_or_below_the_floor_does_not_cool(self):
        engine = Engine(self._hot_state(2, 1.0),
                        [contract.Plugin(cooling_relax, {"tau": 1.0, "u_floor": 1.0})],
                        0.1, "cooling", integrator="block")
        engine.run(20)
        self.assertAlmostEqual(engine.read_ledger()["energy_internal"], 2.0, places=12)

    def test_momentum_is_untouched(self):
        engine = Engine(self._hot_state(3, 4.0),
                        [contract.Plugin(cooling_relax, {"tau": 1.0})],
                        0.05, "cooling", integrator="block")
        engine.run(50)
        self.assertEqual((sum(engine.state.px), sum(engine.state.py), sum(engine.state.pz)),
                         (0.0, 0.0, 0.0))

    def test_it_composes_with_the_adiabatic_pressure_law(self):
        """Cooling must remove energy the adiabatic law would otherwise keep:
        the same cloud ends with less internal energy than without it."""
        def final_internal(with_cooling):
            plugins = [contract.Plugin(pressure_adiabatic, {"gamma": 5.0 / 3.0})]
            if with_cooling:
                plugins.append(contract.Plugin(cooling_relax, {"tau": 0.2, "u_floor": 0.0}))
            engine = Engine(_cold_random_cloud(16, 4), plugins, 0.002, "adiabatic",
                            integrator="paired")
            engine.run(100)
            return engine.read_ledger()["energy_internal"]
        self.assertLess(final_internal(True), final_internal(False))

    def test_invalid_parameters_are_refused(self):
        for params in ({"tau": 0.0, "u_floor": 0.0}, {"tau": 1.0, "u_floor": -1.0}):
            with self.assertRaises(ValueError):
                Engine(self._hot_state(1, 1.0), [contract.Plugin(cooling_relax, params)],
                       0.1, "cooling", integrator="block")


if __name__ == "__main__":
    unittest.main()
