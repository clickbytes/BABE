"""Strict parser for one QE 7.6 collinear SCF stdout result.

This module parses an already captured stdout string. It is not a QE runner,
workflow, or energy-difference scorer. Callers remain responsible for tying the
stdout to the exact input, binary, pseudopotentials, fresh output directory, and
restart policy used for the job.

The accepted output markers follow the QE 7.6 source formats in
``PW/src/electrons.f90`` (SCF convergence, tagged total energy, accuracy,
smearing/internal energy) and ``PW/src/report_mag.f90`` (format 1021):
https://raw.githubusercontent.com/QEF/q-e/qe-7.6/PW/src/electrons.f90
https://raw.githubusercontent.com/QEF/q-e/qe-7.6/PW/src/report_mag.f90

In QE's smearing output, the tagged ``! total energy`` is F = E - TS. It is
kept distinct from the optional ``internal energy E=F+TS`` line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal


_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][+-]?\d+)?"
_VERSION_RE = re.compile(r"^\s*Program\s+PWSCF\s+v\.7\.6(?:\s|$)", re.IGNORECASE | re.MULTILINE)
_ANY_PW_BANNER_RE = re.compile(r"^[ \t]*Program\s+PWSCF\s+v\.", re.IGNORECASE | re.MULTILINE)
_SCF_START_RE = re.compile(r"^\s*Self-consistent Calculation\s*$", re.IGNORECASE | re.MULTILINE)
_SCF_END_RE = re.compile(r"^\s*End of self-consistent calculation\s*$", re.IGNORECASE | re.MULTILINE)
_CONVERGED_RE = re.compile(r"^\s*convergence has been achieved in\s+(\d+)\s+iterations\s*$", re.IGNORECASE | re.MULTILINE)
_ITERATION_RE = re.compile(r"^[ \t]*iteration\s+#\s*(\d+)\b", re.IGNORECASE | re.MULTILINE)
_JOB_DONE_RE = re.compile(r"^\s*JOB DONE\.?\s*$", re.IGNORECASE | re.MULTILINE)
_ENERGY_RE = re.compile(rf"^\s*!\s*total energy\s*=\s*({_NUMBER})\s+Ry\s*$", re.IGNORECASE | re.MULTILINE)
_INTERNAL_ENERGY_RE = re.compile(rf"^\s*internal energy E=F\+TS\s*=\s*({_NUMBER})\s+Ry\s*$", re.IGNORECASE | re.MULTILINE)
_ACCURACY_RE = re.compile(rf"^\s*estimated scf accuracy\s*<\s*({_NUMBER})\s+Ry\s*$", re.IGNORECASE | re.MULTILINE)
_MAG_HEADER_RE = re.compile(r"^\s*Magnetic moment per site\b.*$", re.IGNORECASE | re.MULTILINE)
_MAG_ROW_RE = re.compile(
    rf"^\s*atom\s+(\d+)\s+\(R\s*=\s*({_NUMBER})\)\s+charge\s*=\s*({_NUMBER})\s+magn\s*=\s*({_NUMBER})\s*$",
    re.IGNORECASE | re.MULTILINE,
)
_FATAL_RE = re.compile(
    r"(?:Error in routine\b|convergence NOT achieved\b|MPI_ABORT\b|\bFATAL\b|\bSTOP\s+[1-9])",
    re.IGNORECASE,
)
_IONIC_RUN_RE = re.compile(
    r"(?:BFGS Geometry Optimization|Entering Dynamics|Begin final coordinates|"
    r"End of BFGS Geometry Optimization|Entering Molecular Dynamics)",
    re.IGNORECASE,
)


class QEParseError(ValueError):
    """The supplied output is not an eligible, unambiguous QE 7.6 SCF result."""


@dataclass(frozen=True)
class SCFResult:
    """Parsed values from one completed QE 7.6 collinear SCF calculation.

    ``tagged_total_energy_ry`` is the value on QE's ``! total energy`` line
    (F for smearing). ``internal_energy_ry`` is populated only when the
    separate ``E=F+TS`` line is present. Site moments are in Bohr magnetons.
    ``final_order`` is relative layer alignment, not an energy preference.
    """

    qe_version: str
    tagged_total_energy_ry: Decimal
    internal_energy_ry: Decimal | None
    estimated_scf_accuracy_ry: Decimal
    site_moments_bohr: dict[int, Decimal]
    final_order: Literal["parallel", "antiparallel", "unresolved"]
    reasons: tuple[str, ...]


def _one_match(pattern: re.Pattern[str], text: str, label: str) -> re.Match[str]:
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        raise QEParseError(f"expected exactly one {label}; found {len(matches)}")
    return matches[0]


def _decimal(value: str, label: str) -> Decimal:
    try:
        number = Decimal(value.replace("D", "E").replace("d", "e"))
    except InvalidOperation as exc:
        raise QEParseError(f"invalid numeric value for {label}: {value!r}") from exc
    if not number.is_finite():
        raise QEParseError(f"non-finite numeric value for {label}: {value!r}")
    return number


def _parse_final_site_block(segment: str) -> dict[int, Decimal]:
    headers = list(_MAG_HEADER_RE.finditer(segment))
    if not headers:
        raise QEParseError("no magnetic-moment-per-site block inside the SCF segment")

    # QE can print intermediate site blocks when report verbosity requests
    # them. Only the last block in the SCF segment is final-state evidence.
    header = headers[-1]
    block = segment[header.end():]
    rows = list(_MAG_ROW_RE.finditer(block))
    if len(rows) != 16:
        raise QEParseError(f"final site block must contain exactly 16 atom rows; found {len(rows)}")

    moments: dict[int, Decimal] = {}
    for row in rows:
        atom_index = int(row.group(1))
        if atom_index in moments:
            raise QEParseError(f"duplicate atom index {atom_index} in final site block")
        # Validate all printed columns. Charge and sphere radius are not
        # returned, but malformed/non-finite rows must not pass as evidence.
        _decimal(row.group(2), f"atom {atom_index} sphere radius")
        _decimal(row.group(3), f"atom {atom_index} charge")
        moments[atom_index] = _decimal(row.group(4), f"atom {atom_index} moment")
    if set(moments) != set(range(1, 17)):
        raise QEParseError("final site block indices must be the unique set 1..16")
    return moments


def _classify_order(
    moments: dict[int, Decimal],
    cr_layers: tuple[tuple[int, int], tuple[int, int]],
    threshold: Decimal,
) -> tuple[Literal["parallel", "antiparallel", "unresolved"], tuple[str, ...]]:
    if len(cr_layers) != 2 or any(len(layer) != 2 for layer in cr_layers):
        raise QEParseError("cr_layers must contain two layers with two Cr indices each")
    indices = [index for layer in cr_layers for index in layer]
    if any(type(index) is not int or index < 1 or index > 16 for index in indices):
        raise QEParseError("Cr site indices must be integers in the range 1..16")
    if len(set(indices)) != 4:
        raise QEParseError("the four Cr site indices must be unique")

    layer_signs: list[int] = []
    reasons: list[str] = []
    for layer_number, layer in enumerate(cr_layers, start=1):
        values = [moments[index] for index in layer]
        if any(abs(value) <= threshold for value in values):
            reasons.append(f"layer {layer_number} has a Cr moment at or below the threshold")
            layer_signs.append(0)
        elif (values[0] > 0) == (values[1] > 0):
            layer_signs.append(1 if values[0] > 0 else -1)
        else:
            reasons.append(f"layer {layer_number} Cr sites do not share one moment sign")
            layer_signs.append(0)

    if reasons or 0 in layer_signs:
        return "unresolved", tuple(reasons)
    if layer_signs[0] == layer_signs[1]:
        return "parallel", ()
    return "antiparallel", ()


def parse_scf(
    text: str,
    *,
    exit_code: int,
    cr_layers: tuple[tuple[int, int], tuple[int, int]],
    min_abs_cr_moment: Decimal,
    require_internal: bool = False,
) -> SCFResult:
    """Parse one eligible QE 7.6 collinear SCF stdout.

    ``cr_layers`` maps the two lower-layer and two upper-layer Cr atom indices
    from QE's one-based atom numbering. Caller-supplied ``exit_code`` must be
    the process exit status for this exact stdout. This function does not
    verify input provenance, restart isolation, or that the binary/decks match
    the output; those are caller responsibilities.
    Pass ``require_internal=True`` for the protocol's smeared internal-energy target.

    Invalid runs raise :class:`QEParseError`. A valid converged calculation
    whose layer moments fail the caller's magnitude/sign criterion returns
    ``final_order="unresolved"`` with explanatory ``reasons``.
    """
    if not isinstance(text, str):
        raise TypeError("text must be str")
    if type(exit_code) is not int or exit_code != 0:
        raise QEParseError(f"QE process exit code must be zero; got {exit_code!r}")
    if not isinstance(min_abs_cr_moment, Decimal):
        raise QEParseError("min_abs_cr_moment must be a Decimal")
    threshold = min_abs_cr_moment
    if not threshold.is_finite() or threshold < 0:
        raise QEParseError("min_abs_cr_moment must be finite and non-negative")

    _one_match(_ANY_PW_BANNER_RE, text, "PWSCF banner")
    version = _one_match(_VERSION_RE, text, "QE 7.6 version banner")
    if _FATAL_RE.search(text):
        raise QEParseError("QE output contains a fatal/error/nonconvergence marker")
    if _IONIC_RUN_RE.search(text):
        raise QEParseError("QE output contains an ionic optimization/dynamics marker, not a single-point SCF")

    start = _one_match(_SCF_START_RE, text, "SCF segment start")
    end = _one_match(_SCF_END_RE, text, "SCF segment end")
    if not version.start() < start.start() < end.start():
        raise QEParseError("QE banner and SCF segment markers are out of order")
    segment = text[start.end():end.start()]
    iterations = list(_ITERATION_RE.finditer(segment))
    if not iterations:
        raise QEParseError("no SCF iteration found")
    final_iteration = iterations[-1]
    moments = _parse_final_site_block(segment[final_iteration.end():])

    energy_match = _one_match(_ENERGY_RE, text, "tagged total energy")
    convergence = _one_match(_CONVERGED_RE, text, "SCF convergence marker")
    job_done = _one_match(_JOB_DONE_RE, text, "JOB DONE marker")
    if not (end.start() < energy_match.start() < convergence.start() < job_done.start()):
        raise QEParseError("expected End, tagged energy, convergence, and JOB DONE in QE 7.6 order")
    if final_iteration.group(1) != convergence.group(1):
        raise QEParseError("final SCF iteration does not match the convergence summary")
    tail = text[job_done.end():].strip()
    if tail and not re.fullmatch(r"=-{10,}=", tail):
        raise QEParseError("unexpected content follows JOB DONE; output may be appended or combined")

    # Non-converged iterations may print untagged accuracy values. Bind only
    # the single value printed after the final tagged total and before success.
    all_accuracy = list(_ACCURACY_RE.finditer(text))
    accuracy_matches = [
        item for item in all_accuracy
        if energy_match.end() < item.start() < convergence.start()
    ]
    if len(accuracy_matches) != 1:
        raise QEParseError(
            "expected exactly one estimated SCF accuracy after tagged total energy "
            f"and before convergence; found {len(accuracy_matches)}"
        )
    accuracy_match = accuracy_matches[0]
    if any(item != accuracy_match and not start.end() < item.start() < end.start()
           for item in all_accuracy):
        raise QEParseError("estimated SCF accuracy occurs outside its SCF or convergence segment")

    internal_matches = list(_INTERNAL_ENERGY_RE.finditer(text))
    final_internal_matches = [
        item for item in internal_matches
        if accuracy_match.end() < item.start() < convergence.start()
    ]
    if len(final_internal_matches) > 1:
        raise QEParseError(
            "expected at most one internal energy E=F+TS line paired with tagged total; "
            f"found {len(final_internal_matches)}"
        )
    if any(item not in final_internal_matches and not start.end() < item.start() < end.start()
           for item in internal_matches):
        raise QEParseError("internal energy occurs outside its SCF or convergence segment")
    if require_internal and not final_internal_matches:
        raise QEParseError("registered target requires the final internal energy line")
    internal_energy: Decimal | None = None
    if final_internal_matches:
        internal_match = final_internal_matches[0]
        internal_energy = _decimal(internal_match.group(1), "internal energy E=F+TS")

    tagged_total = _decimal(energy_match.group(1), "tagged total energy F")
    accuracy = _decimal(accuracy_match.group(1), "estimated SCF accuracy")
    if accuracy < 0:
        raise QEParseError("estimated SCF accuracy is negative")
    order, reasons = _classify_order(moments, cr_layers, threshold)
    return SCFResult(
        qe_version="7.6",
        tagged_total_energy_ry=tagged_total,
        internal_energy_ry=internal_energy,
        estimated_scf_accuracy_ry=accuracy,
        site_moments_bohr=moments,
        final_order=order,
        reasons=reasons,
    )


__all__ = ["QEParseError", "SCFResult", "parse_scf"]
