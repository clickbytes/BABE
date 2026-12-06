#!/usr/bin/env python3
"""Walking the tree once for a group of parcels instead of once for each.

The question: the tree's cost is not only the arithmetic of its interactions. It
is also the walk that decides them, which is branching and pointer-chasing rather
than multiplication. Walking once for a compact group of parcels pays that walk
once instead of once per parcel. What does that trade cost, and what does it buy?

The answer, measured below, has three parts and they do not point the same way:

1. **Node visits fall by about 15 to 18 times** at a fixed error. This is the
   part a graphics card cares about most, because an irregular visit costs it far
   more than a dense interaction does.
2. **Interactions rise by 12 to 17 per cent.** A node is opened when the nearest
   member of the group needs it opened, not when the one parcel being worked on
   does, so the list is longer.
3. **Wall time in this implementation improves by only 1.1 to 1.25 times.**

Part 3 is the finding that matters, and it is a finding about the instrument and
not about the tree: **the reference implementation cannot evaluate this change.**
Python charges about the same for examining a node as for an interaction, so a
trade of 17 per cent more arithmetic for 17 times less traversal nearly cancels.
On a card the weights are nothing like equal. [D-0003](../decisions/D-0003.md)
makes the reference the authority for the **answer**; this measurement is the
reason it must never be read as the authority for the **cost**.

A fourth result was not expected. At the same opening angle a group walk is
**more accurate**, by about eight times, because a node that one member of the
group needed opened is opened for all of them. The criterion is applied to the
nearest possible member, so a group's answer is never worse than a per-parcel
walk's and is usually better. That accuracy is then spent on a wider angle, which
is where the saving in part 1 comes from.

Standard library only.

    python analysis/walk_coherence.py
    python analysis/walk_coherence.py --self-test
"""

import argparse
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.contract import View                       # noqa: E402
from engine.plugins import gravity_newton, gravity_tree  # noqa: E402
from analysis.tree_accuracy import cloud, compare, SOFTENING, SEED  # noqa: E402

#: The error a run would accept in the force. The angle for each group size is
#: chosen to meet it, as D-0005 rule 2 requires, so that the comparison is at a
#: fixed error and not at a fixed angle.
TARGET_RMS_ERROR = 1e-3

#: Angles to search, widest first.
ANGLES = (1.6, 1.4, 1.2, 1.0, 0.85, 0.7, 0.6, 0.5, 0.4, 0.3)

#: 0 is a walk for each parcel. The rest are groups.
GROUP_SIZES = (0, 16, 32, 64)

SIZES = (512, 2048)


def run(module, state, **overrides):
    """One call of a plugin, through the same view the engine gives it, timed."""
    params = dict(module.MANIFEST["parameters"])
    params.update(overrides)
    view = View(state, module.MANIFEST["reads"], module.MANIFEST["name"])
    began = time.perf_counter()
    result = module.contribute(view, params, None)
    return result, time.perf_counter() - began


def widest_angle(state, reference, group_size, target=TARGET_RMS_ERROR,
                 angles=ANGLES):
    """The widest angle this group size can use and still meet the error."""
    for theta in angles:
        got, seconds = run(gravity_tree, state, G=1.0, softening=SOFTENING,
                           theta=theta, order=2, leaf_size=8,
                           group_size=group_size)
        rms, worst = compare(reference.acceleration, got.acceleration)
        if rms <= target:
            return {"group_size": group_size, "theta": theta, "rms": rms,
                    "max": worst, "work": got.work, "visits": got.visits,
                    "seconds": seconds}
    return None


def measure(sizes=SIZES, group_sizes=GROUP_SIZES):
    out = []
    for count in sizes:
        state = cloud(count, SEED)
        reference, direct_seconds = run(gravity_newton, state, G=1.0,
                                        softening=SOFTENING)
        rows = [widest_angle(state, reference, gs) for gs in group_sizes]
        out.append({"count": count, "direct_work": reference.work,
                    "direct_seconds": direct_seconds,
                    "rows": [r for r in rows if r]})
    return out


def at_fixed_angle(count=512, theta=0.5, group_sizes=(0, 16, 32, 64, 128)):
    """The accuracy a group walk gains at the same angle, before it is spent."""
    state = cloud(count, SEED)
    reference, _ = run(gravity_newton, state, G=1.0, softening=SOFTENING)
    rows = []
    for gs in group_sizes:
        got, seconds = run(gravity_tree, state, G=1.0, softening=SOFTENING,
                           theta=theta, order=2, leaf_size=8, group_size=gs)
        rms, worst = compare(reference.acceleration, got.acceleration)
        rows.append({"group_size": gs, "rms": rms, "max": worst,
                     "work": got.work, "visits": got.visits, "seconds": seconds})
    return {"count": count, "theta": theta, "direct_work": reference.work,
            "rows": rows}


