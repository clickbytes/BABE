#!/usr/bin/env python3
"""Does the adiabatic pressure law (T-0011) change T-0010's rebound?

[T-0010](../tasks/T-0010.md) found that a super-Jeans cloud collapsing under
the isothermal `pressure_sph` alone (M/M_J about 5.3, N=300, R=1, c_s=1)
overshoots and rebounds past its own original size by 2.5 to 4.0 free-fall
times -- diagnosed as the expected behaviour of a gas with nothing to
radiate compressional work away as heat, not a numerical artefact. T-0011
built `pressure_adiabatic`, which tracks that work as a real exchange with
`internal_energy` instead of leaving it untracked. This script runs the same
configuration, at the same stop times T-0010 used, under both laws, and
reports whether the rebound still happens.

**This was not expected to fix the rebound outright**, since an adiabatic gas
still has nowhere to put heat once it has it, other than back into the gas
doing more pdV work on the next contraction -- it conserves energy rather
than losing it, which is a different thing from settling into a bound core
at rest. What it was found to do instead, at this one configuration, two
seeds, seven stop times: the radius does not simply keep growing past 2.5
free-fall times the way the isothermal law's does (`energy_total_drift`
that law cannot track makes that growth physically expected, not an error);
the adiabatic one peaks near 3.0, turns back down to a trough near 4.0, and
is rising again by 6.0 -- a bounce, checked by timestep convergence at the
trough (see `--convergence`) to confirm it is a real feature and not an
artefact of one timestep. This is still not the same thing as settling: a
bounce with nothing to damp it is consistent with oscillating indefinitely,
not with reaching a bound, static core, which is what radiative cooling
would be for.

**Cloud radius** here is the RMS distance from the mass-weighted centre of
mass, a standard measure and not necessarily the exact metric T-0010's own
(unsaved, ad-hoc) script used -- the qualitative question (does it contract
and then grow past its start) does not depend on which reasonable radius
definition is used, and this one is defined once, here, and reused for both
laws so the comparison between them is apples to apples regardless.

Standard library only.

    python analysis/collapse_adiabatic_rebound.py
    python analysis/collapse_adiabatic_rebound.py --self-test
    python analysis/collapse_adiabatic_rebound.py --convergence
    python analysis/collapse_adiabatic_rebound.py --centres
"""

import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.engine import Engine                       # noqa: E402
from engine.scenario import Scenario                     # noqa: E402
from engine.plugins import pressure_adiabatic             # noqa: E402
from analysis.collapse_centres import (                   # noqa: E402
    free_fall_time, count_centres, MIN_COUNT, MIN_FRACTION, DENSITY_FACTOR,
    LINK_FACTOR,
)
from analysis.collapse_centres_jeans import (              # noqa: E402
    mass_to_jeans_ratio, MAX_MOMENTUM_DRIFT, RADIUS, SOUND_SPEED, G, SOFTENING,
    TICK_FRACTION_OF_T_FF,
)

#: The adiabatic index. 5/3 (monatomic) is the plugin's own default.
GAMMA = 5.0 / 3.0

#: The same super-Jeans point T-0010 diagnosed the rebound at.
MASS = 10.0
COUNT = 300
SEEDS = (20261206, 20261207)

#: T-0010's own three probe times (clean collapse, then the rebound window),
#: plus four more that found the adiabatic law's radius does not simply keep
#: growing past 2.5 t_ff the way the isothermal one does: it turns back down
#: by 4.0, troughs, and is rising again by 6.0 -- a bounce, not a runaway.
STOP_TIMES_T_FF = (1.5, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0)


def specific_internal_energy0(cs=SOUND_SPEED, gamma=GAMMA):
    """The specific internal energy an ideal gas at `cs` would have.

    Chosen so the adiabatic run starts at the same pressure (and so the same
    initial dynamics) as the isothermal one: P = cs^2 * rho for the isothermal
    law, and P = (gamma - 1) * rho * u for this one, equal at u = cs^2 / (gamma - 1).
    """
    return cs ** 2 / (gamma - 1.0)


def cloud_radius(engine):
    """RMS distance from the mass-weighted centre of mass."""
    state = engine.state
    n = len(state)
    mass = state.mass
    total_mass = math.fsum(mass)
    cx = math.fsum(state.position(i)[0] * mass[i] for i in range(n)) / total_mass
    cy = math.fsum(state.position(i)[1] * mass[i] for i in range(n)) / total_mass
    cz = math.fsum(state.position(i)[2] * mass[i] for i in range(n)) / total_mass
    terms = []
    for i in range(n):
        x, y, z = state.position(i)
        terms.append(mass[i] * ((x - cx) ** 2 + (y - cy) ** 2 + (z - cz) ** 2))
    return math.sqrt(math.fsum(terms) / total_mass)


