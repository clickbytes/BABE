#!/usr/bin/env python3
"""Stepping parcels at their own rate: what it is worth, and what I got wrong.

[D-0005](../decisions/D-0005.md) rule 8 steps each parcel at its own power of two
of the tick, because a collapsing cloud spans many orders of magnitude in density
and a single step set by the densest part wastes nearly all the work. In
conversation on 2026-12-06 I put the value of that at 100 to 1000 times and
called it the largest remaining lever.

**That estimate was wrong, and the arithmetic below says why.** The saving is
fixed by the distribution of parcels across levels and by nothing else:

    saving = 1 / sum over levels of (fraction at level L) / 2^L

Read that expression and the density contrast turns out not to be the thing that
matters. Once the coarsest step is a few times the finest, the sum is dominated
by the **fraction of parcels still at the finest level**, and the saving is about
one over that fraction. So:

- half the parcels at the finest level: the saving cannot pass 2, whatever the
  contrast, even at twenty decades of density;
- one per cent at the finest level: about 91;
- one in a thousand: about 500.

The contrast decides how coarse the coarsest step may be. The **concentration**
decides the saving. Those are different quantities and I ran them together.

Worse for the estimate: this cuts against adaptive resolution, which puts more
parcels where matter is collapsing, which is exactly where the steps are finest.
The two optimisations pull in opposite directions, and nothing in D-0005 said so.

What is measured here, on a relaxed cloud, is a saving of 1.39 against a ceiling
of 1.49. The measurement is near its ceiling and the ceiling is low, because a
relaxed Plummer sphere has almost no contrast. A realistic figure for a collapse
with adaptive resolution is some small number of times, not three orders of
magnitude, and this project has not yet run a collapse to measure it.

The second half of this script is about accuracy, where there **is** a large
result: the engine's two integrators differ by a factor of about 100 in how well
they conserve momentum under mixed levels.

Standard library only.

    python analysis/step_levels.py
    python analysis/step_levels.py --self-test
"""

import argparse
import math
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.engine import Engine        # noqa: E402
from engine.scenario import Scenario, read  # noqa: E402

SEED = 20261206
SCENARIOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "engine", "scenarios")


def ceiling(levels):
    """The best saving a level distribution allows. No integrator can beat it."""
    total = sum(levels.values())
    stepped = math.fsum(count / 2.0 ** level for level, count in levels.items())
    return total / stepped if stepped else 1.0


def saving_if(fraction_finest, coarsest_level):
    """The saving when `fraction_finest` of the parcels stay at the finest level.

    The rest are taken to sit at the coarsest, which is the most favourable
    arrangement and therefore an upper bound.
    """
    return 1.0 / (fraction_finest
                  + (1.0 - fraction_finest) / 2.0 ** coarsest_level)


def graded_cloud(max_level, count=256):
    return Scenario({
        "name": "graded", "cell_size": 0.5, "tick_duration": 0.002,
        "plugins": [{"module": "engine.plugins.gravity_tree",
                     "parameters": {"G": 1.0, "softening": 0.05, "theta": 0.5,
                                    "group_size": 16}}],
        "generate": {"kind": "plummer", "count": count, "seed": SEED,
                     "max_level": max_level},
    })


def run_cloud(max_level, integrator, ticks, count=256):
    scenario = graded_cloud(max_level, count)
    state = scenario.state()
    engine = Engine(state, scenario.load_plugins(), scenario.tick_duration,
                    "graded", integrator=integrator)
    before = engine.work
    engine.run(ticks)
    part, worst = engine.worst_drift()
    return {"work": engine.work - before, "part": part, "drift": worst,
            "levels": Counter(state.level)}


def two_body_drift(integrator, scenario="two_body_mixed_levels", ticks=628):
    scenario_file = read(os.path.join(SCENARIOS, scenario + ".json"))
    engine = Engine(scenario_file.state(), scenario_file.load_plugins(),
                    scenario_file.tick_duration, scenario, integrator=integrator)
    engine.run(ticks)
    part, worst = engine.worst_drift()
    return part, worst, engine.synchronized


