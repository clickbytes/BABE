#!/usr/bin/env python3
"""Generate deterministic initialization-only QE decks for the CrI3 anchors.

This writes four paired geometry/state decks and their pinned pseudopotentials.
It does not invoke Quantum ESPRESSO or calculate energies.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from analysis.cri3_geometry import (
    DEFAULT_ANCHORS,
    DEFAULT_MONOLAYER,
    GeometryError,
    _read_json,
    build_manifest,
)
from analysis.cri3_replay import load_reference


ROOT = Path(__file__).resolve().parents[1]
SPACING_ANGSTROM = 6.8
VACUUM_ANGSTROM = 15.0
ECUTWFC_RY = 50.0
ECUTRHO_RY = 460.0
STARTING_POLARIZATION = 0.3
SMEARING_WIDTH_RY = 0.01
PLACEHOLDER_HUBBARD_U_EV = 3.0

PSEUDOPOTENTIALS: dict[str, dict[str, Any]] = {
    "Cr": {
        "filename": "Cr.pbesol-spn-kjpaw_psl.1.0.0.UPF",
        "sha256": "b27047229105d47d4621f52b641c21f5de5e57bb5e68c5057f25159277a3f554",
        "source_url": "https://pseudopotentials.quantum-espresso.org/upf_files/Cr.pbesol-spn-kjpaw_psl.1.0.0.UPF",
        "catalog_url": "https://pseudopotentials.quantum-espresso.org/legacy_tables/ps-library/cr",
        "version": "PSlibrary 1.0.0",
        "family": "PAW",
        "functional": "PBEsol",
        "relativity": "scalar-relativistic",
        "valence_electrons": 14,
        "license": "GNU GPL v2 or later; cite A. Dal Corso (2014) and PSlibrary 1.0.0",
    },
    "I": {
        "filename": "I.pbesol-n-kjpaw_psl.1.0.0.UPF",
        "sha256": "f06cf35580c6873c395ad2988f0438d3573267a9cacb3a3f3b90c49f46ba9632",
        "source_url": "https://pseudopotentials.quantum-espresso.org/upf_files/I.pbesol-n-kjpaw_psl.1.0.0.UPF",
        "catalog_url": "https://pseudopotentials.quantum-espresso.org/legacy_tables/ps-library/i",
        "version": "PSlibrary 1.0.0",
        "family": "PAW",
        "functional": "PBEsol",
        "relativity": "scalar-relativistic",
        "valence_electrons": 7,
        "license": "GNU GPL v2 or later; cite A. Dal Corso (2014) and PSlibrary 1.0.0",
    },
}

ATOMIC_MASS = {"Cr": 51.9961, "I": 126.90447}
ANCHOR_ORDER = ("AB", "ABprime")
STATE_ORDER = ("parallel", "antiparallel")


class DryRunError(ValueError):
    """Invalid input or output for a QE deck-only handoff."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_pseudopotentials(pseudo_dir: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for element, provenance in PSEUDOPOTENTIALS.items():
        path = pseudo_dir / provenance["filename"]
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise DryRunError(f"cannot read {element} pseudopotential {path}: {exc}") from exc
        actual = _sha256(data)
        expected = provenance["sha256"]
        if actual != expected:
            raise DryRunError(
                f"{element} pseudopotential SHA256 mismatch for {path.name}: "
                f"expected {expected}, got {actual}"
            )
        files[provenance["filename"]] = data
    return files


def _atom_type(atom: dict[str, Any]) -> str:
    element = atom["element"]
    layer = atom["layer"]
    if element == "I":
        return "I"
    if element == "Cr" and layer == "lower":
        return "Cr1"
    if element == "Cr" and layer == "upper":
        return "Cr2"
    raise DryRunError(f"unsupported atom/layer in geometry: {element}/{layer}")


def _format_cell(cell: list[list[float]]) -> str:
    return "\n".join("  " + "  ".join(f"{value:.12f}" for value in row) for row in cell)


def _format_positions(atoms: list[dict[str, Any]]) -> str:
    rows = []
    for atom in atoms:
        x, y, z = atom["cartesian_angstrom"]
        rows.append(f"{_atom_type(atom):<4} {x:.12f} {y:.12f} {z:.12f}")
    return "\n".join(rows)


def _job_seed(state: str) -> dict[str, float]:
    if state == "parallel":
        upper = STARTING_POLARIZATION
    elif state == "antiparallel":
        upper = -STARTING_POLARIZATION
    else:
        raise DryRunError(f"unsupported spin seed: {state}")
    return {"Cr1": STARTING_POLARIZATION, "Cr2": upper, "I": 0.0}


