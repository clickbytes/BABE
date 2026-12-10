"""Replay acquisition policies against sealed targets."""

import argparse
import hashlib
import json
import math
import platform
import random
import statistics
from dataclasses import asdict, dataclass
from pathlib import Path

from analysis.binding_energy import formula

from .acquisition_data import load_acquisition, order_key, starting_coordinates
from .acquisition_policy import (
    fit,
    learned_choice,
    predict,
    random_choice,
    reinforce_update,
    training_action,
    uncertainty_choice,
)
from .fileio import atomic_write

NUMERICAL_FLOOR_MEV = 1e-8


@dataclass(frozen=True)
class Episode:
    actions: tuple
    chain_curves: dict


class EpisodeError(ValueError):
    def __init__(self, partition, seed, step, policy, actions, curves, cause):
        super().__init__(f"{partition} seed {seed}, budget {step}, {policy.__name__}: {cause}")
        self.seed = seed
        self.step = step
        self.partial = Episode(tuple(actions), {z: list(curve) for z, curve in curves.items()})


def random_policy(visible, candidates, seed, step):
    return random_choice(candidates, seed)


def evaluate_episode(partition, targets, start, policy, seed, budget=32):
    """Keep the private ledger and scoring values on the evaluator side."""
    scoring = tuple(sorted(partition.scoring))
    candidates = set(partition.pool) - set(start)
    if (budget < 0 or not scoring or len(set(scoring)) != len(scoring)
            or len(set(start)) != len(start) or not set(start) <= set(partition.pool)
            or set(scoring).intersection(partition.pool) or len(candidates) < budget):
        raise ValueError("Insufficient or inconsistent acquisition population")

    def observed(coordinate):
        value = targets[coordinate]
        if not math.isfinite(value):
            raise ValueError(f"Nonfinite target for {coordinate}")
        return value

    visible = {coordinate: observed(coordinate) for coordinate in sorted(start)}
    by_chain = {}
    for index, coordinate in enumerate(scoring):
        by_chain.setdefault(coordinate[0], []).append(index)
    chain_curves = {z: [] for z in by_chain}
    actions = []
    for step in range(budget + 1):
        try:
            estimates = predict(fit(visible), scoring)
            errors = [abs(float(estimate) - observed(coordinate)) for estimate, coordinate in zip(estimates, scoring)]
            if not all(map(math.isfinite, errors)):
                raise ValueError("Nonfinite scoring error")
            for chain, indices in by_chain.items():
                chain_curves[chain].append(statistics.fmean(errors[index] for index in indices))
            if step < budget:
                action = policy(dict(visible), tuple(sorted(candidates)), seed, step)
                if action not in candidates:
                    raise ValueError("Policy selected an unavailable observation")
                visible[action] = observed(action)
                candidates.remove(action)
                actions.append(action)
        except (ValueError, KeyError, ArithmeticError) as error:
            raise EpisodeError(partition.name, seed, step, policy, actions, chain_curves, error) from error
    return Episode(tuple(actions), chain_curves)


def curve_area(curve):
    intervals = len(curve) - 1
    if intervals < 1:
        raise ValueError("A budget curve needs at least one acquisition")
    return (sum(curve[1:-1]) + (curve[0] + curve[-1]) / 2) / intervals


def episode_score(episode):
    return statistics.fmean(curve_area(curve) for curve in episode.chain_curves.values())


BASELINES = {"random": random_policy, "uncertainty": uncertainty_choice}
ROOT = Path(__file__).resolve().parents[1]
REPORT_FORMAT = "babe-atlas-acquisition/1"