def report(stream=sys.stdout):
    w = stream.write

    w("What a level distribution allows, before any code is written\n")
    w("============================================================\n\n")
    levels = run_cloud(4, "block", 0)["levels"]
    w("  A relaxed Plummer cloud of %d parcels, levels set from the local\n"
      % sum(levels.values()))
    w("  dynamical time rather than by hand:\n\n")
    for level in sorted(levels):
        w("    level %d, step %3d ticks: %4d parcels\n"
          % (level, 2 ** level, levels[level]))
    w("\n  ceiling on the saving, from the distribution alone: %.2fx\n"
      % ceiling(levels))

    w("\n\nWhat the engine actually gets\n")
    w("=============================\n\n")
    ticks = 64
    w("  %d ticks, force work charged per run, the tree with groups of 16.\n\n" % ticks)
    w("  %-14s %-10s %14s %12s %14s\n"
      % ("levels", "integrator", "force work", "saving", "worst drift"))
    base = None
    for max_level, integrator in ((0, "block"), (2, "block"), (4, "block"),
                                  (4, "paired")):
        row = run_cloud(max_level, integrator, ticks)
        if base is None:
            base = row["work"]
        w("  %-14s %-10s %14d %11.2fx %14.3e\n"
          % ("uniform" if max_level == 0 else "graded 0-%d" % max_level,
             integrator, row["work"], base / row["work"], row["drift"]))
    w("\n  The measured saving is close to the ceiling above, so little is being\n")
    w("  left on the table by the implementation. The ceiling is simply low.\n")
    w("\n  One cost does not shrink with the active set and should: the tree is\n")
    w("  rebuilt for the whole cloud every tick. A real engine refits it.\n")

    w("\n\nWhy the estimate of 100 to 1000 times was wrong\n")
    w("===============================================\n\n")
    w("  The saving is one over the sum of (fraction at level L) / 2^L. Once the\n")
    w("  coarsest step is a few times the finest, that sum is dominated by the\n")
    w("  fraction still at the FINEST level, not by how coarse the coarsest is.\n")
    w("  So the density contrast decides the ceiling on the coarsest step, and\n")
    w("  the concentration decides the saving. Those are two things.\n\n")
    w("  With half the parcels at the finest level, against density contrast:\n\n")
    w("    %-18s %14s %12s\n" % ("density spread", "coarsest level", "saving"))
    for decades in (1, 2, 4, 6, 10, 20):
        coarsest = math.log2(10 ** (decades / 2.0))
        w("    %-18s %14.1f %11.2fx\n"
          % ("10^%d" % decades, coarsest, saving_if(0.5, coarsest)))
    w("\n  It never passes 2. Now against concentration, at six decades:\n\n")
    w("    %-26s %12s\n" % ("at the finest level", "saving"))
    coarsest = math.log2(10 ** 3.0)
    for fraction in (0.5, 0.1, 0.01, 0.001):
        w("    %-26s %11.1fx\n"
          % ("%.1f%% of parcels" % (100 * fraction),
             saving_if(fraction, coarsest)))
    w("\n  That is where the large factors live, and they need nearly every parcel\n")
    w("  to be coarse. **Adaptive resolution works against exactly that**: it puts\n")
    w("  more parcels where matter is collapsing, which is where the steps are\n")
    w("  finest. The two optimisations pull in opposite directions and D-0005 did\n")
    w("  not say so. A realistic figure for a collapse with adaptive resolution is\n")
    w("  a small number of times, and this project has not run a collapse to\n")
    w("  measure it.\n")

    w("\n\nWhere there IS a large result: which integrator\n")
    w("==============================================\n\n")
    w("  Both integrators are kick-drift-kick for a parcel's own step. They\n")
    w("  differ in what the other parcels do meanwhile. 'paired' drifts only the\n")
    w("  parcels taking a step, so a slow parcel jumps a whole step ahead of the\n")
    w("  fast ones and they feel a force from its future. 'block' drifts every\n")
    w("  parcel every tick and recomputes the force only for those taking a step,\n")
    w("  so every position is at one common time.\n\n")
    w("  %-26s %-10s %14s %-20s\n"
      % ("scenario", "integrator", "worst drift", "part"))
    for scenario in ("two_body", "two_body_mixed_levels"):
        for integrator in ("paired", "block"):
            part, worst, _ = two_body_drift(integrator, scenario)
            w("  %-26s %-10s %14.3e %-20s\n"
              % (scenario, integrator, worst, part))
    w("\n  The two scenarios are the same physical system; the second simply steps\n")
    w("  one of its two parcels half as often. So the difference is the scheme.\n")
    paired = two_body_drift("paired")[1]
    block = two_body_drift("block")[1]
    w("\n  Under mixed levels the block integrator conserves about %.0f times\n"
      % abs(paired / block))
    w("  better. Under uniform levels the two agree exactly, which is the check\n")
    w("  that matters: a scheme for mixed levels that changed the answer for\n")
    w("  uniform ones would be a different scheme, not a better one.\n")
    uniform_block = two_body_drift("block", "two_body")[1]
    w("\n  This does not make individual steps free. Stepped uniformly the same\n")
    w("  system holds its conserved quantities to %.1e, which is the arithmetic\n"
      % abs(uniform_block))
    w("  and nothing else; stepped at two levels it holds them to %.1e, because\n"
      % abs(block))
    w("  the force on a slow parcel is still out of date. The ratio between those\n")
    w("  is not worth quoting, since the first is machine precision. What is worth\n")
    w("  quoting is the second figure: %.1e is the price of D-0005 rule 8 on this\n"
      % abs(block))
    w("  system, and it is now a number rather than a worry.\n")


