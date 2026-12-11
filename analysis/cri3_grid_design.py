"""Explore buffered periodic holdout capacity without reading magnetic labels."""

import argparse
import itertools
import json
import math
import random

from analysis.cri3_geometry import DEFAULT_MONOLAYER, _read_json

PERIOD = 6
ANCHORS = frozenset({(4, 2), (2, 0)})
GRID = frozenset(itertools.product(range(PERIOD), repeat=2))
IDENTITY = (1, 0, 0, 1)


def _apply(matrix, point):
    a, b, c, d = matrix
    u, v = point
    return a * u + b * v, c * u + d * v


def _periodic_distance(left, right, period=PERIOD):
    delta = abs(left - right) % period
    return min(delta, period - delta)


def guard(points):
    """All grid nodes within one grid step of points, including points."""
    return frozenset(x for x in GRID if any(
        max(_periodic_distance(x[0], y[0]), _periodic_distance(x[1], y[1])) <= 1
        for y in points
    ))


def structural_candidates(monolayer, xy_tolerance=2e-7, z_tolerance_angstrom=2e-6):
    """Find in-plane isometries of this decorated monolayer, not solver symmetries."""
    cell = monolayer["cell_angstrom"]
    a1, a2 = cell[0][:2], cell[1][:2]
    c_length = cell[2][2]
    atoms = [(a["element"], *a["fractional"]) for a in monolayer["atoms"]]
    reference = next(atom for atom in atoms if atom[0] == "Cr")

    def cart(point):
        x, y = point
        return x * a1[0] + y * a2[0], x * a1[1] + y * a2[1]

    def norm(point):
        return sum(t * t for t in cart(point))

    def wrap(value):
        return (value + .5) % 1 - .5

    result = []
    for matrix in itertools.product(range(-2, 3), repeat=4):
        a, b, c, d = matrix
        if abs(a * d - b * c) != 1:
            continue
        if not all(math.isclose(norm(point), norm(_apply(matrix, point)), rel_tol=1e-8)
                   for point in [(1, 0), (0, 1), (1, 1)]):
            continue
        rx, ry = _apply(matrix, reference[1:3])
        for target in atoms:
            if target[0] != reference[0] or abs(wrap(target[3] - reference[3]) * c_length) > z_tolerance_angstrom:
                continue
            dx, dy = wrap(target[1] - rx), wrap(target[2] - ry)
            permutation = []
            max_xy_residual = max_z_residual = 0.0
            for element, x, y, z in atoms:
                u, v = _apply(matrix, (x, y))
                matches = [
                    i for i, (other, ox, oy, oz) in enumerate(atoms)
                    if element == other and abs(wrap(u + dx - ox)) <= xy_tolerance
                    and abs(wrap(v + dy - oy)) <= xy_tolerance
                    and abs(wrap(z - oz) * c_length) <= z_tolerance_angstrom
                ]
                if len(matches) != 1:
                    break
                match = matches[0]
                permutation.append(match)
                _, ox, oy, oz = atoms[match]
                max_xy_residual = max(max_xy_residual, abs(wrap(u + dx - ox)), abs(wrap(v + dy - oy)))
                max_z_residual = max(max_z_residual, abs(wrap(z - oz) * c_length))
            if len(set(permutation)) == len(atoms):
                result.append({"matrix": matrix, "offset_fractional": (dx, dy),
                               "site_permutation_zero_based": permutation,
                               "max_xy_residual_fractional": max_xy_residual,
                               "max_z_residual_angstrom": max_z_residual})
    return result


def _group_tiles(matrices):
    tiles = [
        frozenset({(u, v), (u + 1, v), (u, v + 1), (u + 1, v + 1)})
        for u, v in itertools.product(range(0, PERIOD, 2), repeat=2)
    ]
    tile_for = {p: i for i, tile in enumerate(tiles) for p in tile}
    root = list(range(len(tiles)))

    def find(i):
        while i != root[i]:
            i = root[i]
        return i

    for matrix, point in itertools.product(matrices, sorted(GRID)):
        peer = tuple(v % PERIOD for v in _apply(matrix, point))
        p, q = find(tile_for[point]), find(tile_for[peer])
        root[q] = p
    combined = {}
    for i, tile in enumerate(tiles):
        combined.setdefault(find(i), set()).update(tile)
    return sorted((frozenset(tile) for tile in combined.values()), key=lambda tile: sorted(tile))