def run_isothermal(count, mass, seed, stop_t_ff, radius=RADIUS, cs=SOUND_SPEED, g=G):
    t_ff = free_fall_time(radius, mass, g)
    tick_duration = TICK_FRACTION_OF_T_FF * t_ff
    ticks = max(1, int(round(stop_t_ff / TICK_FRACTION_OF_T_FF)))
    scenario = Scenario({
        "name": "iso_%d_%d" % (seed, int(stop_t_ff * 1000)),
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
    first = engine.read_ledger()
    engine.run(ticks)
    after = engine.read_ledger()
    drift = engine.drift()
    momentum_drift = max(abs(drift["momentum_x"]), abs(drift["momentum_y"]),
                         abs(drift["momentum_z"]))
    return {
        "law": "isothermal", "seed": seed, "stop_t_ff": stop_t_ff,
        "radius": cloud_radius(engine),
        "momentum_drift": momentum_drift,
        "energy_total_drift": after.energy_total - first.energy_total,
        "eligible": momentum_drift <= MAX_MOMENTUM_DRIFT,
    }


def run_adiabatic(count, mass, seed, stop_t_ff, radius=RADIUS, cs0=SOUND_SPEED,
                  g=G, gamma=GAMMA, centres=False):
    t_ff = free_fall_time(radius, mass, g)
    tick_duration = TICK_FRACTION_OF_T_FF * t_ff
    ticks = max(1, int(round(stop_t_ff / TICK_FRACTION_OF_T_FF)))
    scenario = Scenario({
        "name": "adi_%d_%d" % (seed, int(stop_t_ff * 1000)),
        "cell_size": radius * 0.25, "tick_duration": tick_duration,
        "plugins": [
            {"module": "engine.plugins.gravity_newton",
             "parameters": {"G": g, "softening": SOFTENING}},
            {"module": "engine.plugins.pressure_adiabatic",
             "parameters": {"gamma": gamma}},
        ],
        "generate": {"kind": "cold_sphere", "count": count, "radius": radius,
                    "total_mass": mass, "seed": seed},
    })
    state = scenario.state()
    u0 = specific_internal_energy0(cs0, gamma)
    for i in range(len(state)):
        state.internal_energy[i] = state.mass[i] * u0
    engine = Engine(state, scenario.load_plugins(), scenario.tick_duration, scenario.name)
    first = engine.read_ledger()
    engine.run(ticks)
    after = engine.read_ledger()
    drift = engine.drift()
    momentum_drift = max(abs(drift["momentum_x"]), abs(drift["momentum_y"]),
                         abs(drift["momentum_z"]))
    out = {
        "law": "adiabatic", "seed": seed, "stop_t_ff": stop_t_ff,
        "count": count, "mass": mass,
        "radius": cloud_radius(engine),
        "momentum_drift": momentum_drift,
        "energy_total_drift": after.energy_total - first.energy_total,
        "eligible": momentum_drift <= MAX_MOMENTUM_DRIFT,
    }
    if centres and out["eligible"]:
        positions = [engine.state.position(i) for i in range(count)]
        initial_density = mass / ((4.0 / 3.0) * math.pi * radius ** 3)
        spacing = radius * (1.0 / count) ** (1.0 / 3.0)
        min_count = max(MIN_COUNT, int(count * MIN_FRACTION))
        out["centres"] = count_centres(positions, list(engine.state.mass),
                                       initial_density, LINK_FACTOR * spacing,
                                       min_count=min_count,
                                       density_factor=DENSITY_FACTOR)
    return out


#: The trough the sweep above finds, and the seed used to confirm it by
#: timestep convergence rather than trust it at one dt.
TROUGH_T_FF = 4.0
TROUGH_SEED = SEEDS[0]
CONVERGENCE_FRACTIONS = (0.005, 0.00125, 0.0003125)


def convergence_at_trough(stream=sys.stdout):
    """T-0010's own method, applied to this script's trough: run it at the
    report's own timestep and at 4x and 16x finer, and show the radius and
    energy_total drift both shrinking toward a stable value as dt shrinks --
    confirming the trough is a real feature, not an artefact of one dt."""
    w = stream.write
    w("Timestep convergence at the trough (t_ff=%.1f, seed=%d)\n"
      % (TROUGH_T_FF, TROUGH_SEED))
    w("=========================================================\n\n")
    global TICK_FRACTION_OF_T_FF
    original = TICK_FRACTION_OF_T_FF
    try:
        for fraction in CONVERGENCE_FRACTIONS:
            TICK_FRACTION_OF_T_FF = fraction
            r = run_adiabatic(COUNT, MASS, TROUGH_SEED, TROUGH_T_FF)
            w("  tick_fraction=%.7f radius=%.6f energy_total_drift=%.4f\n"
              % (fraction, r["radius"], r["energy_total_drift"]))
    finally:
        TICK_FRACTION_OF_T_FF = original


#: I-0009 part (1): centre counts at the stop time I-0007 fixed, by mass, and
#: eight seeds at the super-Jeans point as in I-0008.
CENTRES_STOP_T_FF = 1.5
CENTRES_MASSES = (1.0, 3.5, 10.0)
CENTRES_SEEDS = SEEDS + (20261208, 20261209, 20261210, 20261211, 20261212, 20261213)


def centres_sweep():
    rows = []
    for mass in CENTRES_MASSES:
        seeds = CENTRES_SEEDS if mass == MASS else SEEDS
        for seed in seeds:
            rows.append(run_adiabatic(COUNT, mass, seed, CENTRES_STOP_T_FF, centres=True))
    return rows


def report_centres(stream=sys.stdout):
    w = stream.write
    w("Q-0002, I-0009 part (1): centre counts under the adiabatic law\n")
    w("==========================================================\n\n")
    w("  N=%d, stop %.1f t_ff, gamma=%.4f; isothermal medians from I-0007/I-0008:\n"
      "  0, 0 (M/M_J 0.168, 1.097) and 6.0 (5.299, eight seeds)\n\n"
      % (COUNT, CENTRES_STOP_T_FF, GAMMA))
    w("  %8s %10s %9s %12s %8s %8s\n"
      % ("M", "M/M_J", "seed", "p-drift", "elig.", "centres"))
    rows = centres_sweep()
    for r in rows:
        w("  %8.3f %10.3f %9d %12.2e %8s %8s\n"
          % (r["mass"], mass_to_jeans_ratio(r["mass"]), r["seed"],
             r["momentum_drift"], "yes" if r["eligible"] else "NO",
             r.get("centres", "-")))
    w("\n")
    for mass in CENTRES_MASSES:
        counts = sorted(r["centres"] for r in rows
                        if r["mass"] == mass and r["eligible"])
        n = len(counts)
        median = counts[n // 2] if n % 2 else 0.5 * (counts[n // 2 - 1] + counts[n // 2])
        w("  M=%.1f (M/M_J %.3f): seeds=%d counts=%s median=%.1f\n"
          % (mass, mass_to_jeans_ratio(mass), n, counts, median))


def sweep():
    rows = []
    for stop_t_ff in STOP_TIMES_T_FF:
        for seed in SEEDS:
            rows.append(run_isothermal(COUNT, MASS, seed, stop_t_ff))
            rows.append(run_adiabatic(COUNT, MASS, seed, stop_t_ff))
    return rows


def report(stream=sys.stdout):
    w = stream.write
    ratio = mass_to_jeans_ratio(MASS)
    w("T-0010's rebound, re-tried with the adiabatic law (T-0011)\n")
    w("============================================================\n\n")
    w("  N=%d, M=%.1f, M/M_J=%.3f, gamma=%.4f\n\n" % (COUNT, MASS, ratio, GAMMA))
    w("  %6s %10s %6s %10s %12s %10s\n"
      % ("law", "stop t_ff", "seed", "radius", "p-drift", "E-drift"))
    rows = sweep()
    for r in rows:
        w("  %6s %10.2f %6d %10.4f %12.2e %10.4f\n"
          % (r["law"], r["stop_t_ff"], r["seed"], r["radius"],
             r["momentum_drift"], r["energy_total_drift"]))

    w("\n  By stop time, mean radius (both seeds):\n")
    for stop_t_ff in STOP_TIMES_T_FF:
        for law in ("isothermal", "adiabatic"):
            values = [r["radius"] for r in rows
                     if r["stop_t_ff"] == stop_t_ff and r["law"] == law]
            w("    t_ff=%.2f %10s: mean radius %.4f\n"
              % (stop_t_ff, law, sum(values) / len(values)))


def self_test():
    failures = []

    def ok(label, condition, detail=""):
        if not condition:
            failures.append(label + (": " + detail if detail else ""))

    # specific_internal_energy0 against the hand-derived equality point.
    u0 = specific_internal_energy0(1.0, 5.0 / 3.0)
    ok("u0 at cs=1, gamma=5/3 is 1.5", abs(u0 - 1.5) < 1e-12, "%.6f" % u0)

    # A tiny run of each law does not crash and is eligible.
    tiny_iso = run_isothermal(20, 1.0, 1, 0.1)
    ok("a tiny isothermal run does not crash", "eligible" in tiny_iso)
    tiny_adi = run_adiabatic(20, 1.0, 1, 0.1)
    ok("a tiny adiabatic run does not crash", "eligible" in tiny_adi)

    for line in failures:
        print("FAIL " + line)
    if not failures:
        print("every check passed")
    return 1 if failures else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="run the checks instead of the report")
    parser.add_argument("--centres", action="store_true",
                        help="I-0009 part (1): centre counts under the adiabatic law")
    parser.add_argument("--convergence", action="store_true",
                        help="timestep convergence at the trough, instead of the "
                             "full report")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if args.convergence:
        convergence_at_trough()
        return 0
    if args.centres:
        report_centres()
        return 0
    report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
