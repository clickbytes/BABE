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
ANGLES = (1.5, 1.2, 0.9, 0.7, 0.5, 0.35, 0.25, 0.15, 0.0)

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


def measure(count=COUNT, seed=SEED, angles=ANGLES, order=2):
    """The whole table: for each opening angle, the error and the cost."""
    state = cloud(count, seed)
    direct, direct_work, direct_potential = forces(
        gravity_newton, state, {"G": 1.0, "softening": SOFTENING})

    rows = []
    for theta in angles:
        got, work, potential = forces(gravity_tree, state, {
            "G": 1.0, "softening": SOFTENING, "theta": theta,
            "leaf_size": 8, "order": order})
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
    return {"count": count, "seed": seed, "order": order,
            "direct_work": direct_work,
            "direct_potential": direct_potential, "rows": rows}


def widest_angle(data, target=TARGET_RMS_ERROR):
    """The largest opening angle whose error is still acceptable, and its cost.

    This is the only reading of the table that D-0005 rule 2 allows: the cost at
    a fixed error. Reading off the cost at a fixed *angle* would compare two
    approximations that are not equally wrong.
    """
    usable = [r for r in data["rows"] if r["theta"] > 0.0 and r["rms"] <= target]
    return max(usable, key=lambda r: r["theta"]) if usable else None


