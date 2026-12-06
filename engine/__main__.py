"""Run a scenario and print what produced the numbers.

    python -m engine engine/scenarios/two_body.json --ticks 628
    python -m engine engine/scenarios/plummer.json --ticks 4 --ledger
    python -m engine engine/scenarios/plummer.json --ticks 4 --check-error
    python -m engine engine/scenarios/plummer.json --ticks 20 --snapshot run.json
    python -m engine --resume run.json --ticks 20
"""

import argparse
import sys
import time

from . import snapshot as snapshot_module
from .engine import Engine
from .scenario import read


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("scenario", nargs="?",
                        help="a scenario file; omit it with --resume")
    parser.add_argument("--resume", metavar="PATH",
                        help="resume a run from a snapshot instead of starting "
                             "one from a scenario")
    parser.add_argument("--snapshot", metavar="PATH",
                        help="after running, save the exact state to PATH, to "
                             "resume later with --resume")
    parser.add_argument("--ticks", type=int, default=1, help="how many ticks to run")
    parser.add_argument("--ledger", action="store_true",
                        help="print every part of the ledger, first and last")
    parser.add_argument("--check-error", action="store_true",
                        help="after the run, check every approximating plugin "
                             "against its own declared reference on a random "
                             "sample (engine.sample_error)")
    parser.add_argument("--check-sample", type=int, default=32,
                        help="how many parcels --check-error samples (default 32)")
    parser.add_argument("--check-seed", type=int, default=0,
                        help="the seed --check-error samples with (default 0)")
    args = parser.parse_args(argv)
    if (args.scenario is None) == (args.resume is None):
        parser.error("give a scenario or --resume, and not both")

    if args.resume is not None:
        engine = snapshot_module.load(args.resume)
        print("resumed from             %s, at tick %d" % (args.resume, engine.tick))
        print()
    else:
        scenario = read(args.scenario)
        state = scenario.state()
        adaptive = scenario.adaptive() or {}
        engine = Engine(state, scenario.load_plugins(), scenario.tick_duration,
                        scenario_name=scenario.name, **adaptive)

        tuning = scenario.tuning()
        if tuning is not None:
            result = engine.tune_parameter(**tuning)
            print("tuned                    %s.%s = %s (rms %.3e, %s, %d tried)"
                  % (tuning["plugin_name"], tuning["parameter"], result["parameter_value"],
                     result["rms"], "met" if result["met"] else "NOT MET",
                     result["tried"]))
            print()

    if args.ledger:
        print("The ledger as the run began")
        print(engine.first_ledger.report())
        print()

    began = time.perf_counter()
    engine.run(args.ticks)
    seconds = time.perf_counter() - began

    print(engine.describe())
    print("wall seconds            %.3f" % seconds)
    if args.check_error:
        reports = engine.sample_error(args.check_sample, args.check_seed)
        if not reports:
            print("self-check              no plugin here approximates; "
                  "nothing to check")
        for report in reports:
            print("self-check              %s: rms %.3e, worst %.3e on parcel %s, "
                  "over %d parcels"
                  % (report["plugin"], report["rms"], report["worst"],
                     report["worst_parcel"], report["sample_size"]))
    if args.ledger:
        print()
        print("The ledger now")
        print(engine.read_ledger().report())
        print()
        print("Drift, part by part")
        drift = engine.drift()
        width = max(len(k) for k in drift)
        for key in sorted(drift, key=lambda k: -abs(drift[k])):
            print("%-*s  %+.3e" % (width, key, drift[key]))
    if args.snapshot:
        snapshot_module.save(engine, args.snapshot)
        print()
        print("snapshot written to      %s, at tick %d" % (args.snapshot, engine.tick))
    return 0


if __name__ == "__main__":
    sys.exit(main())
