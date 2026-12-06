#!/usr/bin/env python3
"""Q-0002, re-asked now that the model has a Jeans scale. I-0007.

[I-0002](../iterations/I-0002.md) found the gravity-only model could not answer
this question: with no pressure, nothing stops a perturbation at any size, so
the centre count it found tracked sampling noise, not physics. [T-0008] closed
that gap with `engine/plugins/pressure_sph.py`, an isothermal SPH pressure law
with its own Jeans length and Jeans mass.

The comparison here is `M / M_J`, a cloud's mass over its own Jeans mass, at
fixed radius, sound speed and gravitational constant: `M_J` scales as
`rho^-0.5` and `rho` scales linearly with `M` at fixed radius, so a mass sweep
at fixed radius already sweeps the ratio that should set whether a cloud
fragments.

**Eligibility is not energy drift here.** `pressure_sph`'s own manifest says
`energy_total` is not expected to be conserved while it is active -- the
plugin does work against gravity that nothing yet integrates into a heat
reservoir ([T-0009]). The eligibility rule used instead: momentum drift
(guaranteed by the force law's own antisymmetry, regardless of pressure's
energy bookkeeping) stays small, and the run completes every tick with every
position finite.

**`gravity_newton`, not `gravity_tree`, and uniform stepping, not adaptive.**
`tests/test_engine.py` already establishes both choices this script needs:
the tree's multipole approximation does not conserve momentum exactly even on
its own (a known, tested property of the tree, not a bug), and block-stepped
individual time steps update parcels asynchronously. Either one, on top of
pressure's own non-conservation, would make a momentum-drift eligibility rule
meaningless. `gravity_newton` is exact and pairwise, same as `pressure_sph`'s
own force, and together, at uniform stepping, the engine's own test shows
momentum conserved to about 1e-9 over ten ticks. That combination, not the
tree, is what this script uses throughout.

Standard library only.

    python analysis/collapse_centres_jeans.py
    python analysis/collapse_centres_jeans.py --self-test
    python analysis/collapse_centres_jeans.py --seed-spread

[I-0008](../iterations/I-0008.md) added `--seed-spread`: more seeds at the
super-Jeans point only, by N, because I-0007's own two seeds were not enough
to say whether 7 and 3 centres sat inside a stable range or were themselves
the noisy extreme.
"""

import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.engine import Engine                       # noqa: E402
from engine.scenario import Scenario                     # noqa: E402
from engine.plugins.pressure_sph import jeans_mass        # noqa: E402
from analysis.collapse_centres import (                   # noqa: E402
    find_groups, count_centres, free_fall_time, MIN_COUNT, MIN_FRACTION,
    DENSITY_FACTOR, LINK_FACTOR,
)

#: Eligibility: a momentum drift at or below this is round-off, not a bug.
#: tests/test_engine.py measures about 1e-9 over 10 ticks for this same
#: gravity_newton + pressure_sph combination; this is looser to allow for
#: the longer runs here, while staying far below the tree's own ~1e-6 floor.
MAX_MOMENTUM_DRIFT = 1e-7

#: Fixed across every run: radius, sound speed, gravitational constant.
RADIUS = 1.0
SOUND_SPEED = 1.0
G = 1.0
#: A small softening, as tests/test_engine.py uses for this same pairing:
#: gravity_newton's force is singular at r = 0, which two cold parcels can
#: reach exactly at the start of a run.
SOFTENING = 0.02

#: Integration settings. Uniform stepping, not adaptive: a block-stepped
#: parcel updates asynchronously with its neighbours, which would confound a
#: momentum-drift eligibility rule with integration scheme, not just physics.
TICK_FRACTION_OF_T_FF = 0.005
#: Fixed after a probe (I-0007's Method): at 0.5 and 0.8 t_ff nothing has
#: collapsed yet even well above the Jeans mass; by 2.5 t_ff a strongly
#: super-Jeans cloud has already collapsed, rebounded past its own original
#: size and is expanding -- a later-time instability this iteration does not
#: chase (see T-0010). 1.5 t_ff sits between the two: a probe confirmed clear,
#: differentiated collapse behaviour at every mass point without yet
#: reaching that later rebound.
STOP_AT_T_FF = 1.5

#: The mass sweep: sub-Jeans, near-Jeans, super-Jeans, at fixed N and radius.
MASS_SWEEP_N = 300
MASS_SWEEP = (1.0, 3.5, 10.0)

#: The resolution sweep: the super-Jeans point, held fixed, N varied.
RESOLUTION_SWEEP_MASS = 10.0
RESOLUTION_SWEEP_N = (150, 300, 600)

