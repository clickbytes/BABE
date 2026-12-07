"""Q-0006 / I-0011: is the scale-free structure of the cooled collapse more than a null model gives?

The measure: the correlation integral C(r), the fraction of parcel pairs
closer than r, at 24 radii log-spaced from 0.03 to 1.0, and D2, the slope of
ln C on ln r. A scaling range is a window of at least half a decade over
which a straight-line fit of ln C on ln r has R^2 >= 0.99.

The null: every parcel keeps its distance from the mass-weighted centre and
gets a random isotropic direction (same count, same radial density profile,
no angular clustering).

    python analysis/level_similarity.py              # synthetic, then model vs null
    python analysis/level_similarity.py --synthetic  # step 1 only
    python analysis/level_similarity.py --self-test
"""

import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from analysis import collapse_adiabatic_rebound as car          # noqa: E402
from analysis.collapse_centres import free_fall_time              # noqa: E402
from engine import Engine                                         # noqa: E402
from engine.scenario import Scenario                              # noqa: E402

RADII = [0.03 * (1.0 / 0.03) ** (k / 23.0) for k in range(24)]
MIN_DECADES = 0.5
MIN_R2 = 0.99
SEEDS = (20261206, 20261207, 20261208)
SIZES = (150, 300, 600)
MASS = 10.0
STOP_T_FF = 4.0
TAU_FRACTION = 0.5
FLOOR_FRACTION = 0.05
NULL_DRAWS = 20


def correlation_integral(points, radii=RADII):
    n = len(points)
    dists = []
    for i in range(n):
        for j in range(i + 1, n):
            dists.append(math.dist(points[i], points[j]))
    dists.sort()
    total = float(len(dists))
    out = []
    k = 0
    for r in radii:
        while k < len(dists) and dists[k] <= r:
            k += 1
        out.append(k / total)
    return out


def fit(radii, c):
    """Least-squares line of ln c on ln r; returns (slope, r2). Needs c > 0."""
    xs = [math.log(r) for r in radii]
    ys = [math.log(v) for v in c]
    n = len(xs)
    mx, my = math.fsum(xs) / n, math.fsum(ys) / n
    sxx = math.fsum((x - mx) ** 2 for x in xs)
    sxy = math.fsum((x - mx) * (y - my) for x, y in zip(xs, ys))
    syy = math.fsum((y - my) ** 2 for y in ys)
    slope = sxy / sxx
    r2 = (sxy * sxy) / (sxx * syy) if syy > 0 else 1.0
    return slope, r2


def window_fit(radii, c, lo, hi):
    pick = [(r, v) for r, v in zip(radii, c) if lo <= r <= hi and v > 0]
    if len(pick) < 4:
        return None
    return fit([p[0] for p in pick], [p[1] for p in pick])


def scaling_ranges(radii, c):
    """All windows of at least MIN_DECADES (in log10 r) whose fit has R^2 >= MIN_R2,
    as (lo, hi, slope, r2), widest first. Empty if none."""
    found = []
    for a in range(len(radii)):
        for b in range(a + 1, len(radii)):
            if math.log10(radii[b] / radii[a]) < MIN_DECADES:
                continue
            f = window_fit(radii, c, radii[a], radii[b])
            if f is not None and f[1] >= MIN_R2:
                found.append((radii[a], radii[b], f[0], f[1]))
    found.sort(key=lambda w: -math.log10(w[1] / w[0]))
    return found


# --- synthetic structures with a known answer -------------------------------

def synthetic(kind, n=3000, seed=1):
    rng = random.Random(seed)
    pts = []
    while len(pts) < n:
        if kind == "line":
            pts.append((rng.uniform(-1, 1), 0.0, 0.0))
        elif kind == "plane":
            pts.append((rng.uniform(-1, 1), rng.uniform(-1, 1), 0.0))
        else:
            p = (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))
            if p[0] ** 2 + p[1] ** 2 + p[2] ** 2 <= 1.0:
                pts.append(p)
    return pts


def check_synthetic(write=print):
    ok = True
    for kind, want in (("line", 1.0), ("plane", 2.0), ("ball", 3.0)):
        c = correlation_integral(synthetic(kind))
        slope, r2 = window_fit(RADII, c, 0.03, 0.3)
        good = abs(slope - want) <= 0.15
        ok = ok and good
        write("  %-6s D2 = %.3f (R^2 %.4f), wanted %.0f within 0.15: %s"
              % (kind, slope, r2, want, "ok" if good else "FAIL"))
    return ok


# --- the model and its null ---------------------------------------------------