def paired_comparison(baseline, challenger):
    """Positive difference means the challenger has the smaller budget error."""
    seeds = sorted(baseline)
    if not seeds or set(seeds) != set(challenger):
        raise ValueError("The comparisons need the same episode seeds")
    chains = sorted(baseline[seeds[0]].chain_curves)
    differences = {z: [] for z in chains}
    seed_means = []
    for seed in seeds:
        left, right = baseline[seed].chain_curves, challenger[seed].chain_curves
        if set(left) != set(chains) or set(right) != set(chains):
            raise ValueError("The comparisons need the same scoring chains")
        seed_difference = []
        for chain in chains:
            if len(left[chain]) != len(right[chain]):
                raise ValueError("The comparisons need the same budget")
            value = curve_area(left[chain]) - curve_area(right[chain])
            differences[chain].append(value)
            seed_difference.append(value)
        seed_means.append(statistics.fmean(seed_difference))
    per_chain = [statistics.fmean(differences[chain]) for chain in chains]
    generator = random.Random(8457)
    replicates = sorted(statistics.fmean(generator.choices(per_chain, k=len(chains))) for _ in range(10_000))

    def percentile(fraction):
        index = (len(replicates) - 1) * fraction
        lower = int(index)
        return replicates[lower] + (index - lower) * (replicates[lower + 1] - replicates[lower])

    mean = statistics.fmean(per_chain)
    agreeing = sum(value * mean > 0 for value in seed_means)
    interval = [percentile(0.025), percentile(0.975)]
    return {
        "difference_mev": mean, "conditional_interval_mev": interval,
        "paired_seed_count": len(seeds), "scoring_chain_count": len(chains),
        "agreeing_seeds": agreeing, "seed_range_mev": [min(seed_means), max(seed_means)],
        "seed_median_mev": statistics.median(seed_means),
    }


def development_decision(comparison):
    low, high = comparison["conditional_interval_mev"]
    proceed = (low > NUMERICAL_FLOOR_MEV or high < -NUMERICAL_FLOOR_MEV) and comparison["agreeing_seeds"] >= 16
    return ("proceed" if proceed else "stop",
            "uncertainty" if proceed and comparison["difference_mev"] > 0 else "random")


def final_decision(comparison):
    low, high = comparison["conditional_interval_mev"]
    if low > NUMERICAL_FLOOR_MEV:
        return "learned advantage"
    if high < -NUMERICAL_FLOOR_MEV:
        return "baseline advantage"
    return "no detected advantage"


def stored_episodes(rows, starts, partition, random_trace=False):
    expected_seeds = range(100, 120)
    if {int(seed) for seed in rows} != set(expected_seeds) or len(rows) != len(expected_seeds):
        raise ValueError("Report has missing or extra episode seeds")
    pool = {tuple(coordinate) for coordinate in partition["pool"]}
    chains = set(partition["chains"])
    episodes = {}
    for seed, row in rows.items():
        number = int(seed)
        actions = tuple(tuple(action) for action in row["actions"])
        curves = {int(chain): curve for chain, curve in row["chain_curves"].items()}
        candidates = pool - {tuple(coordinate) for coordinate in starts[str(number)]}
        if (len(actions) != 32 or len(set(actions)) != 32
                or any(len(action) != 2 or any(type(value) is not int for value in action) for action in actions)
                or not set(actions) <= candidates or set(curves) != chains
                or any(len(curve) != 33 or not all(math.isfinite(x) and x >= 0 for x in curve)
                       for curve in curves.values())):
            raise ValueError(f"Incomplete or invalid stored episode {seed}")
        if random_trace:
            ordered = sorted(candidates, key=lambda c: (order_key("random", number, *c), c))
            if actions != tuple(ordered[:32]):
                raise ValueError(f"Incorrect random reveal order for seed {seed}")
        episodes[number] = Episode(actions, curves)
    return episodes


