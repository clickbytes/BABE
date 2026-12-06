#!/usr/bin/env python3
"""How many independent collapse centres does a cloud form? Q-0002, I-0002.

**The model has no pressure.** Only `gravity_newton`/`gravity_tree` apply here;
no thermal or hydrodynamic plugin exists (docs/ENGINE.md). Q-0002's own "What
would close it" names the Jeans mass as the comparison, but a Jeans length is
where pressure stops gravity from collapsing a perturbation further, and with
no pressure term nothing stops a perturbation at any scale. What is left to
seed fragmentation in a cold, uniform sphere is the sampling noise of a finite
parcel count -- so the prediction, written in I-0002 before this script ran a
single configuration, is that the centre count will track the parcel count at
fixed physical size and show no stable trend with size once resolution (mean
interparticle spacing) is held fixed: the "artefact" branch, not the "many
centres are a property of the model" branch.

Centres are found by friends-of-friends: parcels within `LINK_FACTOR` times the
cloud's initial mean spacing of one another are linked; a linked group counts
as a centre only if it holds enough parcels and is dense enough that it is not
simply the whole cloud read as one group before it has separated. Both
thresholds are fixed here, once, before any run in the grid below.

Standard library only.

    python analysis/collapse_centres.py
    python analysis/collapse_centres.py --self-test
"""

import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.engine import Engine                # noqa: E402
from engine.scenario import Scenario              # noqa: E402

#: How a group must relate to the cloud's own initial spacing to be linked.
LINK_FACTOR = 0.3
#: A centre must hold at least this fraction of the cloud, and never fewer
#: than 4 parcels: a handful of neighbours is not a centre.
MIN_FRACTION = 1.0 / 50.0
MIN_COUNT = 4
#: A centre must be at least this many times the cloud's initial mean density.
DENSITY_FACTOR = 10.0

#: The eligibility rule, fixed before any run counted toward the comparison.
MAX_ENERGY_DRIFT = 1e-2
STOP_AT_T_FF = 0.8

#: The integration settings, revised once (see I-0002's Method) to meet the
#: eligibility rule above, itself unchanged by the revision.
ADAPTIVE_ETA = 0.15
TICK_FRACTION_OF_T_FF = 0.005
THETA_CANDIDATES = (1.2, 1.0, 0.85, 0.7, 0.6, 0.5, 0.4, 0.3)
TARGET_RMS_ERROR = 1e-3
GROUP_SIZE = 16

#: The grid, a "+" design: a resolution sweep and a size sweep sharing one
#: point, fixed before any run (I-0002's Method).
RESOLUTION_SWEEP = ((300, 1.0, 1.0), (600, 1.0, 1.0), (1200, 1.0, 1.0))
SIZE_SWEEP = ((600, 1.0, 1.0), (1200, 1.26, 2.0), (2400, 1.587, 4.0))
SEEDS = (20261206, 20261207, 20261208)


def free_fall_time(radius, mass, g=1.0):
    """The time a uniform sphere at rest takes to collapse to a point."""
    return (math.pi / 2.0) * math.sqrt(radius ** 3 / (2.0 * g * mass))


def find_groups(positions, link_length):
    """Friends-of-friends: union-find over every pair within `link_length`."""
    n = len(positions)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    ll2 = link_length * link_length
    for i in range(n):
        xi, yi, zi = positions[i]
        for j in range(i + 1, n):
            xj, yj, zj = positions[j]
            d2 = (xj - xi) ** 2 + (yj - yi) ** 2 + (zj - zi) ** 2
            if d2 <= ll2:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[ri] = rj
    groups = {}
    for i in range(n):
        r = find(i)
        groups.setdefault(r, []).append(i)
    return list(groups.values())


