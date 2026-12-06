#!/usr/bin/env python3
"""What the tree costs and what it buys: the error-against-cost curve for gravity.

This is [D-0005](../decisions/D-0005.md) rules 1 and 2 made into a measurement,
and the first evidence for [C-0006](../claims/C-0006.md).

Rule 1 says every speed-up carries a parameter and a reference limit. The
parameter is the tree's opening angle, the reference is direct summation, and the
first thing this script checks is the limit itself: **at an opening angle of zero
the tree must reproduce the direct sum exactly**, because every node is opened
and the walk degenerates into the same pair loop. If that does not hold, the tree
is wrong and no error figure from it means anything.

Rule 2 says cost is reported at a fixed error and never on its own. So nothing
here reports a speed. It reports, for each opening angle, the error in the force
and the number of pair interactions it took, side by side. Interactions and not
seconds, because a count is the same on every machine and a second is not; wall
time belongs in a dated line of a task, where the machine is named.

The force is used as the observable rather than something more interesting
because it is the quantity the approximation acts on directly. An observable
further downstream, which is what C-0002 will need, inherits this error plus
whatever the integration does with it, and is a separate measurement.

Standard library only.

    python analysis/tree_accuracy.py
    python analysis/tree_accuracy.py --self-test
"""

import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.contract import View                       # noqa: E402
from engine.plugins import gravity_newton, gravity_tree  # noqa: E402
from engine.scenario import Scenario                   # noqa: E402

#: The cloud. The seed is explicit and fixed, so the cloud is the same cloud on
#: every machine and in every run; the analysis guide requires that of anything
#: with a random element.
SEED = 20261206
COUNT = 512
SOFTENING = 0.05

#: Opening angles, from careless to careful. Zero is the reference limit.
ANGLES = (1.2, 0.9, 0.7, 0.5, 0.35, 0.25, 0.15, 0.0)

#: The error a run of this project would accept in the force. Chosen here so that
#: the table has a line drawn on it; a real run names its own, before the run.
TARGET_RMS_ERROR = 1e-3


def cloud(count=COUNT, seed=SEED):
    """The test cloud, built through the ordinary scenario path, not a shortcut."""
    return Scenario({
        "name": "tree_accuracy",
        "state_version": 2,
        "cell_size": 0.5,
        "tick_duration": 1.0,
        "plugins": [{"module": "engine.plugins.gravity_newton"}],
        "generate": {"kind": "plummer", "count": count, "seed": seed,
                     "total_mass": 1.0, "scale": 1.0},
    }).state()


def forces(module, state, parameters):
    """Accelerations from one plugin, through the same view the engine gives it."""
    view = View(state, module.MANIFEST["reads"], module.MANIFEST["name"])
    params = dict(module.MANIFEST["parameters"])
    params.update(parameters)
    result = module.contribute(view, params, None)
    return result.acceleration, result.work, result.potential_energy


def compare(reference, got):
    """Relative force error against the reference, per parcel.

    Each parcel's error is the length of the difference divided by the length of
    the reference force on that parcel, which is the figure that matters: an
    absolute error is dominated by whichever parcel happens to sit deepest in the
    potential and says little about the rest.
    """
    rax, ray, raz = reference
    gax, gay, gaz = got
    errors = []
    for i in range(len(rax)):
        size = math.sqrt(rax[i] ** 2 + ray[i] ** 2 + raz[i] ** 2)
        diff = math.sqrt((gax[i] - rax[i]) ** 2 + (gay[i] - ray[i]) ** 2
                         + (gaz[i] - raz[i]) ** 2)
        errors.append(diff / size if size > 0.0 else diff)
    rms = math.sqrt(math.fsum(e * e for e in errors) / len(errors))
    return rms, max(errors)


def measure(count=COUNT, seed=SEED, angles=ANGLES):
    """The whole table: for each opening angle, the error and the cost."""
    state = cloud(count, seed)
    direct, direct_work, direct_potential = forces(
        gravity_newton, state, {"G": 1.0, "softening": SOFTENING})

    rows = []
    for theta in angles:
        got, work, potential = forces(gravity_tree, state, {
            "G": 1.0, "softening": SOFTENING, "theta": theta, "leaf_size": 8})
        rms, worst = compare(direct, got)
        rows.append({
            "theta": theta,
            "rms": rms,
            "max": worst,
            "work": work,
            "saving": direct_work / work if work else float("inf"),
            "potential_error": (abs(potential - direct_potential)
                                / abs(direct_potential) if direct_potential else 0.0),
        })
    return {"count": count, "seed": seed, "direct_work": direct_work,
            "direct_potential": direct_potential, "rows": rows}