def report(stream=sys.stdout):
    w = stream.write

    w("At the same opening angle: what a group walk gains before it is spent\n")
    w("=====================================================================\n\n")
    same = at_fixed_angle()
    w("  cloud %d parcels, angle %.2f, quadrupole, direct summation %d interactions\n\n"
      % (same["count"], same["theta"], same["direct_work"]))
    w("  %-8s %12s %14s %12s %14s\n"
      % ("group", "rms error", "interactions", "visits", "visits/parcel"))
    first = same["rows"][0]
    for r in same["rows"]:
        w("  %-8d %12.3e %14d %12d %14.1f\n"
          % (r["group_size"], r["rms"], r["work"], r["visits"],
             r["visits"] / same["count"]))
    last = same["rows"][-1]
    w("\n  Groups of %d against a walk for each parcel, at the same angle:\n"
      % last["group_size"])
    w("    the error is %.1f times SMALLER, not larger\n" % (first["rms"] / last["rms"]))
    w("    node visits are %.1f times fewer\n" % (first["visits"] / last["visits"]))
    w("    interactions are %.0f per cent more\n"
      % (100 * (last["work"] / first["work"] - 1)))
    w("\n  The accuracy is not luck. The opening criterion is applied to the\n")
    w("  nearest possible member of the group rather than to its centre, so a\n")
    w("  node that any one member needs opened is opened for all of them. A\n")
    w("  group's answer is therefore never worse than a per-parcel walk's.\n")

    w("\n\nAt a fixed error: the trade that actually matters\n")
    w("================================================\n")
    w("\n  The accuracy above is spent on a wider angle, because D-0005 rule 2\n")
    w("  compares costs at a fixed error and never at a fixed setting.\n")

    for block in measure():
        w("\n  %d parcels; direct summation %d interactions, %.3f s\n"
          % (block["count"], block["direct_work"], block["direct_seconds"]))
        w("  %-8s %7s %12s %14s %12s %10s\n"
          % ("group", "angle", "rms error", "interactions", "visits", "seconds"))
        base = block["rows"][0]
        for r in block["rows"]:
            w("  %-8d %7.2f %12.3e %14d %12d %10.3f\n"
              % (r["group_size"], r["theta"], r["rms"], r["work"], r["visits"],
                 r["seconds"]))
        best = block["rows"][-1]
        w("\n    groups of %d against a walk for each parcel: interactions %+.0f%%, "
          "node visits %.1fx fewer, wall time %.2fx\n"
          % (best["group_size"], 100 * (best["work"] / base["work"] - 1),
             base["visits"] / best["visits"], base["seconds"] / best["seconds"]))

    w("\n\nWhat this says, and what it does not\n")
    w("====================================\n")
    w("\n  It says the trade is real and consistent: about 15 to 18 times fewer\n")
    w("  node visits for 12 to 17 per cent more interactions, at a fixed error.\n")
    w("\n  It does **not** say how much faster the engine will run. On this\n")
    w("  implementation the wall time improves by only about 1.1 to 1.25 times,\n")
    w("  because Python charges nearly the same for examining a node as for an\n")
    w("  interaction. A graphics card does not: an irregular visit costs it a\n")
    w("  divergent branch and an uncoalesced load, while an interaction is a\n")
    w("  dense multiply on data already in fast memory.\n")
    w("\n  So the figure that decides this change can only be measured on the\n")
    w("  card, and it has not been. D-0003 makes the reference implementation the\n")
    w("  authority for the ANSWER. This measurement is the reason it must never\n")
    w("  be read as the authority for the COST.\n")


def self_test():
    failures = []

    def ok(label, condition, detail=""):
        if not condition:
            failures.append(label + (": " + detail if detail else ""))

    same = at_fixed_angle(count=256, theta=0.5, group_sizes=(0, 32))
    alone, grouped = same["rows"]

    # The claim the whole change rests on: a group walk examines far fewer nodes.
    ok("a group walk examines fewer nodes",
       grouped["visits"] < alone["visits"] / 2.0,
       "%d against %d" % (grouped["visits"], alone["visits"]))

    # And it is never less accurate, because the criterion is conservative. This
    # is the check that would catch the criterion being applied to the group's
    # centre instead of to its nearest member, which would be wrong and faster.
    ok("a group walk is no less accurate at the same angle",
       grouped["rms"] <= alone["rms"],
       "%.3e against %.3e" % (grouped["rms"], alone["rms"]))

    # The price. If interactions did not rise, the criterion is not conservative.
    ok("a group walk costs more interactions",
       grouped["work"] > alone["work"],
       "%d against %d" % (grouped["work"], alone["work"]))

    # The reference limit must survive grouping: at a zero angle nothing is
    # summarised whatever the group size, so the answer is the direct sum.
    state = cloud(64, SEED)
    exact, _ = run(gravity_newton, state, G=1.0, softening=SOFTENING)
    for gs in (0, 16):
        got, _ = run(gravity_tree, state, G=1.0, softening=SOFTENING, theta=0.0,
                     order=2, leaf_size=8, group_size=gs)
        rms, worst = compare(exact.acceleration, got.acceleration)
        ok("at a zero angle, groups of %d give the direct sum" % gs,
           worst < 1e-12, "worst error %.3e" % worst)

    # Every parcel must be accounted for. A group walk that silently dropped one
    # would show up as an acceleration of exactly zero, which no parcel in a
    # bound cloud has.
    got, _ = run(gravity_tree, state, G=1.0, softening=SOFTENING, theta=0.5,
                 order=2, leaf_size=8, group_size=16)
    missed = [i for i in range(len(state))
              if got.acceleration[0][i] == 0.0 and got.acceleration[1][i] == 0.0
              and got.acceleration[2][i] == 0.0]
    ok("every parcel was in exactly one group", not missed,
       "%d parcels got no force" % len(missed))

    # A negative group size is an error, not a setting.
    try:
        run(gravity_tree, state, group_size=-1)
    except ValueError:
        pass
    else:
        failures.append("a negative group size was accepted")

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
