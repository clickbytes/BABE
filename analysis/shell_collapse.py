#!/usr/bin/env python3
"""I-0013 / Q-0008: a spherical-shell (1D) model of a cold uniform collapse,
against the exact solution and against the 3D cloud.

Every shell of a uniform sphere has the same r0^3 / (enclosed mass), so all
fall together: r(t) = r0 cos^2(a), t / t_ff = (2/pi)(a + sin a cos a).

The observable is the radius enclosing a mass fraction f about the
mass-weighted centre. 1D: equal-mass shells at the quantile radii, each pulled
by the mass inside it (half its own shell included), softened, leapfrog, shells
re-sorted by radius every step. 3D: `cold_sphere` under `gravity_newton`.

Standard library only.

    python analysis/shell_collapse.py --count 150
    python analysis/shell_collapse.py --self-test
"""

import argparse
import math
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.engine import Engine                       # noqa: E402
from engine.scenario import Scenario                     # noqa: E402
from analysis.collapse_centres import free_fall_time      # noqa: E402

G = 1.0
RADIUS = 1.0
MASS = 10.0
SOFTENING = 0.02
TICK = 0.005                      # fraction of t_ff
MAX_MOMENTUM_DRIFT = 1e-7
MAX_ENERGY_DRIFT = 1e-2
FRACTIONS = (0.1, 0.5, 0.9)
TIMES = (0.2, 0.4, 0.6, 0.8, 0.9, 0.95)   # in t_ff
SHELLS = 400
SEEDS = {150: tuple(range(20261206, 20261214)),
         300: tuple(range(20261206, 20261214)),
         600: tuple(range(20261206, 20261210))}


def enclosing_radius(sorted_r, f):
    """The radius of the parcel that completes mass fraction f (equal masses)."""
    return sorted_r[max(0, math.ceil(f * len(sorted_r)) - 1)]


def analytic_scale(t_over_tff):
    """r / r0 for every shell of the uniform sphere at t / t_ff."""
    if t_over_tff <= 0:
        return 1.0
    if t_over_tff >= 1:
        return 0.0
    lo, hi = 0.0, math.pi / 2
    for _ in range(80):
        a = 0.5 * (lo + hi)
        if (2 / math.pi) * (a + math.sin(a) * math.cos(a)) < t_over_tff:
            lo = a
        else:
            hi = a
    return math.cos(0.5 * (lo + hi)) ** 2


def analytic_radius(f, t_over_tff, radius=RADIUS):
    return radius * f ** (1.0 / 3.0) * analytic_scale(t_over_tff)


def shell_run(n=SHELLS, mass=MASS, radius=RADIUS, g=G, eps=SOFTENING, times=TIMES):
    """Radii at each time, plus the energy drift and whether order was kept."""
    t_ff = free_fall_time(radius, mass, g)
    dt = TICK * t_ff
    m = mass / n
    r = [radius * ((i + 0.5) / n) ** (1.0 / 3.0) for i in range(n)]
    v = [0.0] * n

    def accel(r):
        order = sorted(range(n), key=r.__getitem__)
        a = [0.0] * n
        for rank, i in enumerate(order):
            a[i] = -g * (rank + 0.5) * m / (r[i] ** 2 + eps ** 2)
        return a

    def energy(r, v):
        order = sorted(range(n), key=r.__getitem__)
        k = 0.5 * m * math.fsum(x * x for x in v)
        w = -g * m * m * math.fsum(rank / math.sqrt(r[i] ** 2 + eps ** 2)
                                   for rank, i in enumerate(order))
        return k + w

    e0 = energy(r, v)
    w0 = abs(e0)
    a = accel(r)
    out, worst, tick = {}, 0.0, 0
    for stop in times:
        target = int(round(stop / TICK))
        while tick < target:
            v = [v[i] + 0.5 * dt * a[i] for i in range(n)]
            r = [abs(r[i] + dt * v[i]) for i in range(n)]
            a = accel(r)
            v = [v[i] + 0.5 * dt * a[i] for i in range(n)]
            tick += 1
        worst = max(worst, abs(energy(r, v) - e0) / w0)
        rs = sorted(r)
        out[stop] = {f: enclosing_radius(rs, f) for f in FRACTIONS}
    return out, worst