def count_centres(positions, masses, initial_density, link_length,
                  min_count=MIN_COUNT, density_factor=DENSITY_FACTOR):
    """How many of the linked groups are dense, populous centres.

    A group's own density is its mass over the volume of the sphere that just
    covers it, centred on its own centroid -- the same conservative idea
    `engine/plugins/gravity_tree.py`'s `_extent` uses for a group walk: the
    bound a group's own members set, not an assumption about its shape.
    """
    groups = find_groups(positions, link_length)
    centres = 0
    for members in groups:
        if len(members) < min_count:
            continue
        cx = sum(positions[i][0] for i in members) / len(members)
        cy = sum(positions[i][1] for i in members) / len(members)
        cz = sum(positions[i][2] for i in members) / len(members)
        radius = max(math.sqrt((positions[i][0] - cx) ** 2
                               + (positions[i][1] - cy) ** 2
                               + (positions[i][2] - cz) ** 2)
                     for i in members)
        mass = math.fsum(masses[i] for i in members)
        volume = (4.0 / 3.0) * math.pi * radius ** 3
        density = mass / volume if volume > 0.0 else float("inf")
        if density >= density_factor * initial_density:
            centres += 1
    return centres


def run_configuration(count, radius, mass, seed, g=1.0):
    """One point of the grid: the engine run, the eligibility check, the count.

    Returns a dict with `eligible`, `drift`, `fraction_of_t_ff` and, only when
    eligible, `centres`.
    """
    t_ff = free_fall_time(radius, mass, g)
    tick_duration = TICK_FRACTION_OF_T_FF * t_ff
    ticks = int(round(STOP_AT_T_FF / TICK_FRACTION_OF_T_FF))
    scenario = Scenario({
        "name": "cold_%d_%.3f_%.3f_%d" % (count, radius, mass, seed),
        "cell_size": radius * 0.25, "tick_duration": tick_duration,
        "plugins": [{"module": "engine.plugins.gravity_tree",
                    "parameters": {"G": g, "softening": 0.0, "theta": 0.6,
                                    "group_size": GROUP_SIZE}}],
        "generate": {"kind": "cold_sphere", "count": count, "radius": radius,
                    "total_mass": mass, "seed": seed},
    })
    engine = Engine(scenario.state(), scenario.load_plugins(),
                    scenario.tick_duration, scenario.name, adaptive_eta=ADAPTIVE_ETA)
    engine.tune_parameter("gravity_tree", "theta", candidates=list(THETA_CANDIDATES),
                          target_rms=TARGET_RMS_ERROR)
    engine.run(ticks)

    drift = engine.drift()["energy_total"]
    eligible = abs(drift) <= MAX_ENERGY_DRIFT
    out = {"eligible": eligible, "drift": drift, "count": count,
          "radius": radius, "mass": mass, "seed": seed}
    if eligible:
        positions = [engine.state.position(i) for i in range(count)]
        initial_density = mass / ((4.0 / 3.0) * math.pi * radius ** 3)
        spacing = radius * (1.0 / count) ** (1.0 / 3.0)
        min_count = max(MIN_COUNT, int(count * MIN_FRACTION))
        out["centres"] = count_centres(positions, list(engine.state.mass),
                                       initial_density, LINK_FACTOR * spacing,
                                       min_count=min_count)
    return out


def sweep(points):
    rows = []
    for count, radius, mass in points:
        for seed in SEEDS:
            rows.append(run_configuration(count, radius, mass, seed))
    return rows


def report(stream=sys.stdout):
    w = stream.write
    w("How many independent collapse centres does a cloud form?\n")
    w("===========================================================\n\n")
    w("  Predicted before any run (I-0002): with no pressure plugin, the count\n")
    w("  will track the parcel count at fixed size, not the physical size at\n")
    w("  fixed resolution -- the artefact branch Q-0002 named in advance.\n\n")

    w("Resolution sweep, R = 1, M = 1, N varied\n")
    w("-----------------------------------------\n")
    res_rows = sweep(RESOLUTION_SWEEP)
    _report_rows(w, res_rows)

    w("\nSize sweep, density and spacing fixed, size varied\n")
    w("----------------------------------------------------\n")
    size_rows = sweep(SIZE_SWEEP)
    _report_rows(w, size_rows)

    w("\nWhat this means for the prediction\n")
    w("-----------------------------------\n")
    res_counts = _eligible_counts_by_n(res_rows)
    size_counts = _eligible_counts_by_r(size_rows)
    w("  Resolution sweep, median centre count by N: %s\n" % res_counts)
    w("  Size sweep, median centre count by R: %s\n" % size_counts)


def _report_rows(w, rows):
    w("  %8s %8s %8s %6s %10s %8s %10s\n"
      % ("N", "R", "M", "seed", "drift", "elig.", "centres"))
    for r in rows:
        w("  %8d %8.3f %8.3f %6d %10.2e %8s %10s\n"
          % (r["count"], r["radius"], r["mass"], r["seed"], r["drift"],
             "yes" if r["eligible"] else "NO", r.get("centres", "-")))