def _deck_text(anchor: dict[str, Any], state: str, prefix: str) -> str:
    magnetization = _job_seed(state)
    cell = _format_cell(anchor["cell_angstrom"])
    positions = _format_positions(anchor["atoms"])
    return (
        "! CrI3 deck-generation smoke input; no solver result or energy is implied.\n"
        "! Geometry: reviewed S-0028 monolayer plus S-0026 Wang translation frame.\n"
        "! Spacing/vacuum are geometry smoke values; cutoffs, Gamma mesh and U are dry syntax only.\n"
        "&CONTROL\n"
        "  calculation = 'scf',\n"
        "  restart_mode = 'from_scratch',\n"
        "  prefix = '" + prefix + "',\n"
        "  pseudo_dir = '../pseudo',\n"
        "  outdir = './tmp',\n"
        "  nstep = 0,\n"
        "/\n"
        "&SYSTEM\n"
        "  ibrav = 0,\n"
        "  nat = 16,\n"
        "  ntyp = 3,\n"
        f"  ecutwfc = {ECUTWFC_RY:.1f},\n"
        f"  ecutrho = {ECUTRHO_RY:.1f},\n"
        "  nspin = 2,\n"
        "  occupations = 'smearing',\n"
        "  smearing = 'gaussian',\n"
        f"  degauss = {SMEARING_WIDTH_RY:.2f},\n"
        f"  starting_magnetization(1) = {magnetization['Cr1']:.1f},\n"
        f"  starting_magnetization(2) = {magnetization['Cr2']:.1f},\n"
        f"  starting_magnetization(3) = {magnetization['I']:.1f},\n"
        "/\n"
        "&ELECTRONS\n"
        "/\n"
        "ATOMIC_SPECIES\n"
        f"Cr1 {ATOMIC_MASS['Cr']:.5f} {PSEUDOPOTENTIALS['Cr']['filename']}\n"
        f"Cr2 {ATOMIC_MASS['Cr']:.5f} {PSEUDOPOTENTIALS['Cr']['filename']}\n"
        f"I   {ATOMIC_MASS['I']:.5f} {PSEUDOPOTENTIALS['I']['filename']}\n"
        "CELL_PARAMETERS angstrom\n"
        f"{cell}\n"
        "ATOMIC_POSITIONS angstrom\n"
        f"{positions}\n"
        "K_POINTS gamma\n"
        "HUBBARD (ortho-atomic)\n"
        f"U Cr1-3d {PLACEHOLDER_HUBBARD_U_EV:.1f}\n"
        f"U Cr2-3d {PLACEHOLDER_HUBBARD_U_EV:.1f}\n"
    )


def _source_provenance(anchor_id: str, anchor: dict[str, Any]) -> dict[str, Any]:
    geom = anchor["provenance"]
    return {
        "anchor_id": anchor_id,
        "anchor_record": "S-0024",
        "geometry_record": geom["monolayer_source"],
        "registry_record": geom["registry_source"],
        "registry_frame": geom["registry_frame"],
        "registry_shift_fractional": geom["registry_shift_fractional"],
        "registry_shift_applied_to": geom["registry_shift_applied_to"],
        "spacing_angstrom": geom["spacing_angstrom"],
        "spacing_definition": geom["spacing_definition"],
        "vacuum_angstrom": geom["vacuum_angstrom"],
        "vacuum_definition": geom["vacuum_definition"],
    }