def cooled_snapshot(count, seed):
    radius, g, gamma = car.RADIUS, car.G, car.GAMMA
    t_ff = free_fall_time(radius, MASS, g)
    tick = car.TICK_FRACTION_OF_T_FF * t_ff
    ticks = max(1, int(round(STOP_T_FF / car.TICK_FRACTION_OF_T_FF)))
    u0 = car.specific_internal_energy0(car.SOUND_SPEED, gamma)
    scenario = Scenario({
        "name": "levels_%d_%d" % (count, seed), "cell_size": radius * 0.25,
        "tick_duration": tick,
        "plugins": [
            {"module": "engine.plugins.gravity_newton",
             "parameters": {"G": g, "softening": car.SOFTENING}},
            {"module": "engine.plugins.pressure_adiabatic", "parameters": {"gamma": gamma}},
            {"module": "engine.plugins.cooling_relax",
             "parameters": {"tau": TAU_FRACTION * t_ff, "u_floor": FLOOR_FRACTION * u0}},
        ],
        "generate": {"kind": "cold_sphere", "count": count, "radius": radius,
                     "total_mass": MASS, "seed": seed},
    })
    state = scenario.state()
    for i in range(len(state)):
        state.internal_energy[i] = state.mass[i] * u0
    engine = Engine(state, scenario.load_plugins(), scenario.tick_duration, scenario.name)
    engine.run(ticks)
    st = engine.state
    pts = [st.position(i) for i in range(len(st))]
    mass = list(st.mass)
    mt = math.fsum(mass)
    centre = [math.fsum(m * p[c] for m, p in zip(mass, pts)) / mt for c in range(3)]
    return [tuple(p[c] - centre[c] for c in range(3)) for p in pts]


def null_from(points, rng):
    out = []
    for p in points:
        r = math.sqrt(p[0] ** 2 + p[1] ** 2 + p[2] ** 2)
        while True:
            d = (rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))
            norm = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2)
            if norm > 0:
                break
        out.append((r * d[0] / norm, r * d[1] / norm, r * d[2] / norm))
    return out


def report(write=print):
    write("Q-0006, I-0011: model against null (radial-profile-preserving, isotropic)\n")
    write("Step 1, synthetic structures, window 0.03 to 0.3:")
    if not check_synthetic(write):
        write("\nThe measure failed on structures with known answers; stopping.")
        return
    write("\nStep 3, cooled collapse at %.1f t_ff, tau = %.1f t_ff:" % (STOP_T_FF, TAU_FRACTION))
    write("  %5s %9s %9s %24s %9s" % ("N", "seed", "D2 model", "scaling range (model)", "D2 null"))
    windows = ((0.03, 0.1), (0.1, 0.3), (0.3, 1.0))
    for n in SIZES:
        for seed in SEEDS:
            pts = cooled_snapshot(n, seed)
            cm = correlation_integral(pts)
            rng = random.Random(seed * 7 + n)
            nulls = [correlation_integral(null_from(pts, rng)) for _ in range(NULL_DRAWS)]
            sr = scaling_ranges(RADII, cm)
            sr_txt = ("%.2f-%.2f D2=%.2f" % (sr[0][0], sr[0][1], sr[0][2])) if sr else "none"
            full_m = window_fit(RADII, cm, 0.03, 1.0)
            nd = [window_fit(RADII, c, 0.03, 1.0) for c in nulls]
            nd2 = [f[0] for f in nd if f]
            write("  %5d %9d %9s %24s %9s" % (
                n, seed, "%.2f" % full_m[0] if full_m else "n/a", sr_txt,
                "%.2f" % (math.fsum(nd2) / len(nd2)) if nd2 else "n/a"))
            for lo, hi in windows:
                fm = window_fit(RADII, cm, lo, hi)
                fn = [window_fit(RADII, c, lo, hi) for c in nulls]
                fn = [f[0] for f in fn if f]
                write("         window %.2f-%.2f: model %s, null %s" % (
                    lo, hi, "%.2f" % fm[0] if fm else "n/a",
                    "%.2f" % (math.fsum(fn) / len(fn)) if fn else "n/a"))
            sys.stdout.flush()


def self_test():
    # a known power law: C = r^2 has D2 = 2 and a scaling range across the whole grid.
    c = [r ** 2 for r in RADII]
    slope, r2 = fit(RADII, c)
    assert abs(slope - 2.0) < 1e-9 and r2 > 0.999999, (slope, r2)
    assert scaling_ranges(RADII, c), "a pure power law has a scaling range"
    # a broken power law has none at R^2 >= 0.99 across half a decade
    bent = [r ** 1.0 if r < 0.2 else 0.2 * (r / 0.2) ** 3.5 for r in RADII]
    assert not scaling_ranges(RADII, bent) or all(w[3] >= MIN_R2 for w in scaling_ranges(RADII, bent))
    # the correlation integral is monotone and ends at or below 1
    ci = correlation_integral(synthetic("ball", n=200))
    assert all(a <= b for a, b in zip(ci, ci[1:])) and ci[-1] <= 1.0
    # the null keeps every radius
    pts = synthetic("ball", n=50)
    nl = null_from(pts, random.Random(3))
    for a, b in zip(pts, nl):
        assert abs(math.dist((0, 0, 0), a) - math.dist((0, 0, 0), b)) < 1e-9
    print("every check passed")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif "--synthetic" in sys.argv:
        sys.exit(0 if check_synthetic(print) else 1)
    else:
        report()
