"""Replay a frozen numerical ladder over previously verified CrI3 pairs."""

from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json
import re
from typing import Mapping

from analysis.cri3_pair_packet import PairResult, RY_TO_MEV_CODATA_2022, resolution

NUMERICAL_RUNGS = ("A", "K", "W", "R", "V", "S", "C")
TOOLCHAIN_ROLES = ("executable", "lock", "Cr", "I")
NUMERICAL_FIELDS = frozenset({"k_grid", "ecutwfc_ry", "ecutrho_ry", "degauss_ry",
                              "conv_thr_ry", "vacuum_angstrom"})
NUMERICAL_CHANGES = {
    "K": {"k_grid"}, "W": {"ecutwfc_ry"}, "R": {"ecutrho_ry"},
    "V": {"vacuum_angstrom"}, "S": {"degauss_ry"}, "C": NUMERICAL_FIELDS,
}
_HEX_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
REVIEWED_MONOLAYER_SHA256 = "0f7c7008993bb5fc712236c541f7946b6d185deadf6a63654bf90a0df0d7525e"
QE_LOCK_SHA256 = "fef07bf4b344ff2f30500ff8a489a5b8507273047cdc5b584f07d2e513db962f"


class LadderError(ValueError):
    """The numerical comparison was not predeclared consistently."""


@dataclass(frozen=True)
class FrozenRung:
    rung: str
    pair_id: str
    geometry_sha256: str
    input_sha256: tuple[str, str]  # parallel, antiparallel
    numerics: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class FrozenLadder:
    """Input hashes are frozen before running or viewing the SCFs."""

    anchor_id: str
    spacing_angstrom: Decimal
    structure_sha256: str
    model_sha256: str
    toolchain_sha256: tuple[tuple[str, str], ...]
    rungs: tuple[FrozenRung, ...]
    floor_mev_per_cr: Decimal
    min_abs_cr_moment: Decimal


@dataclass(frozen=True)
class RungResult:
    rung: str
    delta_internal_mev_per_cr: Decimal
    delta_tagged_mev_per_cr: Decimal
    summed_scf_accuracy_mev_per_cr: Decimal


@dataclass(frozen=True)
class LadderResult:
    status: str
    sign: str | None
    reasons: tuple[str, ...]
    rungs: tuple[RungResult, ...]
    tested_envelope_mev_per_cr: Decimal | None


def canonical_numerics(fields):
    """Canonical representation of the six explicit numeric controls."""
    if set(fields) != NUMERICAL_FIELDS or any(not isinstance(value, str) for value in fields.values()):
        raise LadderError("numerics must declare the six explicit controls as strings")
    try:
        grid = tuple(int(item) for item in fields["k_grid"].split())
        values = {key: Decimal(fields[key]) for key in NUMERICAL_FIELDS - {"k_grid"}}
    except (ValueError, ArithmeticError) as exc:
        raise LadderError("invalid decimal numerical control or k grid") from exc
    if len(grid) != 6 or min(grid[:2]) <= 0 or grid[2:] != (1, 0, 0, 0):
        raise LadderError("the numerical ladder requires an in-plane automatic zero-shift k grid")
    if any(not value.is_finite() or value <= 0 for value in values.values()):
        raise LadderError("all decimal numerical controls must be positive and finite")
    return tuple(sorted({"k_grid": " ".join(map(str, grid)),
                         **{key: str(value.normalize()) for key, value in values.items()}}.items()))


def _validate_schedule(rungs):
    previous = None
    for rung in rungs:
        values = dict(rung.numerics)
        if canonical_numerics(values) != rung.numerics:
            raise LadderError(f"{rung.rung}: stored numerical settings must be canonical")
        if previous is not None:
            changes = {key for key, value in values.items() if value != previous[key]}
            if changes != NUMERICAL_CHANGES[rung.rung]:
                raise LadderError(f"{rung.rung}: numerical changes do not match the declared ladder")
            for key in changes:
                before, after = previous[key], values[key]
                if key == "k_grid":
                    old_grid = tuple(map(int, before.split()))[:2]
                    grid = tuple(map(int, after.split()))[:2]
                    if any(a < b for a, b in zip(grid, old_grid)):
                        raise LadderError(f"{rung.rung}: k mesh became coarser")
                elif key in ("degauss_ry", "conv_thr_ry"):
                    if Decimal(after) >= Decimal(before):
                        raise LadderError(f"{rung.rung}: {key} must decrease")
                elif Decimal(after) <= Decimal(before):
                    raise LadderError(f"{rung.rung}: {key} must increase")
        previous = values


