"""Attest one matched, already-completed pair of QE 7.6 CrI3 SCFs.

This module verifies a versioned packet's local artifact hashes, contained
paths, geometry-to-deck correspondence, allowed paired-input differences,
and parser-derived final states. It never launches QE and never opens a
science label, prediction, or holdout. A self-consistent packet is not proof
that the declared executable actually produced the captured output; external
runner provenance remains a separate requirement.

Supported deck subset: QE namelists for CONTROL/SYSTEM, ATOMIC_SPECIES,
CELL_PARAMETERS angstrom, ATOMIC_POSITIONS angstrom, and the explicit
starting_magnetization entries used for the two Cr types and I. The paired
decks must be byte-identical after replacing only their unique CONTROL
prefix and SYSTEM starting_magnetization(2) numeric value. Coordinates and
cell are checked against the packet's hashed geometry JSON to 1e-10 angstrom.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Any, Literal, Mapping

from analysis.cri3_qe_result import QEParseError, SCFResult, parse_scf


SCHEMA = "babe-cri3-paired-scf/1"
PARSER_NAME = "analysis.cri3_qe_result.parse_scf"
QE_VERSION = "7.6"
RY_TO_MEV_CODATA_2022 = Decimal("13605.693122990")
GEOMETRY_TOLERANCE_ANGSTROM = Decimal("1e-10")
STRUCTURE_QUANTUM_ANGSTROM = Decimal("0.0000000001")
_HEX_SHA256 = re.compile(r"^[0-9a-f]{64}$", re.IGNORECASE)
_FATAL_STDERR = re.compile(
    rb"(?:error in routine\b|\bMPI_Abort\b|^[ \t]*(?:fatal\b|error stop\b))",
    re.IGNORECASE | re.MULTILINE,
)
_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][+-]?\d+)?"
_SAFE_PREFIX = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
_ASSIGNMENT_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_]*(?:\(\d+\))?)\s*=\s*(.*?)\s*,?\s*$")
_NAMELIST_RE = re.compile(
    r"(?ims)^[ \t]*&([A-Za-z]+)\b(.*?)(?m:^[ \t]*/[ \t]*$)"
)
_CARD_RE = re.compile(
    r"(?im)^[ \t]*(?:ATOMIC_SPECIES|CELL_PARAMETERS|ATOMIC_POSITIONS|K_POINTS|HUBBARD)\b"
)


class PairError(ValueError):
    """The packet is incomplete, inconsistent, unsafe, or ineligible."""


@dataclass(frozen=True)
class PairInputs:
    """Verified input-only binding for a prospective matched pair.

    This attests local bytes and pair coherence, not that a future launch is
    fresh or that the declared executable will run. Launch identity and
    timestamps require a trusted runner.
    """

    pair_id: str
    anchor_id: str
    spacing_angstrom: Decimal
    structure_sha256: str
    model_sha256: str
    artifact_sha256_by_role: Mapping[str, str]
    numerics: Mapping[str, str | None]

    def __post_init__(self) -> None:
        object.__setattr__(self, "artifact_sha256_by_role", MappingProxyType(dict(self.artifact_sha256_by_role)))
        object.__setattr__(self, "numerics", MappingProxyType(dict(self.numerics)))


@dataclass(frozen=True)
class PairResult:
    """Verified parsed values for one parallel/antiparallel pair.

    Energies and ``delta_energy_ry`` are per simulation cell. The meV/Cr
    quantity divides by the four Cr atoms in the validated 16-atom geometry.
    These values do not include a preferred-sign classification.
    """

    pair_id: str
    anchor_id: str
    parallel_energy_ry: Decimal
    antiparallel_energy_ry: Decimal
    delta_energy_ry: Decimal
    delta_mev_per_cr: Decimal
    parallel_accuracy_ry: Decimal
    antiparallel_accuracy_ry: Decimal
    summed_accuracy_ry: Decimal
    summed_accuracy_mev_per_cr: Decimal
    parallel_tagged_energy_ry: Decimal
    antiparallel_tagged_energy_ry: Decimal
    parallel_order: Literal["parallel", "antiparallel", "unresolved"]
    antiparallel_order: Literal["parallel", "antiparallel", "unresolved"]
    parallel_site_moments_bohr: dict[int, Decimal]
    antiparallel_site_moments_bohr: dict[int, Decimal]
    verified_sha256: dict[str, str]
    artifact_sha256_by_role: Mapping[str, str]
    structure_sha256: str
    model_sha256: str
    ry_to_mev: Decimal
    chromium_count: int
    spacing_angstrom: Decimal
    min_abs_cr_moment_used: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "artifact_sha256_by_role", MappingProxyType(dict(self.artifact_sha256_by_role)))


def _error(message: str) -> PairError:
    return PairError(message)


def _object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _error(f"{label} must be an object")
    return value


def _required(mapping: dict[str, Any], key: str, label: str | None = None) -> Any:
    if key not in mapping:
        raise _error(f"missing {label or key}")
    return mapping[key]


def _decimal(value: Any, label: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise _error(f"{label} must be a finite decimal")
    try:
        result = Decimal(str(value).replace("D", "E").replace("d", "e"))
    except (InvalidOperation, ValueError) as exc:
        raise _error(f"{label} must be a finite decimal") from exc
    if not result.is_finite():
        raise _error(f"{label} must be a finite decimal")
    return result


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _validate_digest(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _HEX_SHA256.fullmatch(value):
        raise _error(f"{label} must be a 64-digit SHA-256 hex string")
    return value.lower()


def _path_parts(value: Any, label: str) -> tuple[str, ...]:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise _error(f"{label} must be a non-empty POSIX relative path")
    pure = PurePosixPath(value)
    if (
        not pure.parts
        or pure.is_absolute()
        or pure.as_posix() != value
        or ":" in pure.parts[0]
        or any(part in ("", ".", "..") for part in pure.parts)
    ):
        raise _error(f"{label} must not be absolute or traverse outside the packet")
    return pure.parts


def _contained_path(base: Path, value: Any, label: str, *, must_exist: bool = True) -> Path:
    parts = _path_parts(value, label)
    target = base.joinpath(*parts)
    cursor = base
    for part in parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise _error(f"{label} traverses a symbolic link")
    try:
        resolved = target.resolve(strict=must_exist)
        resolved.relative_to(base)
    except (OSError, RuntimeError, ValueError) as exc:
        raise _error(f"{label} is missing or resolves outside the packet") from exc
    if must_exist and not resolved.is_file():
        raise _error(f"{label} is not a regular file")
    return resolved


def _read_hashed_file(base: Path, spec: Any, label: str) -> tuple[Path, bytes, str]:
    entry = _object(spec, label)
    path = _contained_path(base, _required(entry, "path", f"{label}.path"), f"{label}.path")
    expected = _validate_digest(_required(entry, "sha256", f"{label}.sha256"), f"{label}.sha256")
    try:
        data = path.read_bytes()
    except (OSError, RuntimeError) as exc:
        raise _error(f"cannot read {label}: {exc}") from exc
    actual = _sha256(data)
    if actual != expected:
        raise _error(f"{label} SHA-256 mismatch: expected {expected}, got {actual}")
    return path, data, actual


def _read_relative_directory(base: Path, value: Any, label: str) -> Path:
    parts = _path_parts(value, label)
    target = base.joinpath(*parts)
    cursor = base
    for part in parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise _error(f"{label} traverses a symbolic link")
    try:
        resolved = target.resolve(strict=True)
        resolved.relative_to(base)
    except (OSError, RuntimeError, ValueError) as exc:
        raise _error(f"{label} is missing or resolves outside the packet") from exc
    if not resolved.is_dir():
        raise _error(f"{label} is not a directory")
    return resolved


def _utc_timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise _error(f"{label} must be an ISO-8601 UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise _error(f"{label} must be an ISO-8601 UTC timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None or parsed.utcoffset().total_seconds() != 0:
        raise _error(f"{label} must be UTC")
    return parsed


def _load_geometry(data: bytes, anchor_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        manifest = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise _error("geometry artifact must be UTF-8 JSON") from exc
    manifest = _object(manifest, "geometry manifest")
    if manifest.get("schema") != "babe-cri3-geometry-manifest/1" or manifest.get("material") != "CrI3":
        raise _error("unsupported geometry manifest schema or material")
    if manifest.get("layer_count") != 2:
        raise _error("geometry manifest must describe two layers")
    anchors = manifest.get("anchors")
    if not isinstance(anchors, list):
        raise _error("geometry manifest anchors must be a list")
    matches = [item for item in anchors if isinstance(item, dict) and item.get("id") == anchor_id]
    if len(matches) != 1:
        raise _error("geometry manifest must contain exactly one selected anchor")
    return manifest, matches[0]


def _geometry_atoms(anchor: dict[str, Any]) -> tuple[list[tuple[str, str, tuple[Decimal, Decimal, Decimal]]], list[list[Decimal]]]:
    cell = anchor.get("cell_angstrom")
    atoms = anchor.get("atoms")
    if not isinstance(cell, list) or len(cell) != 3:
        raise _error("selected geometry must have a 3x3 cell_angstrom")
    cell_dec: list[list[Decimal]] = []
    for row_index, row in enumerate(cell):
        if not isinstance(row, list) or len(row) != 3:
            raise _error("selected geometry cell rows must contain three values")
        cell_dec.append([_decimal(v, f"geometry cell[{row_index}]") for v in row])
    if not isinstance(atoms, list) or len(atoms) != 16:
        raise _error("selected geometry must contain exactly 16 ordered atoms")
    expected: list[tuple[str, str, tuple[Decimal, Decimal, Decimal]]] = []
    for index, atom_value in enumerate(atoms, start=1):
        atom = _object(atom_value, f"geometry atom {index}")
        element = atom.get("element")
        layer = atom.get("layer")
        if element == "Cr" and layer == "lower":
            label = "Cr1"
        elif element == "Cr" and layer == "upper":
            label = "Cr2"
        elif element == "I" and layer in ("lower", "upper"):
            label = "I"
        else:
            raise _error(f"unsupported element/layer at geometry atom {index}")
        coordinates = atom.get("cartesian_angstrom")
        if not isinstance(coordinates, list) or len(coordinates) != 3:
            raise _error(f"geometry atom {index} must have three Cartesian coordinates")
        xyz = tuple(_decimal(value, f"geometry atom {index} coordinate") for value in coordinates)
        expected.append((label, layer, xyz))  # type: ignore[arg-type]
    if sum(item[0] == "Cr1" for item in expected) != 2 or sum(item[0] == "Cr2" for item in expected) != 2:
        raise _error("selected geometry must contain two Cr sites per layer")
    return expected, cell_dec


def _validate_geometry_manifest(
    manifest: dict[str, Any], anchor: dict[str, Any], anchor_id: str
) -> tuple[tuple[tuple[int, int], tuple[int, int]], Decimal]:
    if anchor.get("id") != anchor_id:
        raise _error("selected geometry anchor does not match packet anchor_id")
    manifest_spacing = _decimal(_required(manifest, "spacing_angstrom"), "geometry manifest spacing_angstrom")
    anchor_spacing = _decimal(
        _required(_object(anchor.get("provenance"), "anchor provenance"), "spacing_angstrom"),
        "anchor provenance spacing_angstrom",
    )
    if manifest_spacing != anchor_spacing:
        raise _error("geometry manifest and selected-anchor spacing do not match")
    atoms = anchor.get("atoms")
    if not isinstance(atoms, list) or len(atoms) != 16:
        raise _error("selected geometry must contain exactly 16 ordered atoms")
    layers: dict[str, list[int]] = {"lower": [], "upper": []}
    for index, atom in enumerate(atoms, start=1):
        atom = _object(atom, f"geometry atom {index}")
        if atom.get("element") == "Cr":
            layer = atom.get("layer")
            if layer not in layers:
                raise _error(f"Cr atom {index} has an unsupported geometry layer")
            layers[layer].append(index)
    if len(layers["lower"]) != 2 or len(layers["upper"]) != 2:
        raise _error("geometry must map exactly two Cr atoms to each layer")
    # Validate element/layer/coordinate shape here as well as when checking
    # each input deck, so the parser's atom map has one hashed source.
    _geometry_atoms(anchor)
    return (tuple(layers["lower"]), tuple(layers["upper"])), manifest_spacing


def _namelists(text: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    for match in _NAMELIST_RE.finditer(text):
        name = match.group(1).upper()
        if name in sections:
            raise _error(f"QE input contains duplicate &{name} namelists")
        sections[name] = match.group(2)
    return sections


def _assignments(section: str, key: str, label: str) -> list[tuple[re.Match[str], str]]:
    found = []
    key_norm = key.lower()
    for line in section.splitlines(keepends=True):
        code = line.split("!", 1)[0].strip()
        if not code:
            continue
        match = _ASSIGNMENT_RE.match(code)
        if match and match.group(1).lower() == key_norm:
            found.append((match, line))
    return found


def _unquoted_equals_count(line: str) -> int:
    """Count namelist assignments without treating equals inside strings as syntax."""
    count = 0
    quote: str | None = None
    index = 0
    while index < len(line):
        character = line[index]
        if quote is not None:
            if character == quote:
                # Fortran strings escape a quote by doubling it.
                if index + 1 < len(line) and line[index + 1] == quote:
                    index += 2
                    continue
                quote = None
        elif character in "'\"":
            quote = character
        elif character == "=":
            count += 1
        index += 1
    return count


def _reject_packed_assignments(sections: dict[str, str], label: str) -> None:
    for section_name in ("CONTROL", "SYSTEM", "ELECTRONS"):
        section = sections.get(section_name)
        if section is None:
            continue
        for line_number, line in enumerate(section.splitlines(), start=1):
            code = line.split("!", 1)[0]
            if _unquoted_equals_count(code) > 1:
                raise _error(f"{label} &{section_name} line {line_number} packs multiple assignments")


def _one_assignment(sections: dict[str, str], section: str, key: str) -> tuple[str, str]:
    body = sections.get(section)
    if body is None:
        raise _error(f"QE input is missing &{section}")
    found = _assignments(body, key, f"&{section}.{key}")
    if len(found) != 1:
        raise _error(f"QE input must contain exactly one &{section}.{key}")
    raw = found[0][0].group(2).strip()
    return raw, found[0][1]


def _unquote(value: str, label: str) -> str:
    value = value.strip().rstrip(",").strip()
    if len(value) < 2 or value[0] not in "'\"" or value[-1] != value[0]:
        raise _error(f"{label} must be a quoted string")
    return value[1:-1]


def _numeric_assignment(sections: dict[str, str], section: str, key: str) -> Decimal:
    raw, _ = _one_assignment(sections, section, key)
    value = raw.rstrip(",").strip()
    if not re.fullmatch(_NUMBER, value):
        raise _error(f"&{section}.{key} must be a numeric literal")
    return _decimal(value, f"&{section}.{key}")


def _parse_species(text: str) -> list[tuple[str, Decimal, str]]:
    matches = list(re.finditer(r"(?im)^[ \t]*ATOMIC_SPECIES[ \t]*$", text))
    if len(matches) != 1:
        raise _error("QE input must contain exactly one ATOMIC_SPECIES card")
    start = matches[0].end()
    following = _CARD_RE.search(text, start)
    body = text[start:following.start() if following else len(text)]
    result = []
    for line in body.splitlines():
        code = line.split("!", 1)[0].strip()
        if not code:
            continue
        fields = code.split()
        if len(fields) != 3 or not re.fullmatch(_NUMBER, fields[1]):
            raise _error("unsupported ATOMIC_SPECIES row")
        result.append((fields[0], _decimal(fields[1], "atomic mass"), fields[2]))
    if len(result) != 3 or [row[0] for row in result] != ["Cr1", "Cr2", "I"]:
        raise _error("ATOMIC_SPECIES must list Cr1, Cr2, I in that order")
    return result


def _parse_cell(text: str) -> list[list[Decimal]]:
    matches = list(re.finditer(r"(?im)^[ \t]*CELL_PARAMETERS[ \t]+([A-Za-z]+)[ \t]*$", text))
    if len(matches) != 1 or matches[0].group(1).lower() != "angstrom":
        raise _error("only one explicit CELL_PARAMETERS angstrom card is supported")
    start = matches[0].end()
    following = _CARD_RE.search(text, start)
    body = text[start:following.start() if following else len(text)]
    rows = []
    for line in body.splitlines():
        code = line.split("!", 1)[0].strip()
        if not code:
            continue
        fields = code.split()
        if len(fields) != 3:
            raise _error("CELL_PARAMETERS rows must have three values")
        rows.append([_decimal(value, "cell parameter") for value in fields])
    if len(rows) != 3:
        raise _error("CELL_PARAMETERS must have exactly three rows")
    return rows


def _parse_positions(text: str) -> list[tuple[str, tuple[Decimal, Decimal, Decimal]]]:
    matches = list(re.finditer(r"(?im)^[ \t]*ATOMIC_POSITIONS[ \t]+([A-Za-z]+)[ \t]*$", text))
    if len(matches) != 1 or matches[0].group(1).lower() != "angstrom":
        raise _error("only one explicit ATOMIC_POSITIONS angstrom card is supported")
    start = matches[0].end()
    following = _CARD_RE.search(text, start)
    body = text[start:following.start() if following else len(text)]
    result = []
    for line in body.splitlines():
        code = line.split("!", 1)[0].strip()
        if not code:
            continue
        fields = code.split()
        if len(fields) != 4:
            raise _error("ATOMIC_POSITIONS rows must have a species and three coordinates")
        xyz = tuple(_decimal(value, "atomic coordinate") for value in fields[1:])
        result.append((fields[0], xyz))  # type: ignore[arg-type]
    if len(result) != 16:
        raise _error("ATOMIC_POSITIONS must contain exactly 16 rows")
    return result


def _within_tolerance(actual: Decimal, expected: Decimal, label: str) -> None:
    if abs(actual - expected) > GEOMETRY_TOLERANCE_ANGSTROM:
        raise _error(f"{label} differs from geometry by more than 1e-10 angstrom")


def _check_deck_geometry(text: str, anchor: dict[str, Any]) -> None:
    expected_atoms, expected_cell = _geometry_atoms(anchor)
    actual_cell = _parse_cell(text)
    for row in range(3):
        for col in range(3):
            _within_tolerance(actual_cell[row][col], expected_cell[row][col], f"cell[{row}][{col}]")
    actual_positions = _parse_positions(text)
    for index, ((expected_type, _layer, expected_xyz), (actual_type, actual_xyz)) in enumerate(
        zip(expected_atoms, actual_positions, strict=True), start=1
    ):
        if actual_type != expected_type:
            raise _error(f"atom {index} type does not match the geometry layer mapping")
        for axis in range(3):
            _within_tolerance(actual_xyz[axis], expected_xyz[axis], f"atom {index} coordinate[{axis}]")


def _quantized_coordinate(value: Decimal) -> str:
    quantized = value.quantize(STRUCTURE_QUANTUM_ANGSTROM, rounding=ROUND_HALF_EVEN)
    if quantized == 0:
        quantized = Decimal(0).quantize(STRUCTURE_QUANTUM_ANGSTROM)
    return format(quantized, "f")


def _structure_digest(anchor: dict[str, Any]) -> str:
    """Hash ordered local structure, independent of z origin and outside vacuum."""
    expected_atoms, cell = _geometry_atoms(anchor)
    anchor_atoms = anchor["atoms"]
    z_origin = expected_atoms[0][2][2]
    ordered_atoms = []
    for atom, (qe_type, layer, xyz) in zip(anchor_atoms, expected_atoms, strict=True):
        ordered_atoms.append(
            {
                "element": atom["element"],
                "layer": layer,
                "qe_type": qe_type,
                "cartesian_angstrom": [
                    _quantized_coordinate(xyz[0]),
                    _quantized_coordinate(xyz[1]),
                    _quantized_coordinate(xyz[2] - z_origin),
                ],
            }
        )
    canonical = {
        "schema": "babe-cri3-structure/1",
        "inplane_cell_angstrom": [[_quantized_coordinate(value) for value in row] for row in cell[:2]],
        "ordered_atoms": ordered_atoms,
    }
    encoded = json.dumps(canonical, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode("ascii")
    return _sha256(encoded)


def _canonical_decimal(value: Decimal) -> str:
    normalized = value.normalize()
    if normalized == 0:
        return "0"
    return format(normalized, "f")


def _model_digest(text: str, seeds: tuple[Decimal, Decimal, Decimal]) -> str:
    """Hash model settings while masking only the documented numerical rung fields."""
    edits: list[tuple[int, int, str]] = []
    namelist_matches = list(_NAMELIST_RE.finditer(text))
    mask_fields = {
        "CONTROL": {"prefix": "prefix"},
        "SYSTEM": {"ecutwfc": "numeric", "ecutrho": "numeric", "degauss": "numeric"},
        "ELECTRONS": {"conv_thr": "numeric"},
    }
    found_fields: dict[tuple[str, str], int] = {}
    for section_match in namelist_matches:
        section_name = section_match.group(1).upper()
        targeted = mask_fields.get(section_name, {})
        if not targeted:
            continue
        body = section_match.group(2)
        body_start = section_match.start(2)
        offset = 0
        for line in body.splitlines(keepends=True):
            before_comment = line.split("!", 1)[0]
            leading = len(before_comment) - len(before_comment.lstrip())
            code = before_comment.strip()
            match = _ASSIGNMENT_RE.match(code)
            if match is not None:
                key = match.group(1).lower()
                kind = targeted.get(key)
                if kind is not None:
                    field = (section_name, key)
                    found_fields[field] = found_fields.get(field, 0) + 1
                    raw = match.group(2).strip()
                    if kind == "prefix":
                        prefix = _unquote(raw, "prefix")
                        if not _SAFE_PREFIX.fullmatch(prefix):
                            raise _error("model hash encountered an unsafe prefix")
                        quote = raw[0]
                        replacement = quote + "__MASKED_PREFIX__" + quote
                    else:
                        numeric = raw.rstrip(",").strip()
                        if not re.fullmatch(_NUMBER, numeric):
                            raise _error(f"model hash requires an explicit numeric {key}")
                        replacement = "__MASKED_NUMERIC_SETTING__"
                    start = body_start + offset + leading + match.start(2)
                    end = body_start + offset + leading + match.end(2)
                    edits.append((start, end, replacement))
            offset += len(line)

    if found_fields.get(("CONTROL", "prefix"), 0) != 1:
        raise _error("model hash requires exactly one prefix field")
    for field, count in found_fields.items():
        if count != 1:
            raise _error(f"model hash found duplicate numerical field {field[0]}.{field[1]}")

    # K-point sampling and geometry are verified elsewhere and deliberately
    # excluded from the method fingerprint.
    cards = list(_CARD_RE.finditer(text))
    for card_name in ("K_POINTS", "CELL_PARAMETERS", "ATOMIC_POSITIONS"):
        matches = [item for item in cards if item.group(0).strip().split()[0].upper() == card_name]
        if len(matches) != 1:
            raise _error(f"model hash requires exactly one {card_name} card")
        card = matches[0]
        next_cards = [item for item in cards if item.start() > card.start()]
        end = next_cards[0].start() if next_cards else len(text)
        edits.append((card.start(), end, f"{card_name} __MASKED_{card_name}__\n"))

    canonical_deck = text
    for start, end, replacement in sorted(edits, key=lambda item: item[0], reverse=True):
        canonical_deck = canonical_deck[:start] + replacement + canonical_deck[end:]
    canonical = {
        "schema": "babe-cri3-model/1",
        "deck": canonical_deck,
        # Seeds remain part of the model fingerprint even though the pair
        # verifier normalizes the upper sign when comparing paired decks.
        "starting_magnetization": [_canonical_decimal(value) for value in seeds],
    }
    encoded = json.dumps(canonical, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode("ascii")
    return _sha256(encoded)


def _normalize_deck(text: str, run_label: str) -> tuple[str, Decimal, Decimal, Decimal, Decimal, str, str, str]:
    sections = _namelists(text)
    _reject_packed_assignments(sections, run_label)
    calculation = _unquote(_one_assignment(sections, "CONTROL", "calculation")[0], "calculation").lower()
    restart_mode = _unquote(_one_assignment(sections, "CONTROL", "restart_mode")[0], "restart_mode").lower()
    if calculation != "scf":
        raise _error(f"{run_label} deck calculation must be scf")
    if restart_mode != "from_scratch":
        raise _error(f"{run_label} deck restart_mode must be from_scratch")

    nstep = _numeric_assignment(sections, "CONTROL", "nstep")
    if nstep != nstep.to_integral_value() or nstep <= 0:
        raise _error(f"{run_label} deck must explicitly set a positive nstep (not a dry run)")
    nspin = _numeric_assignment(sections, "SYSTEM", "nspin")
    nat = _numeric_assignment(sections, "SYSTEM", "nat")
    ntyp = _numeric_assignment(sections, "SYSTEM", "ntyp")
    ibrav = _numeric_assignment(sections, "SYSTEM", "ibrav")
    if nspin != 2 or nat != 16 or ntyp != 3 or ibrav != 0:
        raise _error(f"{run_label} deck must specify ibrav=0, nspin=2, nat=16, ntyp=3")
    system_section = sections["SYSTEM"]
    if _assignments(system_section, "tot_magnetization", "fixed total magnetization"):
        raise _error(f"{run_label} deck must not declare tot_magnetization")
    constrained = _assignments(system_section, "constrained_magnetization", "constrained magnetization")
    if constrained:
        if len(constrained) != 1 or _unquote(constrained[0][0].group(2).strip(), "constrained_magnetization").lower() != "none":
            raise _error(f"{run_label} deck must not constrain magnetization")
    if _assignments(system_section, "fixed_magnetization", "fixed magnetization"):
        raise _error(f"{run_label} deck must not declare fixed_magnetization")
    electrons_section = sections.get("ELECTRONS", "")
    for key, initializers in (
        ("startingpot", {"atomic"}),
        ("startingwfc", {"atomic", "atomic+random", "random"}),
    ):
        values = _assignments(electrons_section, key, key)
        if len(values) > 1:
            raise _error(f"{run_label} deck contains duplicate {key}")
        if values:
            setting = _unquote(values[0][0].group(2).strip(), key).lower()
            if setting not in initializers:
                raise _error(f"{run_label} deck must use a fresh {key} initializer")

    prefix_raw, prefix_line = _one_assignment(sections, "CONTROL", "prefix")
    prefix = _unquote(prefix_raw.rstrip(",").strip(), "prefix")
    if not _SAFE_PREFIX.fullmatch(prefix):
        raise _error(f"{run_label} prefix must be a safe unique QE identifier")
    outdir = _unquote(_one_assignment(sections, "CONTROL", "outdir")[0], "outdir")
    pseudo_dir = _unquote(_one_assignment(sections, "CONTROL", "pseudo_dir")[0], "pseudo_dir")

    start1 = _numeric_assignment(sections, "SYSTEM", "starting_magnetization(1)")
    start2 = _numeric_assignment(sections, "SYSTEM", "starting_magnetization(2)")
    start3 = _numeric_assignment(sections, "SYSTEM", "starting_magnetization(3)")
    matches2 = _assignments(system_section, "starting_magnetization(2)", "upper Cr seed")
    if len(matches2) != 1:
        raise _error(f"{run_label} deck must contain one upper Cr seed")
    seed_line = matches2[0][1]
    seed_match = re.search(rf"(?i)(starting_magnetization\(2\)\s*=\s*)({_NUMBER})", seed_line)
    if seed_match is None:
        raise _error(f"{run_label} upper Cr seed must be a numeric literal")

    normalized = text.replace(prefix_line, prefix_line.replace(prefix, "__PAIR_PREFIX__", 1), 1)
    # Replace the numeric token, preserving all other bytes and whitespace.
    normalized_seed_line = seed_line[:seed_match.start(2)] + "__UPPER_SEED__" + seed_line[seed_match.end(2):]
    normalized = normalized.replace(seed_line, normalized_seed_line, 1)
    return normalized, start1, start2, start3, nstep, prefix, outdir, pseudo_dir


def _check_seed_metadata(run: dict[str, Any], values: tuple[Decimal, Decimal, Decimal], label: str) -> None:
    seed = _object(_required(run, "seed", f"runs.{label}.seed"), f"runs.{label}.seed")
    if set(seed) != {"Cr1", "Cr2", "I"}:
        raise _error(f"runs.{label}.seed must contain exactly Cr1, Cr2, I")
    expected = tuple(_decimal(seed[key], f"runs.{label}.seed.{key}") for key in ("Cr1", "Cr2", "I"))
    if values != expected:
        raise _error(f"runs.{label}.seed does not match the deck starting_magnetization values")


def _resolve_qe_relative_dir(job_dir: Path, value: str, base: Path, label: str) -> Path:
    candidate = Path(value)
    if candidate.is_absolute() or re.match(r"^[A-Za-z]:", value) or "\\" in value:
        raise _error(f"{label} must be a relative path")
    lexical = job_dir / candidate
    cursor = job_dir
    for part in candidate.parts:
        if part in ("", "."):
            continue
        cursor = cursor / part
        if cursor.is_symlink():
            raise _error(f"{label} traverses a symbolic link")
    try:
        resolved = lexical.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise _error(f"{label} cannot be resolved safely") from exc
    try:
        resolved.relative_to(job_dir)
        resolved.relative_to(base)
    except ValueError as exc:
        raise _error(f"{label} resolves outside its isolated job directory") from exc
    return resolved


def _validate_target(packet: dict[str, Any]) -> None:
    target = _object(_required(packet, "target"), "target")
    if set(target) != {"energy", "delta", "normalization"}:
        raise _error("target must contain only energy, delta, normalization")
    if target.get("energy") != "internal_energy_ry" or target.get("delta") != "E_AFM-E_FM":
        raise _error("target must be internal_energy_ry with delta E_AFM-E_FM")
    normalization = _object(_required(target, "normalization"), "target.normalization")
    if set(normalization) != {"unit", "cr_count", "ry_to_mev", "source"}:
        raise _error("target normalization has unsupported or missing metadata")
    if (
        normalization.get("unit") != "meV/Cr"
        or normalization.get("cr_count") != 4
        or normalization.get("ry_to_mev") != str(RY_TO_MEV_CODATA_2022)
        or normalization.get("source") != "CODATA 2022"
    ):
        raise _error("target normalization must use four Cr and the pinned CODATA 2022 Ry-to-meV constant")


def _validated_shared(
    base: Path, packet: dict[str, Any], anchor_id: str
) -> tuple[dict[str, str], Path, dict[str, Any], tuple[tuple[int, int], tuple[int, int]], Decimal, dict[str, Path]]:
    shared = _object(_required(packet, "shared"), "shared")
    if set(shared) != {"executable", "lock", "pseudopotentials"}:
        raise _error("shared must contain only executable, lock, and pseudopotentials")
    verified: dict[str, str] = {}
    exe_meta = _object(_required(shared, "executable"), "shared.executable")
    if set(exe_meta) != {"path", "sha256", "version"}:
        raise _error("shared.executable must contain path, sha256, version")
    exe_path, _exe_data, exe_hash = _read_hashed_file(base, exe_meta, "shared executable")
    if exe_meta.get("version") != QE_VERSION or exe_path.name != "pw.x":
        raise _error("shared executable must be the pinned QE 7.6 pw.x")
    verified[str(exe_meta["path"])] = exe_hash

    lock_meta = _object(_required(shared, "lock"), "shared.lock")
    if set(lock_meta) != {"path", "sha256"}:
        raise _error("shared.lock must contain path and sha256")
    _lock_path, _lock_data, lock_hash = _read_hashed_file(base, lock_meta, "shared lock")
    verified[str(lock_meta["path"])] = lock_hash

    pseudo_entries = shared.get("pseudopotentials")
    if not isinstance(pseudo_entries, list) or len(pseudo_entries) != 2:
        raise _error("shared pseudopotentials must contain exactly Cr and I")
    pseudo_paths: dict[str, Path] = {}
    pseudo_filenames: set[str] = set()
    for item_value in pseudo_entries:
        item = _object(item_value, "pseudopotential entry")
        if set(item) != {"label", "filename", "path", "sha256"}:
            raise _error("pseudopotential entry must contain label, filename, path, sha256")
        label = item.get("label")
        if label not in ("Cr", "I") or label in pseudo_paths:
            raise _error("pseudopotential labels must be unique Cr and I")
        path, _data, digest = _read_hashed_file(base, item, f"{label} pseudopotential")
        if path.name != item.get("filename"):
            raise _error(f"{label} pseudopotential filename does not match its path")
        filename = str(item["filename"])
        if not filename.startswith(label + ".") or filename in pseudo_filenames:
            raise _error(f"{label} pseudopotential must have a distinct element-named file")
        pseudo_filenames.add(filename)
        pseudo_paths[label] = path
        verified[str(item["path"])] = digest
    if set(pseudo_paths) != {"Cr", "I"}:
        raise _error("both Cr and I pseudopotentials are required")
    if pseudo_paths["Cr"] == pseudo_paths["I"]:
        raise _error("Cr and I must use distinct pseudopotential files")
    if pseudo_paths["Cr"].parent != pseudo_paths["I"].parent:
        raise _error("Cr and I pseudopotentials must share one local directory")
    geom_meta = _object(_required(packet, "geometry"), "geometry")
    if set(geom_meta) != {"path", "sha256"}:
        raise _error("geometry must only reference the hashed authoritative manifest")
    geom_path, geom_data, geom_hash = _read_hashed_file(base, geom_meta, "geometry manifest")
    verified[str(geom_meta["path"])] = geom_hash
    manifest, anchor = _load_geometry(geom_data, anchor_id)
    cr_layers, spacing = _validate_geometry_manifest(manifest, anchor, anchor_id)
    return verified, pseudo_paths["Cr"].parent, anchor, cr_layers, spacing, pseudo_paths


def _validate_input_run(
    base: Path, run: Any, label: str, verified: dict[str, str], *, prospective: bool
) -> tuple[Path, str, dict[str, Any]]:
    """Validate the common input portion of either public packet form."""
    entry = _object(run, f"runs.{label}")
    input_keys = {"job_dir", "input", "seed"}
    full_keys = input_keys | {"stdout", "stderr", "exit_code", "started_utc", "finished_utc"}
    allowed = input_keys if prospective else full_keys
    if set(entry) != allowed:
        if prospective:
            raise _error(f"runs.{label} in input-only packets must contain exactly job_dir, input, and seed")
        raise _error(f"runs.{label} has unsupported or missing fields")
    job_dir = _read_relative_directory(base, _required(entry, "job_dir", f"runs.{label}.job_dir"), f"runs.{label}.job_dir")
    spec = _required(entry, "input", f"runs.{label}.input")
    if not isinstance(spec, dict) or set(spec) != {"path", "sha256"}:
        raise _error(f"runs.{label}.input must contain path and sha256")
    path, data, digest = _read_hashed_file(base, spec, f"runs.{label}.input")
    try:
        path.relative_to(job_dir)
    except ValueError as exc:
        raise _error(f"runs.{label}.input must be inside its job directory") from exc
    verified[str(spec["path"])] = digest
    try:
        deck_text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise _error(f"runs.{label}.input must be UTF-8 text") from exc
    return job_dir, deck_text, entry


def _resolve_pseudo_dir(job_dir: Path, value: str, base: Path, expected: Path, label: str) -> Path:
    if value.startswith("/") or re.match(r"^[A-Za-z]:", value) or "\\" in value:
        raise _error(f"{label} pseudo_dir must be local and relative")
    candidate = Path(value)
    lexical = job_dir / candidate
    cursor = job_dir
    for part in candidate.parts:
        if part in ("", "."):
            continue
        cursor = cursor / part
        if cursor.is_symlink():
            raise _error(f"{label} pseudo_dir traverses a symbolic link")
    try:
        pseudo_resolved = lexical.resolve(strict=True)
        pseudo_resolved.relative_to(base)
    except (OSError, RuntimeError, ValueError) as exc:
        raise _error(f"{label} pseudo_dir is missing or resolves outside the packet") from exc
    if not pseudo_resolved.is_dir() or pseudo_resolved != expected:
        raise _error(f"{label} pseudo_dir does not resolve to the hashed pseudopotential directory")
    return pseudo_resolved


def _validate_packet_header(packet: dict, base: Path) -> tuple[str, str, Path]:
    if not isinstance(packet, dict):
        raise _error("packet must be an object")
    if packet.get("schema") != SCHEMA:
        raise _error(f"packet schema must be {SCHEMA}")
    if set(packet) != {"schema", "pair_id", "anchor_id", "geometry", "shared", "parser", "target", "runs"}:
        raise _error("packet has unsupported or missing top-level fields")
    pair_id = _required(packet, "pair_id")
    anchor_id = _required(packet, "anchor_id")
    if not isinstance(pair_id, str) or not pair_id or not isinstance(anchor_id, str) or not anchor_id:
        raise _error("pair_id and anchor_id must be non-empty strings")
    if not isinstance(base, Path):
        raise _error("base must be a pathlib.Path")
    if base.is_symlink():
        raise _error("packet base must not be a symbolic link")
    try:
        root = base.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise _error(f"packet base does not exist: {exc}") from exc
    if not root.is_dir():
        raise _error("packet base must be a directory")
    _validate_target(packet)
    parser_spec = _object(_required(packet, "parser"), "parser")
    if set(parser_spec) != {"name", "version"}:
        raise _error("parser must contain name and version")
    if parser_spec.get("name") != PARSER_NAME or parser_spec.get("version") != QE_VERSION:
        raise _error("packet must name the pinned QE 7.6 SCF parser")
    return pair_id, anchor_id, root


def _input_numerics(text: str) -> dict[str, str | None]:
    sections = _namelists(text)
    def optional_numeric(section: str, key: str) -> str | None:
        found = _assignments(sections.get(section, ""), key, f"&{section}.{key}")
        if not found:
            return None
        if len(found) != 1:
            raise _error(f"&{section}.{key} must appear at most once")
        value = _decimal(found[0][0].group(2).strip().rstrip(","), f"&{section}.{key}")
        return _canonical_decimal(value)

    cards = list(re.finditer(r"(?im)^[ \t]*K_POINTS(?:[ \t]+([^\r\n]+))?[ \t]*$", text))
    if len(cards) != 1:
        raise _error("QE input must contain exactly one K_POINTS card")
    kind = (cards[0].group(1) or "").strip().lower()
    if kind == "gamma":
        k_grid = "gamma"
    elif kind == "automatic":
        following = _CARD_RE.search(text, cards[0].end())
        body = text[cards[0].end():following.start() if following else len(text)]
        rows = [line.split("!", 1)[0].split() for line in body.splitlines() if line.split("!", 1)[0].strip()]
        if len(rows) != 1 or len(rows[0]) != 6:
            raise _error("automatic K_POINTS must contain one six-integer row")
        if any(not re.fullmatch(r"[+-]?\d+", value) for value in rows[0]):
            raise _error("automatic K_POINTS entries must be integers")
        k_grid = " ".join(str(int(value)) for value in rows[0])
    else:
        raise _error("only gamma or automatic K_POINTS cards are supported for input attestation")

    cell = _parse_cell(text)
    positions = _parse_positions(text)
    z_values = [xyz[2] for _species, xyz in positions]
    if cell[2][0] != 0 or cell[2][1] != 0:
        raise _error("vacuum extraction requires a z-aligned third cell vector")
    vacuum = abs(cell[2][2]) - (max(z_values) - min(z_values))
    return {
        "k_grid": k_grid,
        "ecutwfc_ry": optional_numeric("SYSTEM", "ecutwfc"),
        "ecutrho_ry": optional_numeric("SYSTEM", "ecutrho"),
        "degauss_ry": optional_numeric("SYSTEM", "degauss"),
        "conv_thr_ry": optional_numeric("ELECTRONS", "conv_thr"),
        "vacuum_angstrom": _canonical_decimal(vacuum),
    }


def _attest_input_core(packet: dict, base: Path, *, prospective: bool) -> dict[str, Any]:
    pair_id, anchor_id, root = _validate_packet_header(packet, base)
    geometry_spec = _object(_required(packet, "geometry"), "geometry")
    if set(geometry_spec) != {"path", "sha256"}:
        raise _error("geometry must only reference the hashed authoritative manifest")
    verified, pseudo_dir_expected, anchor, cr_layers, spacing, shared_paths = _validated_shared(root, packet, anchor_id)
    runs = _object(_required(packet, "runs"), "runs")
    if set(runs) != {"parallel", "antiparallel"}:
        raise _error("runs must contain exactly parallel and antiparallel")

    normalized_decks: dict[str, str] = {}
    deck_texts: dict[str, str] = {}
    prefixes: dict[str, str] = {}
    outdirs: dict[str, Path] = {}
    job_dirs: dict[str, Path] = {}
    seed_values: dict[str, tuple[Decimal, Decimal, Decimal]] = {}
    for label in ("parallel", "antiparallel"):
        job_dir, deck, run_entry = _validate_input_run(root, runs[label], label, verified, prospective=prospective)
        job_dirs[label] = job_dir
        deck_texts[label] = deck
        _check_deck_geometry(deck, anchor)
        species = _parse_species(deck)
        expected_filename = {"Cr1": shared_paths["Cr"].name, "Cr2": shared_paths["Cr"].name, "I": shared_paths["I"].name}
        for species_label, _mass, filename in species:
            if filename != expected_filename[species_label]:
                raise _error(f"{label} deck pseudopotential for {species_label} does not match the pinned UPF")
        normalized, lower_seed, upper_seed, iodine_seed, _nstep, prefix, outdir, pseudo_dir = _normalize_deck(deck, label)
        normalized_decks[label] = normalized
        prefixes[label] = prefix
        seed_values[label] = (lower_seed, upper_seed, iodine_seed)
        if pseudo_dir.startswith("/") or re.match(r"^[A-Za-z]:", pseudo_dir):
            raise _error(f"{label} pseudo_dir must be local and relative")
        _resolve_pseudo_dir(job_dir, pseudo_dir, root, pseudo_dir_expected, label)
        outdirs[label] = _resolve_qe_relative_dir(job_dir, outdir, root, f"{label} outdir")
        _check_seed_metadata(run_entry, seed_values[label], label)

    if job_dirs["parallel"] == job_dirs["antiparallel"]:
        raise _error("parallel and antiparallel runs must use distinct job directories")
    if job_dirs["parallel"] in job_dirs["antiparallel"].parents or job_dirs["antiparallel"] in job_dirs["parallel"].parents:
        raise _error("parallel and antiparallel job directories must not contain one another")
    if prefixes["parallel"] == prefixes["antiparallel"]:
        raise _error("parallel and antiparallel runs must use unique prefixes")
    if outdirs["parallel"] == outdirs["antiparallel"]:
        raise _error("parallel and antiparallel runs must use distinct resolved outdirs")
    if normalized_decks["parallel"] != normalized_decks["antiparallel"]:
        raise _error("paired decks differ outside the permitted prefix and upper-seed fields")
    lower_p, upper_p, iodine_p = seed_values["parallel"]
    lower_a, upper_a, iodine_a = seed_values["antiparallel"]
    if lower_p == 0 or lower_p != lower_a or iodine_p != iodine_a:
        raise _error("paired decks must retain one identical nonzero lower Cr seed and iodine seed")
    if upper_p == 0 or upper_a != -upper_p:
        raise _error("upper Cr seeds must be nonzero numerical opposites")
    if upper_p != lower_p or upper_a != -lower_a:
        raise _error("parallel and antiparallel upper seeds must be parallel/opposite to their lower Cr seed")

    pseudos_by_label = {item["label"]: item for item in packet["shared"]["pseudopotentials"]}
    role_paths = {
        "geometry": packet["geometry"]["path"],
        "parallel_input": runs["parallel"]["input"]["path"],
        "antiparallel_input": runs["antiparallel"]["input"]["path"],
        "executable": packet["shared"]["executable"]["path"],
        "lock": packet["shared"]["lock"]["path"],
        "Cr": pseudos_by_label["Cr"]["path"],
        "I": pseudos_by_label["I"]["path"],
    }
    role_hashes = {role: verified[path] for role, path in role_paths.items()}
    return {
        "pair_id": pair_id,
        "anchor_id": anchor_id,
        "spacing_angstrom": spacing,
        "structure_sha256": _structure_digest(anchor),
        "model_sha256": _model_digest(deck_texts["parallel"], seed_values["parallel"]),
        "numerics": _input_numerics(deck_texts["parallel"]),
        "artifact_sha256_by_role": role_hashes,
        "verified": verified,
        "root": root,
        "runs": runs,
        "job_dirs": job_dirs,
        "cr_layers": cr_layers,
    }


def attest_pair_inputs(packet: dict, base: Path) -> PairInputs:
    """Verify a prospective matched pair from local inputs, before outputs exist.

    Run records must contain exactly ``job_dir``, ``input``, and ``seed``.
    This verifies declared bytes and input coherence; timestamps and proof of
    a fresh launch require a trusted runner and are deliberately not inferred.
    """
    context = _attest_input_core(packet, base, prospective=True)
    return PairInputs(
        pair_id=context["pair_id"],
        anchor_id=context["anchor_id"],
        spacing_angstrom=context["spacing_angstrom"],
        structure_sha256=context["structure_sha256"],
        model_sha256=context["model_sha256"],
        artifact_sha256_by_role=context["artifact_sha256_by_role"],
        numerics=context["numerics"],
    )


def attest_pair(packet: dict, base: Path, *, min_abs_cr_moment: Decimal) -> PairResult:
    """Verify one matched parallel/antiparallel QE packet and return its ΔE.

    ``base`` is the packet root. Every referenced artifact must be a local,
    non-symlink file beneath it and match its declared SHA-256. No QE process
    is launched. The returned signed difference is numerical evidence only;
    it carries no expected sign or scientific classification.
    """
    if not isinstance(min_abs_cr_moment, Decimal) or not min_abs_cr_moment.is_finite() or min_abs_cr_moment < 0:
        raise _error("min_abs_cr_moment must be a finite non-negative Decimal")
    context = _attest_input_core(packet, base, prospective=False)
    parsed: dict[str, SCFResult] = {}
    verified = context["verified"]
    runs = context["runs"]
    for label in ("parallel", "antiparallel"):
        run = runs[label]
        job_dir = context["job_dirs"][label]
        output_paths: dict[str, Path] = {}
        for name in ("stdout", "stderr"):
            spec = _required(run, name, f"runs.{label}.{name}")
            if not isinstance(spec, dict) or set(spec) != {"path", "sha256"}:
                raise _error(f"runs.{label}.{name} must contain path and sha256")
            path, data, digest = _read_hashed_file(context["root"], spec, f"runs.{label}.{name}")
            try:
                path.relative_to(job_dir)
            except ValueError as exc:
                raise _error(f"runs.{label}.{name} must be inside its job directory") from exc
            output_paths[name] = path
            verified[str(spec["path"])] = digest
            if name == "stdout":
                try:
                    stdout = data.decode("utf-8", errors="strict")
                except UnicodeDecodeError as exc:
                    raise _error(f"runs.{label}.stdout must be UTF-8 text") from exc
            elif _FATAL_STDERR.search(data):
                raise _error(f"runs.{label}.stderr contains a fatal marker")
        input_path = _contained_path(context["root"], run["input"]["path"], f"runs.{label}.input")
        if output_paths["stdout"] == output_paths["stderr"] or input_path in output_paths.values():
            raise _error(f"runs.{label} stdout and stderr must be distinct files")
        exit_code = run.get("exit_code")
        if type(exit_code) is not int:
            raise _error(f"runs.{label}.exit_code must be an integer")
        started = _utc_timestamp(_required(run, "started_utc", f"runs.{label}.started_utc"), f"runs.{label}.started_utc")
        finished = _utc_timestamp(_required(run, "finished_utc", f"runs.{label}.finished_utc"), f"runs.{label}.finished_utc")
        if finished < started:
            raise _error(f"runs.{label} finished before it started")
        try:
            parsed[label] = parse_scf(
                stdout,
                exit_code=exit_code,
                cr_layers=context["cr_layers"],
                min_abs_cr_moment=min_abs_cr_moment,
                require_internal=True,
            )
        except (QEParseError, UnicodeDecodeError) as exc:
            raise _error(f"{label} QE output is ineligible: {exc}") from exc
        if parsed[label].internal_energy_ry is None:
            raise _error(f"{label} QE output lacks the registered internal energy")
        if parsed[label].final_order == "unresolved":
            raise _error(f"{label} final Cr layer order is unresolved: {'; '.join(parsed[label].reasons)}")

    if parsed["parallel"].final_order != "parallel":
        raise _error("parallel-seeded run did not converge to parallel layer order")
    if parsed["antiparallel"].final_order != "antiparallel":
        raise _error("antiparallel-seeded run did not converge to antiparallel layer order")
    if parsed["parallel"].final_order == parsed["antiparallel"].final_order:
        raise _error("the two initial seeds collapsed to the same final magnetic order")

    energy_parallel = parsed["parallel"].internal_energy_ry
    energy_antiparallel = parsed["antiparallel"].internal_energy_ry
    assert energy_parallel is not None and energy_antiparallel is not None
    delta_ry = energy_antiparallel - energy_parallel
    delta_mev_per_cr = delta_ry * RY_TO_MEV_CODATA_2022 / Decimal(4)
    accuracy_parallel = parsed["parallel"].estimated_scf_accuracy_ry
    accuracy_antiparallel = parsed["antiparallel"].estimated_scf_accuracy_ry
    accuracy_sum = accuracy_parallel + accuracy_antiparallel
    accuracy_mev_per_cr = accuracy_sum * RY_TO_MEV_CODATA_2022 / Decimal(4)
    role_hashes = dict(context["artifact_sha256_by_role"])
    role_hashes.update({
        "parallel_stdout": verified[runs["parallel"]["stdout"]["path"]],
        "antiparallel_stdout": verified[runs["antiparallel"]["stdout"]["path"]],
    })
    return PairResult(
        pair_id=context["pair_id"], anchor_id=context["anchor_id"],
        parallel_energy_ry=energy_parallel, antiparallel_energy_ry=energy_antiparallel,
        delta_energy_ry=delta_ry, delta_mev_per_cr=delta_mev_per_cr,
        parallel_accuracy_ry=accuracy_parallel, antiparallel_accuracy_ry=accuracy_antiparallel,
        summed_accuracy_ry=accuracy_sum, summed_accuracy_mev_per_cr=accuracy_mev_per_cr,
        parallel_tagged_energy_ry=parsed["parallel"].tagged_total_energy_ry,
        antiparallel_tagged_energy_ry=parsed["antiparallel"].tagged_total_energy_ry,
        parallel_order=parsed["parallel"].final_order, antiparallel_order=parsed["antiparallel"].final_order,
        parallel_site_moments_bohr=parsed["parallel"].site_moments_bohr,
        antiparallel_site_moments_bohr=parsed["antiparallel"].site_moments_bohr,
        verified_sha256=dict(sorted(verified.items())), artifact_sha256_by_role=role_hashes,
        structure_sha256=context["structure_sha256"], model_sha256=context["model_sha256"],
        ry_to_mev=RY_TO_MEV_CODATA_2022, chromium_count=4, spacing_angstrom=context["spacing_angstrom"],
        min_abs_cr_moment_used=min_abs_cr_moment,
    )


def resolution(
    delta_mev_per_cr: Decimal,
    uncertainty_mev_per_cr: Decimal,
    floor_mev_per_cr: Decimal,
) -> Literal["parallel", "antiparallel", "unresolved"]:
    """Classify a sign only when it strictly exceeds supplied uncertainty/floor.

    Positive ``E_AFM - E_FM`` favors parallel order; negative favors
    antiparallel order. Equality at the threshold is unresolved. The caller
    supplies both numerical inputs; this function embeds no physical target
    or numerical threshold.
    """
    values = (delta_mev_per_cr, uncertainty_mev_per_cr, floor_mev_per_cr)
    if any(not isinstance(value, Decimal) or not value.is_finite() for value in values):
        raise PairError("resolution inputs must be finite Decimal values")
    if uncertainty_mev_per_cr < 0 or floor_mev_per_cr < 0:
        raise PairError("uncertainty and resolution floor must be non-negative")
    threshold = max(uncertainty_mev_per_cr, floor_mev_per_cr)
    if abs(delta_mev_per_cr) <= threshold:
        return "unresolved"
    return "parallel" if delta_mev_per_cr > 0 else "antiparallel"


__all__ = ["PairError", "PairInputs", "PairResult", "attest_pair_inputs", "attest_pair", "resolution"]