def review_development(report):
    stage = report["development"]
    if stage["decision"] == "inconclusive":
        raise ValueError("An inconclusive report has no complete comparison to verify")
    traces = stage["completed"]
    expected_seeds = range(100, 120)
    expected_checks = {(seed, policy) for seed in expected_seeds for policy in BASELINES}
    checks = [(row["seed"], row["policy"]) for row in stage["isolation_checks"]]
    if set(checks) != expected_checks or len(checks) != len(expected_checks):
        raise ValueError("Report has missing or extra isolation checks")
    starts = report["starts"]["development"]
    partition = report["manifest"]["partitions"]["development"]
    baseline_episodes = stored_episodes(traces["random"], starts, partition, random_trace=True)
    candidate_episodes = stored_episodes(traces["uncertainty"], starts, partition)
    for seed in expected_seeds:
        left, right = baseline_episodes[seed].chain_curves, candidate_episodes[seed].chain_curves
        if any(left[chain][0] != right[chain][0] for chain in left):
            raise ValueError(f"Policies disagree at the common start of episode {seed}")
    comparison = paired_comparison(baseline_episodes, candidate_episodes)
    decision, baseline = development_decision(comparison)
    if (comparison != stage["comparison"] or decision != stage["decision"] or baseline != stage["baseline"]):
        raise ValueError("Recorded development decision differs from the stored curves")
    return comparison


def prepare(root):
    import numpy

    dataset = load_acquisition(root)
    matrix = {}
    for name, seeds in (("training", range(100)), ("development", range(100, 120)), ("final", range(200, 220))):
        matrix[name] = {seed: starting_coordinates(dataset.partitions[name], seed) for seed in seeds}
    protocol = root / "docs" / "ATLAS_ACQUISITION_PROTOCOL.md"
    dependencies = numpy.__config__.CONFIG.get("Build Dependencies", {})
    runtime = {"python": platform.python_version(), "numpy": numpy.__version__}
    for name in ("blas", "lapack"):
        details = dependencies.get(name, {})
        runtime[name] = {field: details.get(field) for field in ("name", "version")}
    return {"protocol_sha256": hashlib.sha256(protocol.read_bytes()).hexdigest(),
            "runtime": runtime,
            "manifest": dataset.manifest, "starts": matrix}