def _validate_frozen(plan):
    digest_values = [plan.structure_sha256, plan.model_sha256]
    if plan.anchor_id not in {"AB", "ABprime"}:
        raise LadderError("select exactly one reviewed anchor")
    if not isinstance(plan.spacing_angstrom, Decimal) or not plan.spacing_angstrom.is_finite() or plan.spacing_angstrom <= 0:
        raise LadderError("frozen spacing must be a positive finite Decimal")
    if not isinstance(plan.floor_mev_per_cr, Decimal) or not plan.floor_mev_per_cr.is_finite() or plan.floor_mev_per_cr < 0:
        raise LadderError("frozen numerical floor must be a nonnegative finite Decimal")
    if not isinstance(plan.min_abs_cr_moment, Decimal) or not plan.min_abs_cr_moment.is_finite() or plan.min_abs_cr_moment < 0:
        raise LadderError("frozen local moment floor must be a nonnegative finite Decimal")
    if tuple(rung.rung for rung in plan.rungs) != NUMERICAL_RUNGS:
        raise LadderError("freeze the exact numerical sequence A,K,W,R,V,S,C")
    _validate_schedule(plan.rungs)
    pair_ids = [rung.pair_id for rung in plan.rungs]
    if any(not isinstance(ident, str) or not ident.strip() for ident in pair_ids) or len(set(pair_ids)) != len(pair_ids):
        raise LadderError("every rung needs a distinct frozen pair identifier")
    tools = dict(plan.toolchain_sha256)
    if len(plan.toolchain_sha256) != len(TOOLCHAIN_ROLES) or set(tools) != set(TOOLCHAIN_ROLES):
        raise LadderError("freeze the executable, lock, Cr and I artifact digests")
    digest_values.extend(tools.values())
    deck_digests = []
    for spec in plan.rungs:
        digest_values.append(spec.geometry_sha256)
        if len(spec.input_sha256) != 2:
            raise LadderError("each rung needs two input digests in seed order")
        deck_digests.extend(spec.input_sha256)
    if len(set(deck_digests)) != len(deck_digests):
        raise LadderError("frozen decks cannot be reused across rungs")
    if any(not isinstance(value, str) or not _HEX_DIGEST.fullmatch(value)
           for value in [*digest_values, *deck_digests]):
        raise LadderError("frozen artifact identities must be lowercase SHA-256 digests")