def cloud_run(count, seed, mass=MASS, radius=RADIUS, g=G, eps=SOFTENING, times=TIMES):
    t_ff = free_fall_time(radius, mass, g)
    scenario = Scenario({
        "name": "shell_%d_%d" % (count, seed),
        "cell_size": radius * 0.25, "tick_duration": TICK * t_ff,
        "plugins": [{"module": "engine.plugins.gravity_newton",
                     "parameters": {"G": g, "softening": eps}}],
        "generate": {"kind": "cold_sphere", "count": count, "radius": radius,
                    "total_mass": mass, "seed": seed},
    })
    engine = Engine(scenario.state(), scenario.load_plugins(),
                    scenario.tick_duration, scenario.name)
    out, tick, drift = {}, 0, 0.0
    for stop in times:
        target = int(round(stop / TICK))
        engine.run(target - tick)
        tick = target
        st = engine.state
        n = len(st)
        mt = math.fsum(st.mass)
        c = [math.fsum(st.position(i)[k] * st.mass[i] for i in range(n)) / mt
             for k in range(3)]
        rs = sorted(math.sqrt(sum((st.position(i)[k] - c[k]) ** 2 for k in range(3)))
                    for i in range(n))
        out[stop] = {f: enclosing_radius(rs, f) for f in FRACTIONS}
        d = engine.drift()
        drift = max(drift, abs(d["momentum_x"]), abs(d["momentum_y"]), abs(d["momentum_z"]))
    return out, drift


def report(count):
    shell, e_drift = shell_run()
    print("1D: %d shells, energy drift %.2e (limit %.0e)" % (SHELLS, e_drift, MAX_ENERGY_DRIFT))
    worst = 0.0
    for t in TIMES:
        for f in FRACTIONS:
            worst = max(worst, abs(shell[t][f] / analytic_radius(f, t) - 1.0))
        if t == 0.9:
            print("1D vs analytic, worst relative gap up to 0.9 t_ff: %.4f" % worst)
    runs, bad = [], 0
    for seed in SEEDS[count]:
        res, md = cloud_run(count, seed)
        if md > MAX_MOMENTUM_DRIFT:
            bad += 1
            print("seed %d ineligible: momentum drift %.2e" % (seed, md), flush=True)
            continue
        runs.append(res)
        print("seed %d done" % seed, flush=True)
    print("N=%d, %d eligible runs, %d dropped" % (count, len(runs), bad))
    print("%5s %4s %9s %9s %9s %9s %8s %s" % ("t", "f", "analytic", "1D", "3D mean", "3D sd", "(m-1D)/sd", "in band"))
    first_out = {f: None for f in FRACTIONS}
    for t in TIMES:
        for f in FRACTIONS:
            vals = [r[t][f] for r in runs]
            mean, sd = statistics.fmean(vals), statistics.stdev(vals)
            inside = abs(mean - shell[t][f]) <= sd
            if not inside and first_out[f] is None:
                first_out[f] = t
            print("%5.2f %4.1f %9.4f %9.4f %9.4f %9.4f %8.2f %s" % (
                t, f, analytic_radius(f, t), shell[t][f], mean, sd,
                (mean - shell[t][f]) / sd if sd else float("nan"), "yes" if inside else "NO"))
    print("first time outside one sd, by f:", first_out)


def self_test():
    assert abs(analytic_scale(0.0) - 1.0) < 1e-12 and analytic_scale(1.0) == 0.0
    assert 0.35 < analytic_scale(0.9) < 0.37 and 0.21 < analytic_scale(0.95) < 0.24
    assert abs(analytic_radius(0.5, 0.0) - 0.5 ** (1 / 3)) < 1e-12
    assert enclosing_radius([1, 2, 3, 4], 0.5) == 2
    out, drift = shell_run(n=60, times=(0.5,))
    gap = abs(out[0.5][0.5] / analytic_radius(0.5, 0.5) - 1)
    assert gap < 0.03, gap
    res, md = cloud_run(40, 20261206, times=(0.2,))
    assert md <= MAX_MOMENTUM_DRIFT and all(x > 0 for x in res[0.2].values())
    print("self-test ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, choices=sorted(SEEDS))
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test()
    elif args.count:
        report(args.count)
    else:
        ap.error("give --count 150|300|600 or --self-test")