def feasibility(matrices, seed=11012):
    """Report one eight-point candidate allocation, or a capacity shortfall."""
    groups = _group_tiles(matrices)
    allocations = []
    for first, second in itertools.combinations(groups, 2):
        test = first | second
        if len(test) != 8:
            continue
        excluded = guard(test)
        if not ANCHORS.isdisjoint(excluded):
            continue
        # A guard node in a symmetry group excludes its whole group. Because
        # groups were also merged with spatial tiles, this is conservative.
        eligible = frozenset().union(*(group for group in groups if group.isdisjoint(excluded)))
        # Identity-only design excludes guard nodes, not their entire tiles.
        if all(matrix == IDENTITY for matrix in matrices):
            eligible = GRID - excluded
        if len(eligible) >= 8 and ANCHORS <= eligible:
            allocations.append((first, second, eligible))
    sample = None
    if allocations:
        rng = random.Random(seed)
        first, second, eligible = rng.choice(allocations)
        training = ANCHORS | frozenset(rng.sample(sorted(eligible - ANCHORS), 6))
        sample = {"held_out_groups": [sorted(first), sorted(second)],
                  "development": sorted(training), "eligible_development_capacity": len(eligible)}
    return {"tile_orbit_sizes": [len(group) for group in groups],
            "feasible_allocations": len(allocations), "example_only": sample}


def rotation_closed_patches(period, matrices, seed=11012):
    """Try translated 2×2 patches, closing each under every candidate rotation."""
    if period < 6 or period % 3:
        raise ValueError("the grid period must be at least six and divisible by three")
    points = frozenset(itertools.product(range(period), repeat=2))
    anchors = ((2 * period // 3, period // 3), (period // 3, 0))
    orbit_for = {}
    for point in sorted(points):
        if point in orbit_for:
            continue
        orbit = {point}
        pending = [point]
        while pending:
            current = pending.pop()
            for matrix in matrices:
                peer = tuple(v % period for v in _apply(matrix, current))
                if peer not in orbit:
                    orbit.add(peer)
                    pending.append(peer)
        orbit = frozenset(orbit)
        for item in orbit:
            orbit_for[item] = orbit

    def close_under_rotation(items):
        return frozenset().union(*(orbit_for[item] for item in items))

    def buffered(patch):
        adjacent = {((u + dx) % period, (v + dy) % period)
                    for u, v in patch for dx, dy in itertools.product((-1, 0, 1), repeat=2)}
        return close_under_rotation(adjacent)

    patches = sorted({
        close_under_rotation({(u, v), ((u + 1) % period, v),
                              (u, (v + 1) % period), ((u + 1) % period, (v + 1) % period)})
        for u, v in points
    }, key=lambda patch: sorted(patch))
    anchor_orbits = {orbit_for[item] for item in anchors}
    protected = close_under_rotation(anchors)
    options = [(patch, buffered(patch)) for patch in patches]
    best = None
    feasible = 0
    for (first, first_buffer), (second, second_buffer) in itertools.combinations(options, 2):
        if not first.isdisjoint(second) or len(first | second) < 8:
            continue
        excluded = first_buffer | second_buffer
        if not protected.isdisjoint(excluded):
            continue
        eligible = points - excluded
        eligible_orbits = {orbit_for[item] for item in eligible}
        if len(eligible_orbits) < 8 or len(anchor_orbits) != 2:
            continue
        feasible += 1
        key = (len(first | second), -len(eligible_orbits), sorted(first), sorted(second))
        if best is None or key < best[0]:
            best = (key, first, second, eligible, eligible_orbits)
    example = None
    if best is not None:
        _, first, second, eligible, eligible_orbits = best
        rng = random.Random(seed)
        pool = sorted((sorted(orbit) for orbit in eligible_orbits - anchor_orbits))
        development = [*anchors, *(rng.choice(orbit) for orbit in rng.sample(pool, 6))]
        representatives = [
            sorted({min(orbit_for[point]) for point in patch}) for patch in (first, second)
        ]
        example = {
            "held_out_groups": [sorted(first), sorted(second)],
            "held_out_representatives_if_solver_equivalence_verified": representatives,
            "development": sorted(development),
            "eligible_development_capacity": len(eligible),
            "distinct_development_orbit_capacity": len(eligible_orbits),
            "single_point_scf_jobs_before_repeats": 2 * (len(first | second) + len(development)),
            "representative_scf_jobs_if_solver_equivalence_verified": (
                2 * (sum(map(len, representatives)) + len(development))
            ),
        }
    return {"period": period, "feasible_allocations": feasible, "example_only": example}


def report(seed=11012):
    monolayer = _read_json(DEFAULT_MONOLAYER, "monolayer")
    candidates = structural_candidates(monolayer)
    matrices = sorted({item["matrix"] for item in candidates})
    return {
        "schema": "babe-cri3-grid-design/1",
        "evidence": "design-diagnostic-only",
        "seed": seed,
        "coordinate_index_denominator": PERIOD,
        "structural_candidate_tolerance": {"xy_fractional": 2e-7, "z_angstrom": 2e-6},
        "structural_candidates": candidates,
        "identity_only": feasibility([IDENTITY], seed),
        "conditional_on_all_structural_candidates": feasibility(matrices, seed),
        "rotation_closed_patch_alternatives": [rotation_closed_patches(period, matrices, seed)
                                                for period in (6, 9)],
        "requires_solver_symmetry_audit": True,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=11012)
    args = parser.parse_args(argv)
    print(json.dumps(report(args.seed), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
