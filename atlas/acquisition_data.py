"""Pinned AME2020 population and deterministic acquisition-study partitions."""

import hashlib
import platform
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from analysis import binding_energy

from .datasets import AME, _read_manifest, _verified_bytes


PROTOCOL = "babe-acq-v1"
PARTITIONS = ("training", "development", "final")
START_COUNT = 24
BUDGET = 32


class Coordinate(NamedTuple):
    z: int
    n: int


@dataclass(frozen=True)
class Partition:
    name: str
    pool: tuple[Coordinate, ...]
    scoring: tuple[Coordinate, ...]


@dataclass(frozen=True)
class AcquisitionDataset:
    manifest: dict
    partitions: dict[str, Partition]
    _targets: dict[Coordinate, float]

    def targets_for(self, partition: Partition):
        """Evaluator-only targets for one partition. Pass policies coordinates instead."""
        if self.partitions.get(partition.name) != partition:
            raise ValueError(f"Unknown acquisition partition: {partition.name}")
        return {key: self._targets[key] for key in (*partition.pool, *partition.scoring)}


def order_key(kind: str, *fields: int) -> str:
    """Canonical protocol hash for one chain, coordinate or episode."""
    if any(type(field) is not int or field < 0 for field in fields):
        raise ValueError("Protocol hash fields must be unsigned integers")
    text = "|".join((PROTOCOL, kind, *map(str, fields)))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _partition(chains: dict[int, list[Coordinate]]) -> dict[str, Partition]:
    grouped = {name: ([], []) for name in PARTITIONS}
    for index, z in enumerate(sorted(chains, key=lambda z: (order_key("chain", z), z))):
        residue = index % 5
        name = "training" if residue < 3 else PARTITIONS[residue - 2]
        pool, scoring = grouped[name]
        ordered = sorted(chains[z], key=lambda c: (order_key("score", *c), c))
        for position, coordinate in enumerate(ordered):
            destination = scoring if position % 4 == 0 else pool
            destination.append(coordinate)
    return {
        name: Partition(name, tuple(sorted(pool)), tuple(sorted(scoring)))
        for name, (pool, scoring) in grouped.items()
    }


def load_acquisition(root: Path) -> AcquisitionDataset:
    """Build the frozen population without fitting to or scoring hidden labels."""
    entries = _read_manifest(root)
    content = _verified_bytes(root, AME, entries)
    digest = entries[AME]["sha256"]
    if digest != binding_energy.SHA256:
        raise ValueError("AME2020 manifest checksum differs from the protocol input")
    excluded = {"mass_below_16": [], "no_experimental_binding": [], "small_chain": []}
    chains: dict[int, list[Coordinate]] = {}
    targets = {}
    seen = set()
    for line in content.decode("ascii", errors="replace").splitlines():
        row = binding_energy.parse_line(line)
        if row is None:
            continue
        z, n, a, _, binding_per_nucleon, _, measured = row
        key = Coordinate(z, n)
        if key in seen:
            raise ValueError(f"Duplicate ground-state coordinates: {key}")
        seen.add(key)
        if a < 16:
            excluded["mass_below_16"].append(key)
        elif not measured:
            excluded["no_experimental_binding"].append(key)
        else:
            chains.setdefault(z, []).append(key)
            targets[key] = a * binding_per_nucleon / 1000
    small_chains = [z for z, chain in chains.items() if len(chain) < 8]
    for z in small_chains:
        for key in chains.pop(z):
            excluded["small_chain"].append(key)
            del targets[key]
    partitions = _partition(chains)
    manifest = {
        "protocol": PROTOCOL,
        "input_sha256": digest,
        "python_version": platform.python_version(),
        "input_rows": len(seen),
        "eligible_rows": len(targets),
        "excluded": {reason: sorted(rows) for reason, rows in excluded.items()},
        "partitions": {
            name: {"pool": part.pool, "scoring": part.scoring,
                   "chains": sorted({key.z for key in part.scoring})}
            for name, part in partitions.items()
        },
    }
    return AcquisitionDataset(manifest, partitions, targets)


def starting_coordinates(partition: Partition, seed: int) -> tuple[Coordinate, ...]:
    """Select the fixed starting set only if the coordinate support is sufficient."""
    if len(partition.pool) < START_COUNT + BUDGET:
        raise ValueError(f"Insufficient acquisition pool in {partition.name}")
    if partition.name in ("development", "final") and len({c.z for c in partition.scoring}) < 8:
        raise ValueError(f"Insufficient scoring chains in {partition.name}")
    coordinates = tuple(sorted(partition.pool, key=lambda c: (order_key("start", seed, *c), c))
                        [:START_COUNT])
    if not has_design_rank(coordinates):
        raise ValueError(f"Starting design lacks full rank in {partition.name} for seed {seed}")
    return coordinates


def design_rank(coordinates) -> int:
    """Count resolved singular values after normalizing the design columns."""
    import numpy as np

    design = np.array([binding_energy.design(*key) for key in coordinates], dtype=float)
    if not len(design):
        return 0
    norms = np.linalg.norm(design, axis=0)
    if np.any(norms == 0):
        return 0
    singular_values = np.linalg.svd(design / norms, compute_uv=False)
    return int(np.count_nonzero(singular_values > 1e-10 * singular_values[0]))


def has_design_rank(coordinates) -> bool:
    return design_rank(coordinates) == 5