def reviewed_anchor_sha256(anchor_id: str, spacing_angstrom: Decimal) -> str:
    """Derive a physical structure pin from the reviewed inputs, independently of logs."""
    from analysis.cri3_geometry import DEFAULT_MONOLAYER, _read_json, build_manifest
    from analysis.cri3_pair_packet import _structure_digest
    from analysis.cri3_replay import DEFAULT, load_reference

    if not isinstance(spacing_angstrom, Decimal) or not spacing_angstrom.is_finite() or spacing_angstrom <= 0:
        raise LadderError("reviewed anchor spacing must be a positive finite Decimal")
    mono = _read_json(DEFAULT_MONOLAYER, "monolayer")
    canonical = json.dumps(mono, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    if hashlib.sha256(canonical).hexdigest() != REVIEWED_MONOLAYER_SHA256:
        raise LadderError("monolayer differs from the reviewed structural input")
    manifest = build_manifest(load_reference(DEFAULT), mono, float(spacing_angstrom), 18.0)
    anchors = [row for row in manifest["anchors"] if row["id"] == anchor_id]
    if len(anchors) != 1:
        raise LadderError("unknown reviewed anchor")
    return _structure_digest(anchors[0])


def reviewed_toolchain_sha256() -> tuple[tuple[str, str], ...]:
    """The executable, dependency lock (LF) and two reviewed UPF artifact pins."""
    from analysis.cri3_qe_dry_run import PSEUDOPOTENTIALS
    from analysis.cri3_qe_verify import QE_SHA256

    return (
        ("executable", QE_SHA256), ("lock", QE_LOCK_SHA256),
        ("Cr", PSEUDOPOTENTIALS["Cr"]["sha256"]), ("I", PSEUDOPOTENTIALS["I"]["sha256"]),
    )


def freeze_ladder(inputs, *, anchor_id, spacing_angstrom, expected_structure_sha256,
                  reviewed_model_sha256, expected_toolchain_sha256, expected_numerics,
                  floor_mev_per_cr, min_abs_cr_moment):
    """Accept an ordered set of input-only attestations and independent review pins.

    No stdout or PairResult is admitted. The expected model fingerprint comes
    from reviewing the intended method and actual input deck before execution.
    """
    from analysis.cri3_pair_packet import PairInputs

    accepted = []
    toolchain = dict(expected_toolchain_sha256)
    if set(expected_numerics) != set(NUMERICAL_RUNGS):
        raise LadderError("declare the numeric controls at every rung before freeze")
    for rung, pair in inputs:
        if not isinstance(pair, PairInputs):
            raise LadderError(f"{rung}: freeze requires input-only attestation")
        role = pair.artifact_sha256_by_role
        if pair.anchor_id != anchor_id or pair.spacing_angstrom != spacing_angstrom:
            raise LadderError(f"{rung}: anchor or spacing differs from the reviewed reference")
        if pair.structure_sha256 != expected_structure_sha256:
            raise LadderError(f"{rung}: structure differs from the independently reviewed reference")
        if pair.model_sha256 != reviewed_model_sha256:
            raise LadderError(f"{rung}: method differs from the reviewed model fingerprint")
        if any(role.get(key) != toolchain.get(key) for key in TOOLCHAIN_ROLES):
            raise LadderError(f"{rung}: executable, lock or pseudopotential differs from its pin")
        if rung not in expected_numerics:
            raise LadderError(f"unknown numerical rung {rung}")
        planned = canonical_numerics(expected_numerics[rung])
        if canonical_numerics(pair.numerics) != planned:
            raise LadderError(f"{rung}: the input does not implement its declared numerical settings")
        accepted.append(FrozenRung(rung, pair.pair_id, role["geometry"],
                                   (role["parallel_input"], role["antiparallel_input"]), planned))
    frozen = FrozenLadder(anchor_id, spacing_angstrom, expected_structure_sha256, reviewed_model_sha256,
                          tuple(expected_toolchain_sha256), tuple(accepted), floor_mev_per_cr, min_abs_cr_moment)
    _validate_frozen(frozen)
    return frozen


def replay_ladder(plan: FrozenLadder, observed: Mapping[str, PairResult]) -> LadderResult:
    """Preserve ordered differences and abstain rather than filling gaps.

    This function assumes the plan was reviewed and frozen before outputs and
    the supplied objects were created by the matched-packet verifier. It does
    not replay job launches or turn the tested sensitivity into a bound.
    """
    _validate_frozen(plan)
    faults = []
    rows = []
    stdout_seen = set()
    extra = set(observed) - set(NUMERICAL_RUNGS)
    if extra:
        faults.append("unexpected rungs: " + ", ".join(sorted(extra)))
    toolchain = dict(plan.toolchain_sha256)
    for spec in plan.rungs:
        label = spec.rung
        pair = observed.get(label)
        if not isinstance(pair, PairResult):
            faults.append(f"{label}: eligible pair missing")
            continue
        bindings = pair.artifact_sha256_by_role
        if (pair.pair_id, pair.anchor_id, pair.spacing_angstrom) != (
            spec.pair_id, plan.anchor_id, plan.spacing_angstrom
        ):
            faults.append(f"{label}: frozen pair, anchor or spacing mismatch")
        elif pair.structure_sha256 != plan.structure_sha256 or pair.model_sha256 != plan.model_sha256:
            faults.append(f"{label}: structure or physical-model fingerprint changed")
        elif any(bindings.get(role) != toolchain[role] for role in TOOLCHAIN_ROLES):
            faults.append(f"{label}: executable, lock or pseudopotential changed")
        elif bindings.get("geometry") != spec.geometry_sha256 or (
            bindings.get("parallel_input"), bindings.get("antiparallel_input")
        ) != spec.input_sha256:
            faults.append(f"{label}: geometry or deck not in the freeze")
        elif (pair.parallel_order, pair.antiparallel_order) != ("parallel", "antiparallel"):
            faults.append(f"{label}: final magnetic states do not match the paired target")
        elif pair.min_abs_cr_moment_used != plan.min_abs_cr_moment:
            faults.append(f"{label}: local moment floor changed")
        else:
            currently_seen = {bindings.get("parallel_stdout"), bindings.get("antiparallel_stdout")}
            if len(currently_seen) != 2 or None in currently_seen or currently_seen & stdout_seen:
                faults.append(f"{label}: reused or unbound stdout")
                continue
            stdout_seen.update(currently_seen)
            tagged = ((pair.antiparallel_tagged_energy_ry - pair.parallel_tagged_energy_ry)
                      * RY_TO_MEV_CODATA_2022 / Decimal(4))
            rows.append(RungResult(label, pair.delta_mev_per_cr, tagged, pair.summed_accuracy_mev_per_cr))
    if faults:
        return LadderResult("incomplete", None, tuple(faults), tuple(rows), None)

    resolution_floor = plan.floor_mev_per_cr
    last = rows[-1]
    moves = [abs(after.delta_internal_mev_per_cr - before.delta_internal_mev_per_cr)
             for before, after in zip(rows, rows[1:])]
    envelope = last.summed_scf_accuracy_mev_per_cr + sum(moves, Decimal(0))
    internal_signs = {resolution(row.delta_internal_mev_per_cr, row.summed_scf_accuracy_mev_per_cr,
                                 resolution_floor) for row in rows}
    if len(internal_signs) != 1 or "unresolved" in internal_signs:
        faults.append("internal-energy signs disagree or a rung is unresolved")
    if moves[-1] > resolution_floor:
        faults.append("combined confirmation differs from the preceding rung beyond the declared floor")
    for row in rows[-2:]:
        f = resolution(row.delta_tagged_mev_per_cr, row.summed_scf_accuracy_mev_per_cr, resolution_floor)
        e = resolution(row.delta_internal_mev_per_cr, row.summed_scf_accuracy_mev_per_cr, resolution_floor)
        if e == "unresolved" or f != e:
            faults.append(f"{row.rung}: internal and tagged energy do not establish the same clear sign")
    final = resolution(last.delta_internal_mev_per_cr, envelope, resolution_floor)
    if final == "unresolved":
        faults.append("tested sensitivity envelope or numerical floor reaches zero")
    if faults:
        return LadderResult("unresolved", None, tuple(faults), tuple(rows), envelope)
    return LadderResult("resolved", final, (), tuple(rows), envelope)