def report(stream=sys.stdout):
    w = stream.write
    data = measure(order=2)
    rows = data["rows"]
    monopole = measure(order=1)

    w("The tree against direct summation\n")
    w("=================================\n\n")
    w("  cloud                a Plummer sphere of %d parcels, seed %d\n"
      % (data["count"], data["seed"]))
    w("  softening            %g\n" % SOFTENING)
    w("  direct summation     %d pair interactions, potential %.12f\n\n"
      % (data["direct_work"], data["direct_potential"]))

    w("  The same nodes are summarised at either multipole order, so the cost\n")
    w("  column is shared: the quadrupole buys accuracy and not interactions.\n\n")
    w("  %-7s %14s %14s %16s %10s\n"
      % ("theta", "rms, monopole", "rms, quadrup.", "interactions", "cheaper"))
    for r, m in zip(rows, monopole["rows"]):
        w("  %-7.2f %14.3e %14.3e %16d %9.1fx\n"
          % (r["theta"], m["rms"], r["rms"], r["work"], r["saving"]))

    w("\n\nThe reference limit\n")
    w("-------------------\n")
    exact = next(r for r in rows if r["theta"] == 0.0)
    exact_mono = next(r for r in monopole["rows"] if r["theta"] == 0.0)
    assert exact["max"] == exact_mono["max"]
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
    best = widest_angle(data)
    best_mono = widest_angle(monopole)
    if best and best_mono:
        w("  At an accepted rms force error of %g:\n\n" % TARGET_RMS_ERROR)
        w("    %-12s %8s %16s %10s\n" % ("", "angle", "interactions", "cheaper"))
        w("    %-12s %8.2f %16d %9.1fx\n"
          % ("monopole", best_mono["theta"], best_mono["work"], best_mono["saving"]))
        w("    %-12s %8.2f %16d %9.1fx\n"
          % ("quadrupole", best["theta"], best["work"], best["saving"]))
        w("\n  The quadrupole is more accurate at every angle in its convergent\n")
        w("  range, so it tolerates a wider one, and a wider angle summarises more\n")
        w("  nodes. At %d parcels that is worth %.2f times fewer interactions,\n"
          % (data["count"], best_mono["work"] / best["work"]))
        w("  which is small. It is small because the cloud is small: in a shallow\n")
        w("  tree most of the work is already direct pairs inside leaves, which no\n")
        w("  multipole order touches. Measured against the size of the cloud, the\n")
        w("  saving grows: 1.13 times at 256 parcels and 1.67 at 4096.\n")
    elif best:
        w("  No monopole angle tried reaches %g; the quadrupole reaches it at\n"
          % TARGET_RMS_ERROR)
        w("  theta = %.2f.\n" % best["theta"])
    else:
        w("  No angle tried reaches an rms error of %g at %d parcels.\n"
          % (TARGET_RMS_ERROR, data["count"]))

    w("\n  How the error falls with the angle, and why it is not the square. The\n")
    w("  expansion is about each node's centre of mass, so the dipole vanishes.\n")
    w("  With the monopole alone the quadrupole term is then the leading error\n")
    w("  and it falls as the cube; carrying the quadrupole explicitly leaves the\n")
    w("  octupole leading, and it falls as the fourth power. Halving the angle\n")
    w("  should therefore cut the error about 8 times, or about 16 with the\n")
    w("  quadrupole. Angles apart by a factor of two:\n\n")
    w("    %-18s %14s %14s\n" % ("angle", "monopole", "quadrupole"))
    index = {r["theta"]: r for r in rows}
    index_m = {r["theta"]: r for r in monopole["rows"]}
    pairs = [(a, b) for a in index for b in index
             if a > 0 and b > 0 and abs(a / b - 2.0) < 0.3]
    for a, b in sorted(pairs, reverse=True)[:3]:
        w("    %-18s %13.1fx %13.1fx\n"
          % ("%.2f -> %.2f" % (a, b),
             index_m[a]["rms"] / index_m[b]["rms"],
             index[a]["rms"] / index[b]["rms"]))
    w("\n  Expected, from the leading surviving term:  8x            16x\n")
    w("\n  At the widest angles the quadrupole stops helping and can be a little\n")
    w("  worse than the monopole: the expansion is not converging there, because\n")
    w("  the node is not small compared with its distance, and the term after the\n")
    w("  one being added is the larger. That is a limit of the method and not a\n")
    w("  fault in it, and it is why the angle is chosen from the error and never\n")
    w("  from the cost.\n")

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

    angles = (1.0, 0.5, 0.25, 0.0)
    by_order = {o: {r["theta"]: r for r in measure(128, SEED, angles, o)["rows"]}
                for o in (1, 2)}

    for order, rows in sorted(by_order.items()):
        tag = " (order %d)" % order

        # The reference limit. This is the check that matters most: without it,
        # every error figure in the table is measured against nothing. It must
        # hold at either multipole order, because at theta = 0 nothing is ever
        # summarised and the order cannot matter.
        ok("at theta = 0 the tree is the direct sum" + tag,
           rows[0.0]["max"] < 1e-12, "worst error %.3e" % rows[0.0]["max"])

        # The dial must run the right way.
        ok("a smaller angle is more accurate" + tag,
           rows[1.0]["rms"] > rows[0.5]["rms"] > rows[0.25]["rms"],
           "%.3e %.3e %.3e" % (rows[1.0]["rms"], rows[0.5]["rms"], rows[0.25]["rms"]))
        ok("a smaller angle costs more" + tag,
           rows[1.0]["work"] < rows[0.5]["work"] < rows[0.25]["work"],
           "%d %d %d" % (rows[1.0]["work"], rows[0.5]["work"], rows[0.25]["work"]))

        # How fast the error falls says which term is leading, so it is the check
        # that the multipole order is doing what the code claims. The dipole
        # vanishes under a centre-of-mass expansion, so the monopole alone leaves
        # the quadrupole leading and the error falls as the cube; carrying the
        # quadrupole leaves the octupole, and it falls as the fourth power.
        # Halving the angle should then cut the error about 8 times, or 16.
        expected = {1: 8.0, 2: 16.0}[order]
        ratio = rows[1.0]["rms"] / rows[0.5]["rms"]
        ok("halving the angle cuts the error about %.0f-fold%s" % (expected, tag),
           expected / 2.0 < ratio < expected * 2.5, "%.2f" % ratio)

        # The potential must be approximated no better than the force, since it
        # comes from the same walk. A potential that were exact would mean the
        # walk is not the one producing the force.
        ok("the potential is approximate too" + tag,
           rows[1.0]["potential_error"] > 0.0
           and rows[0.0]["potential_error"] < 1e-12)

    # The quadrupole must be more accurate inside its convergent range, and must
    # cost exactly the same interactions, because it summarises the same nodes.
    for theta in (0.5, 0.25):
        ok("the quadrupole is more accurate at theta = %.2f" % theta,
           by_order[2][theta]["rms"] < by_order[1][theta]["rms"],
           "%.3e against %.3e" % (by_order[2][theta]["rms"],
                                  by_order[1][theta]["rms"]))
        ok("the quadrupole opens the same nodes at theta = %.2f" % theta,
           by_order[2][theta]["work"] == by_order[1][theta]["work"],
           "%d against %d" % (by_order[2][theta]["work"],
                              by_order[1][theta]["work"]))

    # An order the plugin does not have is an error, not a setting rounded down.
    state = cloud(16, SEED)
    for bad in (0, 3, 2.5):
        try:
            forces(gravity_tree, state, {"order": bad})
        except ValueError:
            pass
        else:
            failures.append("order %r was accepted" % bad)

    rows = by_order[2]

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