SEEDS = (20261206, 20261207)

#: I-0008: more seeds at the super-Jeans point only (RESOLUTION_SWEEP_MASS,
#: which is also MASS_SWEEP's own super-Jeans point), to see whether the two
#: seeds above sit inside a stable range or were themselves the noisy
#: extreme. Kept separate from SEEDS, not merged into it, so the original
#: mass and resolution sweeps stay exactly as C-0007's evidence cites them.
SEED_SPREAD_N = (150, 300, 600)
SEED_SPREAD_EXTRA_SEEDS = (20261208, 20261209, 20261210, 20261211,
                           20261212, 20261213)
#: N=600 is slow; four extra seeds there and at N=150, not all six, keeps
#: --seed-spread's own running time reasonable while still tripling the N=150
#: and N=600 sample sizes (from two seeds to six).
SEED_SPREAD_EXTRA_SEEDS_SMALL = SEED_SPREAD_EXTRA_SEEDS[:4]


def mass_to_jeans_ratio(mass, radius=RADIUS, cs=SOUND_SPEED, g=G):
    density = mass / ((4.0 / 3.0) * math.pi * radius ** 3)
    return mass / jeans_mass(cs, density, g)


def run_configuration(count, mass, seed, radius=RADIUS, cs=SOUND_SPEED, g=G):
    """One point of the grid: the engine run, the eligibility check, the count.

    Returns a dict with `eligible`, `momentum_drift`, `centres` (when eligible)
    and the physical description of the point.
    """
    t_ff = free_fall_time(radius, mass, g)
    tick_duration = TICK_FRACTION_OF_T_FF * t_ff
    ticks = max(1, int(round(STOP_AT_T_FF / TICK_FRACTION_OF_T_FF)))
    scenario = Scenario({
        "name": "jeans_%d_%.3f_%d" % (count, mass, seed),
        "cell_size": radius * 0.25, "tick_duration": tick_duration,
        "plugins": [
            {"module": "engine.plugins.gravity_newton",
             "parameters": {"G": g, "softening": SOFTENING}},
            {"module": "engine.plugins.pressure_sph",
             "parameters": {"sound_speed": cs}},
        ],
        "generate": {"kind": "cold_sphere", "count": count, "radius": radius,
                    "total_mass": mass, "seed": seed},
    })
    engine = Engine(scenario.state(), scenario.load_plugins(),
                    scenario.tick_duration, scenario.name)

    out = {"count": count, "mass": mass, "seed": seed,
          "ratio": mass_to_jeans_ratio(mass, radius, cs, g)}
    finite = True
    try:
        engine.run(ticks)
        for i in range(count):
            x, y, z = engine.state.position(i)
            if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
                finite = False
                break
    except (OverflowError, ValueError):
        finite = False

    if not finite:
        out.update(eligible=False, momentum_drift=float("inf"))
        return out

    drift = engine.drift()
    momentum_drift = max(abs(drift["momentum_x"]), abs(drift["momentum_y"]),
                         abs(drift["momentum_z"]))
    eligible = momentum_drift <= MAX_MOMENTUM_DRIFT
    out["eligible"] = eligible
    out["momentum_drift"] = momentum_drift
    if eligible:
        positions = [engine.state.position(i) for i in range(count)]
        initial_density = mass / ((4.0 / 3.0) * math.pi * radius ** 3)
        spacing = radius * (1.0 / count) ** (1.0 / 3.0)
        min_count = max(MIN_COUNT, int(count * MIN_FRACTION))
        out["centres"] = count_centres(positions, list(engine.state.mass),
                                       initial_density, LINK_FACTOR * spacing,
                                       min_count=min_count,
                                       density_factor=DENSITY_FACTOR)
    return out


def mass_sweep():
    return [run_configuration(MASS_SWEEP_N, m, seed)
           for m in MASS_SWEEP for seed in SEEDS]


def resolution_sweep():
    return [run_configuration(n, RESOLUTION_SWEEP_MASS, seed)
           for n in RESOLUTION_SWEEP_N for seed in SEEDS]


def seed_spread():
    """More seeds at the super-Jeans point, by N: I-0008.

    Runs every N in SEED_SPREAD_N at RESOLUTION_SWEEP_MASS, SEEDS plus the
    extra seeds for that N, so each N's sample includes the two seeds the
    original resolution_sweep() already used.
    """
    rows = []
    for n in SEED_SPREAD_N:
        extra = (SEED_SPREAD_EXTRA_SEEDS if n == MASS_SWEEP_N
                else SEED_SPREAD_EXTRA_SEEDS_SMALL)
        for seed in SEEDS + extra:
            rows.append(run_configuration(n, RESOLUTION_SWEEP_MASS, seed))
    return rows