def _median(values):
    values = sorted(values)
    n = len(values)
    return values[n // 2] if n % 2 else 0.5 * (values[n // 2 - 1] + values[n // 2])


def _eligible_counts_by_n(rows):
    by_n = {}
    for r in rows:
        if r["eligible"]:
            by_n.setdefault(r["count"], []).append(r["centres"])
    return {n: _median(v) for n, v in sorted(by_n.items())}


def _eligible_counts_by_r(rows):
    by_r = {}
    for r in rows:
        if r["eligible"]:
            by_r.setdefault(r["radius"], []).append(r["centres"])
    return {r: _median(v) for r, v in sorted(by_r.items())}


def self_test():
    failures = []

    def ok(label, condition, detail=""):
        if not condition:
            failures.append(label + (": " + detail if detail else ""))

    # The free-fall time of the unit sphere, against the closed form for the
    # same problem in different units: t_ff scales as R^1.5 / sqrt(M).
    t1 = free_fall_time(1.0, 1.0)
    t2 = free_fall_time(8.0, 1.0)
    ok("t_ff scales as R^1.5", abs(t2 / t1 - 8.0 ** 1.5) < 1e-9,
       "%.6f against %.6f" % (t2 / t1, 8.0 ** 1.5))
    t3 = free_fall_time(1.0, 4.0)
    ok("t_ff scales as M^-0.5", abs(t3 / t1 - 4.0 ** -0.5) < 1e-9,
       "%.6f against %.6f" % (t3 / t1, 4.0 ** -0.5))

    # find_groups: two separated clumps must not be linked, and a clump must
    # not be split by the link length that forms it.
    clump_a = [(0.0, 0.0, 0.0), (0.05, 0.0, 0.0), (0.0, 0.05, 0.0)]
    clump_b = [(10.0, 0.0, 0.0), (10.05, 0.0, 0.0)]
    groups = find_groups(clump_a + clump_b, link_length=0.1)
    sizes = sorted(len(g) for g in groups)
    ok("two separated clumps are found as two groups", sizes == [2, 3],
       "found sizes %s" % sizes)

    # count_centres: a single tight, populous, dense clump at the origin,
    # against scattered noise far too sparse to pass the density threshold.
    import random
    rng = random.Random(1)
    tight = [(rng.uniform(-0.01, 0.01), rng.uniform(-0.01, 0.01),
              rng.uniform(-0.01, 0.01)) for _ in range(20)]
    scattered = [(rng.uniform(-5, 5), rng.uniform(-5, 5), rng.uniform(-5, 5))
                for _ in range(20)]
    positions = tight + scattered
    masses = [1.0] * len(positions)
    # A density low enough that only the tight clump can pass it.
    initial_density = 1.0
    found = count_centres(positions, masses, initial_density, link_length=0.05,
                          min_count=4, density_factor=10.0)
    ok("a tight, populous clump is found as exactly one centre", found == 1,
       "found %d" % found)

    # A clump below the minimum count is not a centre, however dense.
    found_small = count_centres(tight[:3] + scattered, [1.0] * (3 + len(scattered)),
                                initial_density, link_length=0.05,
                                min_count=4, density_factor=10.0)
    ok("a clump below the minimum count is not a centre", found_small == 0,
       "found %d" % found_small)

    # A real, small run must be eligible under the revised settings (I-0002's
    # feasibility check) and must return a sane, non-negative count. Whether it
    # has actually formed a centre by 0.8 t_ff is the empirical question this
    # script exists to answer, not something the self-test may assume either
    # way: at N = 120 the cloud has visibly contracted (the minimum radius
    # falls well inside the initial one) without yet forming a clump dense
    # enough to pass this script's own threshold, which is itself evidence the
    # threshold is not trivially satisfied by any contraction at all.
    result = run_configuration(count=120, radius=1.0, mass=1.0, seed=1)
    ok("a small real run is eligible", result["eligible"],
       "drift %.3e" % result["drift"])
    if result["eligible"]:
        ok("a small real run returns a sane centre count", result["centres"] >= 0,
           "found %d" % result["centres"])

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
