#!/usr/bin/env python3
"""Build deterministic two-layer CrI3 geometries from reviewed source data.

The output is a JSON manifest written to stdout.  No magnetic labels or
energies are copied into the geometry records.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ANCHORS = ROOT / "data" / "materials" / "cri3_anchors.json"
DEFAULT_MONOLAYER = ROOT / "data" / "materials" / "cri3_monolayer.json"
ANCHOR_SCHEMA = "babe-cri3-anchors/1"
MONOLAYER_SCHEMA = "babe-cri3-monolayer/1"
WANG_CONSTRUCTION_BASIS = [[6.867, 0.0, 0.0], [-3.4335, 5.9469964478, 0.0]]


class GeometryError(ValueError):
    """Invalid or incomplete geometry input."""


def _number(value: Any, label: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise GeometryError(f"{label} must be a finite number") from exc
    if not math.isfinite(result):
        raise GeometryError(f"{label} must be a finite number")
    return result


def _vector(value: Any, length: int, label: str) -> list[float]:
    if not isinstance(value, list) or len(value) != length:
        raise GeometryError(f"{label} must contain {length} numbers")
    return [_number(item, f"{label}[{index}]") for index, item in enumerate(value)]


def _cell(value: Any, label: str) -> list[list[float]]:
    if not isinstance(value, list) or len(value) != 3:
        raise GeometryError(f"{label} must be a 3x3 row-vector cell")
    cell = [_vector(row, 3, f"{label}[{index}]") for index, row in enumerate(value)]
    # This builder preserves the source's in-plane vectors and places the
    # output vacuum along Cartesian z, so reject cells with a tilted slab axis.
    tolerance = 1e-10
    if any(abs(cell[row][2]) > tolerance for row in (0, 1)):
        raise GeometryError(f"{label} must have in-plane vectors in z=0")
    if abs(cell[2][0]) > tolerance or abs(cell[2][1]) > tolerance or cell[2][2] <= 0:
        raise GeometryError(f"{label} must have a positive, z-aligned third vector")
    cross_z = cell[0][0] * cell[1][1] - cell[0][1] * cell[1][0]
    if abs(cross_z) <= tolerance:
        raise GeometryError(f"{label} has degenerate in-plane vectors")
    return cell


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise GeometryError(f"cannot read {label} file {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise GeometryError(f"invalid JSON in {label} file {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise GeometryError(f"{label} must be a JSON object")
    return value


def _fraction_pair(value: Any, label: str) -> tuple[Fraction, Fraction]:
    if not isinstance(value, list) or len(value) != 2:
        raise GeometryError(f"{label} must contain two fractional coordinates")
    try:
        pair = (Fraction(str(value[0])), Fraction(str(value[1])))
    except (ValueError, ZeroDivisionError) as exc:
        raise GeometryError(f"{label} must contain rational coordinates") from exc
    return pair


def _round_nearest_integer(value: float) -> int:
    # Deterministic nearest integer with half ties away from zero.
    if value >= 0:
        return math.floor(value + 0.5)
    return math.ceil(value - 0.5)


def build_manifest(
    anchors: dict[str, Any], monolayer: dict[str, Any], spacing_angstrom: float, vacuum_angstrom: float
) -> dict[str, Any]:
    if anchors.get("schema") != ANCHOR_SCHEMA:
        raise GeometryError(f"anchors schema must be {ANCHOR_SCHEMA}")
    if anchors.get("material") != "CrI3" or anchors.get("layer_count") != 2:
        raise GeometryError("anchors must describe a two-layer CrI3 system")
    if monolayer.get("schema") != MONOLAYER_SCHEMA:
        raise GeometryError(f"monolayer schema must be {MONOLAYER_SCHEMA}")
    mono_source = monolayer.get("source")
    if mono_source != "S-0028":
        raise GeometryError("the Wang construction requires the reviewed S-0028 monolayer")

    source_cell = _cell(monolayer.get("cell_angstrom"), "monolayer cell_angstrom")
    if source_cell[:2] != WANG_CONSTRUCTION_BASIS:
        raise GeometryError("the Wang construction requires the reviewed in-plane basis and orientation")
    c_source = source_cell[2][2]
    raw_atoms = monolayer.get("atoms")
    if not isinstance(raw_atoms, list):
        raise GeometryError("monolayer atoms must be a list")

    atoms: list[dict[str, Any]] = []
    for index, item in enumerate(raw_atoms):
        if not isinstance(item, dict):
            raise GeometryError(f"monolayer atoms[{index}] must be an object")
        element = item.get("element")
        if element not in ("Cr", "I"):
            raise GeometryError(f"monolayer atoms[{index}].element must be Cr or I")
        frac = _vector(item.get("fractional"), 3, f"monolayer atoms[{index}].fractional")
        atoms.append({"element": element, "fractional": frac})
    if len(atoms) != 8 or sum(atom["element"] == "Cr" for atom in atoms) != 2 or sum(
        atom["element"] == "I" for atom in atoms
    ) != 6:
        raise GeometryError("monolayer geometry must contain exactly 2 Cr and 6 I atoms")

    spacing_angstrom = _number(spacing_angstrom, "spacing_angstrom")
    vacuum_angstrom = _number(vacuum_angstrom, "vacuum_angstrom")
    if spacing_angstrom <= 0 or vacuum_angstrom <= 0:
        raise GeometryError("spacing and vacuum must be positive")

    cr_z_reference = next(atom["fractional"][2] for atom in atoms if atom["element"] == "Cr")
    for atom in atoms:
        delta = atom["fractional"][2] - cr_z_reference
        atom["z_offset_angstrom"] = (delta - _round_nearest_integer(delta)) * c_source
    # Recenter exactly on the mean Cr plane after unwrapping around it.
    cr_offsets = [atom["z_offset_angstrom"] for atom in atoms if atom["element"] == "Cr"]
    cr_offset_mean = sum(cr_offsets) / len(cr_offsets)
    for atom in atoms:
        atom["z_offset_angstrom"] -= cr_offset_mean

    z_min = min(atom["z_offset_angstrom"] for atom in atoms)
    z_max = max(atom["z_offset_angstrom"] for atom in atoms)
    slab_thickness = z_max - z_min
    lower_center = -spacing_angstrom / 2.0
    upper_center = spacing_angstrom / 2.0
    lower_interval = (lower_center + z_min, lower_center + z_max)
    upper_interval = (upper_center + z_min, upper_center + z_max)
    if lower_interval[1] >= upper_interval[0]:
        raise GeometryError("the two CrI3 slabs overlap at the requested Cr-plane spacing")

    cell_z = slab_thickness + spacing_angstrom + vacuum_angstrom
    output_cell = [source_cell[0][:], source_cell[1][:], [0.0, 0.0, cell_z]]
    z_center_shift = cell_z / 2.0 - (lower_interval[0] + upper_interval[1]) / 2.0
    lower_interval = (lower_interval[0] + z_center_shift, lower_interval[1] + z_center_shift)
    upper_interval = (upper_interval[0] + z_center_shift, upper_interval[1] + z_center_shift)
    if lower_interval[1] >= upper_interval[0]:
        raise GeometryError("periodic cell construction caused slab overlap")
    periodic_gap = lower_interval[0] + cell_z - upper_interval[1]
    if periodic_gap <= 0:
        raise GeometryError("the two layers overlap across the periodic z boundary")

    raw_anchors = anchors.get("anchors")
    if not isinstance(raw_anchors, list) or not raw_anchors:
        raise GeometryError("anchors must be a non-empty list")
    built_anchors = []
    seen_ids: set[str] = set()
    for anchor in raw_anchors:
        if not isinstance(anchor, dict):
            raise GeometryError("each anchor must be an object")
        anchor_id = anchor.get("id")
        if not isinstance(anchor_id, str) or not anchor_id or anchor_id in seen_ids:
            raise GeometryError("anchor ids must be non-empty and unique")
        seen_ids.add(anchor_id)
        registries = anchor.get("registries")
        if not isinstance(registries, list):
            raise GeometryError(f"anchor {anchor_id} registries must be a list")
        matches = [
            registry
            for registry in registries
            if isinstance(registry, dict)
            and registry.get("source") == "S-0026"
            and registry.get("frame") == "upper-from-unshifted"
        ]
        if len(matches) != 1:
            raise GeometryError(
                f"anchor {anchor_id} needs exactly one Wang upper-from-unshifted registry"
            )
        registry = matches[0]
        shift_fraction = _fraction_pair(registry.get("shift"), f"anchor {anchor_id} shift")
        shift = [float(shift_fraction[0]), float(shift_fraction[1])]
        output_atoms = []
        layer_indices: dict[str, int] = {"lower": 0, "upper": 1}
        for layer_name, layer_index, xy_shift, center in (
            ("lower", 0, (0.0, 0.0), lower_center + z_center_shift),
            ("upper", 1, (shift[0], shift[1]), upper_center + z_center_shift),
        ):
            for atom in atoms:
                x = (atom["fractional"][0] + xy_shift[0]) % 1.0
                y = (atom["fractional"][1] + xy_shift[1]) % 1.0
                z_angstrom = center + atom["z_offset_angstrom"]
                z_fractional = z_angstrom / cell_z
                cartesian = [
                    x * output_cell[0][axis] + y * output_cell[1][axis] + z_fractional * output_cell[2][axis]
                    for axis in range(3)
                ]
                output_atoms.append(
                    {
                        "element": atom["element"],
                        "layer": layer_name,
                        "layer_index": layer_index,
                        "fractional": [x, y, z_fractional],
                        "cartesian_angstrom": cartesian,
                    }
                )
        built_anchors.append(
            {
                "id": anchor_id,
                "motif": anchor.get("motif"),
                "cell_angstrom": output_cell,
                "layer_indices": layer_indices,
                "atoms": output_atoms,
                "provenance": {
                    "monolayer_source": mono_source,
                    "monolayer_cell_angstrom": source_cell,
                    "registry_source": registry["source"],
                    "registry_frame": registry["frame"],
                    "registry_shift_fractional": [str(shift_fraction[0]), str(shift_fraction[1])],
                    "registry_shift_applied_to": "upper_layer",
                    "spacing_angstrom": spacing_angstrom,
                    "spacing_definition": "mean Cr plane to mean Cr plane",
                    "vacuum_angstrom": vacuum_angstrom,
                    "vacuum_definition": "empty z gap between the top of the upper slab and the bottom of its periodic image",
                    "z_unwrap": "each atom unwrapped to the nearest periodic image of the first Cr site; mean Cr plane recentered to zero",
                    "z_centering": "bilayer slab envelope centered in output z cell",
                },
            }
        )

    return {
        "schema": "babe-cri3-geometry-manifest/1",
        "material": "CrI3",
        "layer_count": 2,
        "spacing_angstrom": spacing_angstrom,
        "vacuum_angstrom": vacuum_angstrom,
        "common_cell_angstrom": output_cell,
        "anchors": built_anchors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--anchors", type=Path, default=DEFAULT_ANCHORS)
    parser.add_argument("--monolayer", type=Path, default=DEFAULT_MONOLAYER)
    parser.add_argument("--spacing", type=float, required=True, help="mean Cr-plane spacing in Å")
    parser.add_argument("--vacuum", type=float, required=True, help="empty periodic z gap outside slabs in Å")
    args = parser.parse_args(argv)
    if not math.isfinite(args.spacing) or args.spacing <= 0:
        parser.error("--spacing must be a finite positive number in Å")
    if not math.isfinite(args.vacuum) or args.vacuum <= 0:
        parser.error("--vacuum must be a finite positive number in Å")
    try:
        manifest = build_manifest(
            _read_json(args.anchors, "anchors"),
            _read_json(args.monolayer, "monolayer"),
            args.spacing,
            args.vacuum,
        )
    except GeometryError as exc:
        print(f"cri3_geometry: {exc}", file=sys.stderr)
        return 2
    json.dump(manifest, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