def self_test():
    failures = []

    def ok(label, condition, detail=""):
        if not condition:
            failures.append(label + (": " + detail if detail else ""))

    # The arithmetic the correction rests on.
    ok("a uniform distribution allows no saving",
       abs(ceiling({0: 100}) - 1.0) < 1e-12)
    ok("all parcels two levels up allows four times",
       abs(ceiling({2: 100}) - 4.0) < 1e-12)
    ok("half at the finest level caps the saving below two",
       saving_if(0.5, 40) < 2.0 and saving_if(0.5, 40) > 1.99)
    ok("one per cent at the finest level allows about ninety",
       80.0 < saving_if(0.01, 10) < 100.0,
       "%.1f" % saving_if(0.01, 10))
    ok("the ceiling never rises with more parcels at the finest level",
       saving_if(0.001, 10) > saving_if(0.01, 10) > saving_if(0.1, 10))

    # The integrators. The first is the one that would catch a scheme for mixed
    # levels that quietly changed the uniform answer.
    uniform_paired = two_body_drift("paired", "two_body")[1]
    uniform_block = two_body_drift("block", "two_body")[1]
    ok("the two integrators agree under uniform levels",
       abs(uniform_paired) < 1e-13 and abs(uniform_block) < 1e-13,
       "%.3e and %.3e" % (uniform_paired, uniform_block))

    mixed_paired = two_body_drift("paired")[1]
    mixed_block = two_body_drift("block")[1]
    ok("the block integrator conserves far better under mixed levels",
       abs(mixed_paired / mixed_block) > 20.0,
       "%.1f times" % abs(mixed_paired / mixed_block))
    ok("mixed levels still cost something under either integrator",
       abs(mixed_block) > abs(uniform_block) * 10.0,
       "%.3e against %.3e" % (mixed_block, uniform_block))

    # A graded cloud must save force work and must not save it by skipping parcels.
    uniform = run_cloud(0, "block", 32)
    graded = run_cloud(4, "block", 32)
    ok("grading the levels saves force work",
       graded["work"] < uniform["work"],
       "%d against %d" % (graded["work"], uniform["work"]))
    ok("the saving does not exceed what the distribution allows",
       uniform["work"] / graded["work"] <= ceiling(graded["levels"]) * 1.05,
       "%.2f against a ceiling of %.2f"
       % (uniform["work"] / graded["work"], ceiling(graded["levels"])))
    ok("the paired integrator saves nothing, since it recomputes everything",
       run_cloud(4, "paired", 32)["work"] >= uniform["work"] * 0.99)

    for line in failures:
        print("FAIL " + line)
    if not failures:
        print("every check passed")
    return 1 if failures else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