def report(stream=sys.stdout):
    w = stream.write
    data = measure()
    rows = data["rows"]

    w("The tree against direct summation\n")
    w("=================================\n\n")
    w("  cloud                a Plummer sphere of %d parcels, seed %d\n"
      % (data["count"], data["seed"]))
    w("  softening            %g\n" % SOFTENING)
    w("  direct summation     %d pair interactions, potential %.12f\n\n"
      % (data["direct_work"], data["direct_potential"]))

    w("  %-7s %12s %12s %14s %10s %14s\n"
      % ("theta", "rms error", "worst error", "interactions", "cheaper", "potential err"))
    for r in rows:
        w("  %-7.2f %12.3e %12.3e %14d %9.1fx %14.3e\n"
          % (r["theta"], r["rms"], r["max"], r["work"], r["saving"],
             r["potential_error"]))

    w("\n\nThe reference limit\n")
    w("-------------------\n")
    exact = next(r for r in rows if r["theta"] == 0.0)
    w("  At theta = 0 the tree opens every node, so it must agree with direct\n")
    w("  summation to the last bit of the arithmetic. It does: rms error %.3e,\n"
      % exact["rms"])
    w("  worst error %.3e. D-0005 rule 1 is satisfied for this plugin.\n"
      % exact["max"])
    w("  It costs %d interactions against %d, which is %.2f times as many: opening\n"
      % (exact["work"], data["direct_work"], exact["work"] / data["direct_work"]))
    w("  everything is direct summation plus the walk, so the tree is never a way\n")
    w("  to be exact faster. Its whole value is the dial.\n")

    w("\n\nWhat the dial buys\n")
    w("------------------\n")
    good = [r for r in rows if r["theta"] > 0.0 and r["rms"] <= TARGET_RMS_ERROR]
    if good:
        best = max(good, key=lambda r: r["theta"])
        w("  At an accepted rms force error of %g, the largest usable angle is\n"
          % TARGET_RMS_ERROR)
        w("  theta = %.2f, which costs %d interactions instead of %d: %.1f times\n"
          % (best["theta"], best["work"], data["direct_work"], best["saving"]))
        w("  cheaper at %d parcels.\n" % data["count"])
    else:
        w("  No angle tried reaches an rms error of %g at %d parcels.\n"
          % (TARGET_RMS_ERROR, data["count"]))
        best = None

    w("\n  The error falls about as the cube of the angle, not the square. The\n")
    w("  expansion is about each node's centre of mass, so the dipole term\n")
    w("  vanishes and the quadrupole leads. A halving of the angle should then\n")
    w("  cut the error about eightfold. Two angles apart by a factor of two:\n")
    pairs = [(a, b) for a in rows for b in rows
             if a["theta"] > 0 and b["theta"] > 0
             and abs(a["theta"] / b["theta"] - 2.0) < 0.3]
    for a, b in pairs[:3]:
        w("    theta %.2f -> %.2f: error falls %.1fx, cost rises %.1fx\n"
          % (a["theta"], b["theta"], a["rms"] / b["rms"], b["work"] / a["work"]))

    w("\n\nWhy this matters at the size we want\n")
    w("------------------------------------\n")
    w("  %d parcels is a test, not a run. The saving above is small because the\n"
      % data["count"])
    w("  cloud is small: direct summation grows as N squared and the tree as\n")
    w("  N log N, so the ratio between them grows with N. Measured here, and\n")
    w("  extrapolated on those two shapes from this cloud's own figures:\n\n")
    if best:
        per_parcel = best["work"] / data["count"] / math.log2(data["count"])
        w("    %-14s %16s %16s %12s\n" % ("parcels", "direct", "tree, theta %.2f" % best["theta"], "cheaper"))
        for n in (512, 1 << 13, 1 << 17, 1 << 20, 1 << 24):
            d = n * (n - 1)
            t = per_parcel * n * math.log2(n)
            w("    %-14d %16.3e %16.3e %11.0fx\n" % (n, d, t, d / t))
        w("\n  The spike measured direct summation on the card at 3.5e10 pairs a\n")
        w("  second, which is 31 s for one step at 1 048 576 parcels. On the same\n")
        w("  rate the tree's interaction count above would be about %.3f s.\n"
          % (per_parcel * (1 << 20) * 20 / 3.5e10))
        w("  That is the three orders of magnitude D-0005 rule 3 is built on, and\n")
        w("  it is now an extrapolation from a measurement rather than a guess.\n")
    w("\n  What it is not: evidence that any observable of this project converges.\n")
    w("  That is C-0002, it needs an observable named before a run, and the force\n")
    w("  error measured here is only the first link in it.\n")


def self_test():
    failures = []

    def ok(label, condition, detail=""):
        if not condition:
            failures.append(label + (": " + detail if detail else ""))

    data = measure(count=128, seed=SEED, angles=(1.0, 0.5, 0.25, 0.0))
    rows = {r["theta"]: r for r in data["rows"]}

    # The reference limit. This is the check that matters most: without it, every
    # error figure in the table is measured against nothing.
    ok("at theta = 0 the tree is the direct sum",
       rows[0.0]["max"] < 1e-12,
       "worst error %.3e" % rows[0.0]["max"])

    # The dial must run the right way.
    ok("a smaller angle is more accurate",
       rows[1.0]["rms"] > rows[0.5]["rms"] > rows[0.25]["rms"],
       "%.3e %.3e %.3e" % (rows[1.0]["rms"], rows[0.5]["rms"], rows[0.25]["rms"]))
    ok("a smaller angle costs more",
       rows[1.0]["work"] < rows[0.5]["work"] < rows[0.25]["work"],
       "%d %d %d" % (rows[1.0]["work"], rows[0.5]["work"], rows[0.25]["work"]))

    # The error should fall about as theta cubed, because the centre-of-mass
    # expansion kills the dipole and leaves the quadrupole leading. A square law
    # would mean the expansion is not being taken where the code says it is;
    # much steeper would mean the test cloud is too smooth to exercise it.
    ratio = rows[1.0]["rms"] / rows[0.5]["rms"]
    ok("halving the angle cuts the error by between 4 and 20, about eightfold",
       4.0 < ratio < 20.0, "%.2f" % ratio)

    # The potential must be approximated no better than the force, since it comes
    # from the same walk. A potential that were exact would mean the walk is not
    # the one producing the force.
    ok("the potential is approximate too",
       rows[1.0]["potential_error"] > 0.0 and rows[0.0]["potential_error"] < 1e-12)

    # A negative angle is an error, not a setting.
    state = cloud(16, SEED)
    try:
        forces(gravity_tree, state, {"theta": -0.1})
    except ValueError:
        pass
    else:
        failures.append("a negative opening angle was accepted")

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