def ledger_sha256(dataset, partition_name):
    partition = dataset.partitions[partition_name]
    rows = sorted(dataset.targets_for(partition).items())
    return hashlib.sha256(json.dumps(rows, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def isolation_check(partition, targets, start, policy, seed, budget=32):
    """Challenge the policy with different targets outside its reveal history."""
    def trace(ledger):
        fingerprints = []

        def capture(visible, candidates, episode_seed, step):
            payload = (sorted(visible.items()), candidates, episode_seed, step)
            fingerprints.append(hashlib.sha256(json.dumps(payload).encode()).hexdigest())
            return policy(visible, candidates, episode_seed, step)

        return evaluate_episode(partition, ledger, start, capture, seed, budget), fingerprints

    def changed(coordinate, value):
        z, n = coordinate
        return value * -1 + ((97 * z + 53 * n) % 211)

    original, expected_inputs = trace(targets)
    scoring_changed = dict(targets)
    for coordinate in partition.scoring:
        scoring_changed[coordinate] = changed(coordinate, targets[coordinate])
    challenged, inputs = trace(scoring_changed)
    if original.actions != challenged.actions or inputs != expected_inputs:
        raise ValueError(f"{policy.__name__} changed actions after altering only scoring targets")
    protected = set(start).union(original.actions[:-1])
    pool_changed = dict(targets)
    for coordinate in set(partition.pool) - protected:
        pool_changed[coordinate] = changed(coordinate, targets[coordinate])
    challenged, inputs = trace(pool_changed)
    if original.actions != challenged.actions or inputs != expected_inputs:
        raise ValueError(f"{policy.__name__} selected a different action while unrevealed targets changed")
    return original


def compare_development(dataset):
    partition = dataset.partitions["development"]
    targets = dataset.targets_for(partition)
    traces = {name: {} for name in BASELINES}
    checks = []
    try:
        for seed in range(100, 120):
            start = starting_coordinates(partition, seed)
            for name, policy in BASELINES.items():
                episode = isolation_check(partition, targets, start, policy, seed)
                checks.append({"policy": name, "seed": seed})
                traces[name][seed] = episode
    except ValueError as error:
        return {"decision": "inconclusive", "failure": str(error), "isolation_checks": checks,
                "partial_episode": asdict(error.partial) if isinstance(error, EpisodeError) else None,
                "completed": serializable_traces(traces)}
    comparison = paired_comparison(traces["random"], traces["uncertainty"])
    decision, baseline = development_decision(comparison)
    return {
        "decision": decision,
        "baseline": baseline,
        "comparison": comparison,
        "isolation_checks": checks,
        "completed": serializable_traces(traces),
    }


class Demonstration:
    """Keep the geometry of the study and replace all target values."""

    def __init__(self, dataset, exact=False):
        self.partitions = dataset.partitions
        self.exact = exact

    def targets_for(self, partition):
        coefficients = (15.0, 17.0, 0.7, 23.0, 11.0)
        return {
            coordinate: formula(coefficients, *coordinate) + (
                0 if self.exact else ((coordinate.z * 113 + coordinate.n * 331) % 37 - 18) / 6
            )
            for coordinate in (*partition.pool, *partition.scoring)
        }


def serializable_traces(traces):
    return {name: {seed: asdict(episode) for seed, episode in episodes.items()}
            for name, episodes in traces.items()}


def train_policy(dataset):
    partition = dataset.partitions["training"]
    targets = dataset.targets_for(partition)
    weights = [0.0] * 4
    for seed in range(100):
        rng = random.Random(seed)
        gradients = []

        def learner(visible, candidates, episode_seed, step):
            action, gradient = training_action(visible, candidates, episode_seed, step, weights, rng)
            gradients.append(gradient)
            return action

        episode = evaluate_episode(partition, targets, starting_coordinates(partition, seed), learner, seed)
        errors = [statistics.fmean(errors_at_budget) for errors_at_budget in zip(*episode.chain_curves.values())]
        rewards = [previous - current for previous, current in zip(errors, errors[1:])]
        weights = reinforce_update(weights, gradients, rewards)
    return [float(weight) for weight in weights]


def compare_final(dataset, baseline, weights):
    partition = dataset.partitions["final"]
    targets = dataset.targets_for(partition)

    def learner(visible, candidates, seed, step):
        return learned_choice(visible, candidates, seed, step, weights)

    policies = {baseline: BASELINES[baseline], "learned": learner}
    traces = {name: {} for name in policies}
    try:
        for seed in range(200, 220):
            start = starting_coordinates(partition, seed)
            for name, policy in policies.items():
                traces[name][seed] = isolation_check(partition, targets, start, policy, seed)
    except ValueError as error:
        return {"decision": "inconclusive", "failure": str(error),
                "partial_episode": asdict(error.partial) if isinstance(error, EpisodeError) else None,
                "completed": serializable_traces(traces)}
    comparison = paired_comparison(traces[baseline], traces["learned"])
    return {"decision": final_decision(comparison), "comparison": comparison,
            "completed": serializable_traces(traces)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    split = commands.add_parser("prepare", help="validate and export coordinates without scoring any targets")
    split.add_argument("--output", type=Path, default=ROOT / "dist" / "atlas-acquisition-split.json")
    development = commands.add_parser("development", help="score the preregistered development comparison")
    development.add_argument("--output", type=Path, required=True)
    demo = commands.add_parser("demo", help="simulate development with synthetic targets")
    demo.add_argument("--output", type=Path, default=ROOT / "dist" / "atlas-acquisition-demo.json")
    demo.add_argument("--exact", action="store_true", help="use exact model targets to test numerical resolution")
    review = commands.add_parser("review", help="recompute the development decision from a saved report")
    review.add_argument("report", type=Path)
    train = commands.add_parser("train", help="train the candidate only after a positive development gate")
    train.add_argument("development_report", type=Path)
    train.add_argument("--output", type=Path, required=True)
    final = commands.add_parser("final", help="evaluate the frozen candidate and baseline")
    final.add_argument("frozen_policy", type=Path)
    final.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "review":
        try:
            loaded = json.loads(args.report.read_text(encoding="utf-8"))
            print(json.dumps(review_development(loaded), indent=2, sort_keys=True))
        except (OSError, ValueError, KeyError, TypeError) as error:
            parser.exit(1, f"Atlas acquisition: {error}\n")
        return
    report = prepare(ROOT)
    report["format"] = REPORT_FORMAT
    files = [*sorted(Path(__file__).parent.glob("acquisition*.py")), ROOT / "analysis" / "binding_energy.py",
             ROOT / "pyproject.toml"]
    report["code_sha256"] = {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                             for path in files}

    def predecessor(path):
        content = path.read_bytes()
        earlier = json.loads(content)
        if earlier.get("format") != REPORT_FORMAT:
            raise ValueError(f"{path} has an unsupported acquisition report format")
        if earlier.get("synthetic"):
            raise ValueError(f"{path} contains a synthetic demonstration")
        for key in ("protocol_sha256", "code_sha256", "manifest", "starts", "runtime"):
            if json.dumps(earlier.get(key), sort_keys=True) != json.dumps(report.get(key), sort_keys=True):
                raise ValueError(f"{path} has incompatible {key}")
        return earlier, hashlib.sha256(content).hexdigest()

    try:
        if args.command == "demo":
            report["synthetic"] = True
            dataset = Demonstration(load_acquisition(ROOT), exact=args.exact)
            report["target_source"] = "synthetic demonstration"
            report["synthetic_model"] = "exact five-term formula" if args.exact else "five-term formula with fixed perturbations"
            report["development_target_sha256"] = ledger_sha256(dataset, "development")
            report["development"] = compare_development(dataset)
        elif args.command == "development":
            dataset = load_acquisition(ROOT)
            report["target_source"] = "AME2020"
            report["development_target_sha256"] = ledger_sha256(dataset, "development")
            report["development"] = compare_development(dataset)
        elif args.command == "train":
            earlier, digest = predecessor(args.development_report)
            gate = earlier["development"]
            if gate["decision"] != "proceed" or gate["baseline"] not in BASELINES:
                raise ValueError("The development comparison did not open the training stage")
            if earlier.get("target_source") != "AME2020":
                raise ValueError("The development targets must come from the pinned AME2020 data")
            dataset = load_acquisition(ROOT)
            if earlier.get("development_target_sha256") != ledger_sha256(dataset, "development"):
                raise ValueError("Development target ledger differs from AME2020")
            review_development(earlier)
            report["target_source"] = "AME2020"
            report["training_target_sha256"] = ledger_sha256(dataset, "training")
            try:
                weights = train_policy(dataset)
            except EpisodeError as error:
                report["training"] = {"decision": "inconclusive", "development_sha256": digest,
                                      "failure": str(error), "partial_episode": asdict(error.partial)}
            else:
                report["freeze"] = {"development_sha256": digest, "baseline": gate["baseline"],
                                    "weights": weights}
        elif args.command == "final":
            earlier, digest = predecessor(args.frozen_policy)
            frozen = earlier["freeze"]
            weights = frozen["weights"]
            if len(weights) != 4 or not all(map(math.isfinite, weights)):
                raise ValueError("The frozen candidate requires four finite weights")
            dataset = load_acquisition(ROOT)
            if earlier.get("target_source") != "AME2020" or earlier.get("training_target_sha256") != ledger_sha256(dataset, "training"):
                raise ValueError("Training target ledger differs from AME2020")
            report["target_source"] = "AME2020"
            report["freeze_sha256"] = digest
            report["final_target_sha256"] = ledger_sha256(dataset, "final")
            report["final"] = compare_final(dataset, frozen["baseline"], weights)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Atlas acquisition: {error}\n")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(args.output, (json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8"))
    print(args.output.resolve())


if __name__ == "__main__":
    main()