def _build_jobs(geometry: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    anchors = {item["id"]: item for item in geometry["anchors"]}
    if set(anchors) != set(ANCHOR_ORDER):
        raise DryRunError("geometry must contain exactly the AB and ABprime anchors")

    jobs = []
    decks: dict[str, str] = {}
    for anchor_id in ANCHOR_ORDER:
        anchor = anchors[anchor_id]
        if len(anchor["atoms"]) != 16:
            raise DryRunError(f"{anchor_id} geometry must contain exactly 16 atoms")
        for state in STATE_ORDER:
            job_name = f"{anchor_id}_{state}"
            prefix = "cri3_" + anchor_id.lower() + "_" + state
            deck = _deck_text(anchor, state, prefix)
            deck_relpath = f"{job_name}/input.in"
            decks[deck_relpath] = deck
            jobs.append(
                {
                    "name": job_name,
                    "path": job_name,
                    "deck": deck_relpath,
                    "deck_sha256": _sha256(deck.encode("utf-8")),
                    "prefix": prefix,
                    "outdir": "./tmp",
                    "state_seed": _job_seed(state),
                    "type_to_layer": {
                        "Cr1": "lower-layer Cr atoms",
                        "Cr2": "upper-layer Cr atoms",
                        "I": "iodine atoms in both layers",
                    },
                    "source_provenance": _source_provenance(anchor_id, anchor),
                }
            )
    return jobs, decks


def build_output(pseudo_dir: Path) -> tuple[dict[str, Any], dict[str, bytes], dict[str, bytes]]:
    """Validate all inputs and prepare bytes before creating any output."""
    pseudo_files = _read_pseudopotentials(pseudo_dir)
    anchors = load_reference(DEFAULT_ANCHORS)
    monolayer = _read_json(DEFAULT_MONOLAYER, "monolayer")
    geometry = build_manifest(anchors, monolayer, SPACING_ANGSTROM, VACUUM_ANGSTROM)
    if geometry["spacing_angstrom"] != SPACING_ANGSTROM or geometry["vacuum_angstrom"] != VACUUM_ANGSTROM:
        raise DryRunError("geometry builder returned unexpected smoke spacing or vacuum")

    jobs, deck_texts = _build_jobs(geometry)
    deck_bytes = {path: text.encode("utf-8") for path, text in deck_texts.items()}
    source_hashes = {
        "anchors_json_sha256": _sha256(DEFAULT_ANCHORS.read_bytes()),
        "monolayer_json_sha256": _sha256(DEFAULT_MONOLAYER.read_bytes()),
    }
    manifest: dict[str, Any] = {
        "schema": "babe-cri3-qe-dry-run/1",
        "purpose": "four QE initialization-only decks; no solver was invoked",
        "formal_settings_approved": False,
        "scores_or_energies": None,
        "geometry": {
            "builder": "analysis.cri3_geometry.build_manifest",
            "spacing_angstrom": SPACING_ANGSTROM,
            "vacuum_angstrom": VACUUM_ANGSTROM,
            "common_cell_angstrom": geometry["common_cell_angstrom"],
            "source_records": ["S-0024", "S-0026", "S-0028"],
            "input_record_hashes": source_hashes,
            "scope_note": "Rigid smoke geometry, not a reproduction of either relaxed literature geometry.",
        },
        "settings": {
            "calculation": "scf",
            "restart_mode": "from_scratch",
            "nstep": 0,
            "pseudo_dir_from_job_cwd": "../pseudo",
            "outdir": "./tmp",
            "ecutwfc_ry": ECUTWFC_RY,
            "ecutrho_ry": ECUTRHO_RY,
            "k_points": "gamma",
            "spin_mode": "collinear, nspin=2",
            "starting_magnetization": {state: _job_seed(state) for state in STATE_ORDER},
            "occupations": "Gaussian smearing",
            "smearing_width_ry_placeholder": SMEARING_WIDTH_RY,
            "hubbard_projector": "ortho-atomic",
            "hubbard_u_ev_placeholder": {
                "Cr1-3d": PLACEHOLDER_HUBBARD_U_EV,
                "Cr2-3d": PLACEHOLDER_HUBBARD_U_EV,
            },
            "settings_note": (
                "Cutoffs, Gamma mesh and U values are dry-run syntax placeholders only; "
                "they are not approved or converged physical settings."
            ),
            "constraints": None,
        },
        "pseudopotentials": {
            element: {
                **provenance,
                "copied_path": f"pseudo/{provenance['filename']}",
                "verified_sha256": provenance["sha256"],
            }
            for element, provenance in PSEUDOPOTENTIALS.items()
        },
        "jobs": jobs,
    }
    manifest_bytes = json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=True).encode("utf-8") + b"\n"
    return manifest, deck_bytes, {**pseudo_files, "manifest.json": manifest_bytes}


def write_output(out_dir: Path, payloads: dict[str, bytes]) -> None:
    """Commit a complete output tree only after all inputs have been validated."""
    if out_dir.exists() or out_dir.is_symlink():
        raise DryRunError(f"refusing existing output path: {out_dir}")
    parent = out_dir.parent
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{out_dir.name}.tmp-", dir=parent) as temp_name:
        staging = Path(temp_name)
        (staging / "pseudo").mkdir()
        for relative, data in payloads.items():
            if relative == "manifest.json":
                target = staging / relative
            elif relative.lower().endswith(".upf"):
                target = staging / "pseudo" / relative
            else:
                target = staging / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        staging.rename(out_dir)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pseudos", type=Path, required=True, help="directory containing the pinned Cr/I UPFs")
    parser.add_argument("--out", type=Path, required=True, help="new output directory; existing paths are refused")
    args = parser.parse_args(argv)
    try:
        if not args.pseudos.is_dir():
            raise DryRunError(f"pseudopotential path is not a directory: {args.pseudos}")
        if args.out.exists() or args.out.is_symlink():
            raise DryRunError(f"refusing existing output path: {args.out}")
        _, decks, payloads = build_output(args.pseudos)
        # Add each prepared input deck after the manifest has recorded its byte hash.
        payloads.update(decks)
        write_output(args.out, payloads)
    except (OSError, GeometryError, ValueError, KeyError, TypeError) as exc:
        print(f"cri3_qe_dry_run: {exc}", file=sys.stderr)
        return 2
    print(f"Wrote four initialization-only QE decks and manifest to {args.out}")
    print("No solver was invoked; no energies or scores were calculated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