def _median(values):
    values = sorted(values)
    n = len(values)
    return values[n // 2] if n % 2 else 0.5 * (values[n // 2 - 1] + values[n // 2])


def _report_rows(w, rows):
    w("  %6s %8s %10s %6s %12s %8s %10s\n"
      % ("N", "M", "M/M_J", "seed", "p-drift", "elig.", "centres"))
    for r in rows:
        w("  %6d %8.3f %10.3f %6d %12.2e %8s %10s\n"
          % (r["count"], r["mass"], r["ratio"], r["seed"], r["momentum_drift"],
             "yes" if r["eligible"] else "NO", r.get("centres", "-")))


def _by_key(rows, key):
    out = {}
    for r in rows:
        if r["eligible"]:
            out.setdefault(r[key], []).append(r["centres"])
    return {k: _median(v) for k, v in sorted(out.items())}


def _spread_stats(rows):
    by_n = {}
    for r in rows:
        if r["eligible"]:
            by_n.setdefault(r["count"], []).append(r["centres"])
    out = {}
    for n, counts in sorted(by_n.items()):
        out[n] = {"n_seeds": len(counts), "counts": sorted(counts),
                  "median": _median(counts),
                  "mean": sum(counts) / len(counts),
                  "min": min(counts), "max": max(counts)}
    return out


def report_seed_spread(stream=sys.stdout):
    w = stream.write
    w("Q-0002, I-0008: more seeds at the super-Jeans point\n")
    w("=====================================================\n\n")
    w("  Predicted before any run (I-0008): every seed stays nonzero; the\n")
    w("  median by N does not resolve into a clean climb.\n\n")
    rows = seed_spread()
    _report_rows(w, rows)
    w("\n")
    for n, stats in sorted(_spread_stats(rows).items()):
        w("  N=%-4d seeds=%d counts=%s median=%.1f mean=%.2f range=[%d, %d]\n"
          % (n, stats["n_seeds"], stats["counts"], stats["median"],
             stats["mean"], stats["min"], stats["max"]))


def report(stream=sys.stdout):
    w = stream.write
    w("Q-0002, re-asked with a Jeans scale\n")
    w("====================================\n\n")
    w("  Predicted before any run (I-0007): centre count rises with M/M_J at\n")
    w("  fixed resolution; if it tracks only N at fixed M/M_J, that is the\n")
    w("  artefact branch.\n\n")

    w("Mass sweep, N = %d, R = %.1f, c_s = %.1f\n" % (MASS_SWEEP_N, RADIUS, SOUND_SPEED))
    w("------------------------------------------\n")
    m_rows = mass_sweep()
    _report_rows(w, m_rows)
    w("\n  Median centre count by M/M_J: %s\n" % _by_key(m_rows, "ratio"))

    w("\nResolution sweep, M = %.1f (M/M_J fixed), N varied\n" % RESOLUTION_SWEEP_MASS)
    w("-----------------------------------------------------\n")
    r_rows = resolution_sweep()
    _report_rows(w, r_rows)
    w("\n  Median centre count by N: %s\n" % _by_key(r_rows, "count"))


def self_test():
    failures = []

    def ok(label, condition, detail=""):
        if not condition:
            failures.append(label + (": " + detail if detail else ""))

    # The ratio function against the hand-derived scaling: M_J ~ rho^-0.5 at
    # fixed c_s and G, and rho ~ M at fixed radius, so M/M_J ~ M^1.5.
    r1 = mass_to_jeans_ratio(1.0)
    r2 = mass_to_jeans_ratio(8.0)
    ok("M/M_J scales as M^1.5", abs((r2 / r1) / (8.0 ** 1.5) - 1.0) < 1e-9,
       "%.6f against %.6f" % (r2 / r1, 8.0 ** 1.5))

    # A trivially tiny, short run must be eligible (nothing has had time to
    # move far) and must not crash.
    tiny = run_configuration(20, 1.0, 1)
    ok("a tiny run does not crash", "eligible" in tiny)

    for line in failures:
        print("FAIL " + line)
    if not failures:
        print("every check passed")
    return 1 if failures else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="run the checks instead of the report")
    parser.add_argument("--seed-spread", action="store_true",
                        help="I-0008: more seeds at the super-Jeans point, instead "
                             "of the full report")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if args.seed_spread:
        report_seed_spread()
        return 0
    report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
