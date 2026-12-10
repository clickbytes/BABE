"""Verify and normalize the atlas snapshots, then calculate its comparisons."""

import csv
import hashlib
import io
import json
import math
import re
from pathlib import Path

from analysis import binding_energy


ELEMENTS = "external/atlas/elements.json"
IONIZATION = "external/atlas/ionization.tsv"
AME = "external/ame2020/mass_1.mas20.txt"
PERIOD_GROUPS = (
    (1, 18),
    (1, 2, *range(13, 19)),
    (1, 2, *range(13, 19)),
    tuple(range(1, 19)),
    tuple(range(1, 19)),
    (1, 2, *([None] * 15), *range(4, 19)),
    (1, 2, *([None] * 15), *range(4, 19)),
)
POSITIONS = [
    (period, group)
    for period, groups in enumerate(PERIOD_GROUPS, 1)
    for group in groups
]


def _read_manifest(root):
    entries = {}
    with (root / "data/inputs.tsv").open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader((line for line in stream if not line.startswith("#")), delimiter="\t")
        for key, source, version, size, digest in filter(None, rows):
            if key in entries:
                raise ValueError(f"Duplicate input in manifest: {key}")
            entries[key] = {"source": source, "version": version, "size": int(size), "sha256": digest}
    return entries


def _verified_bytes(root, relative, entries):
    path = root / relative
    entry = entries.get(relative)
    if entry is None:
        raise ValueError(f"Missing manifest entry for {relative}")
    try:
        content = path.read_bytes()
    except FileNotFoundError as error:
        raise FileNotFoundError(f"Missing atlas snapshot: {path}. Run python -m atlas fetch.") from error
    digest = hashlib.sha256(content).hexdigest()
    if len(content) != entry["size"] or digest != entry["sha256"]:
        raise ValueError(f"Snapshot does not match the recorded size and SHA-256: {relative} ({digest})")
    return content


def parse_elements(content):
    """Keep element identity from PubChem with f-block group left unassigned."""
    data = json.loads(content)["Table"]
    fields = data["Columns"]["Column"]
    elements = []
    seen = set()
    for row in data["Row"]:
        values = dict(zip(fields, row["Cell"], strict=True))
        z = int(values["AtomicNumber"])
        if z in seen or not 1 <= z <= len(POSITIONS):
            raise ValueError(f"Invalid or duplicate atomic number in element catalogue: {z}")
        seen.add(z)
        period, group = POSITIONS[z - 1]
        elements.append({"z": z, "symbol": values["Symbol"], "name": values["Name"],
                         "period": period, "group": group,
                         "electron_configuration": values.get("ElectronConfiguration", "").strip() or None})
    if len(elements) != len(POSITIONS):
        raise ValueError("Incomplete element catalogue")
    return sorted(elements, key=lambda row: row["z"])


def _header(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _cell(text):
    text = text.strip()
    if text.startswith('="') and text.endswith('"'):
        return text[2:-1].strip()
    return text


def _number(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"Nonfinite source number: {text}")
    return value


def _energy(text):
    if text in ("", "-", "—"):
        return None, "missing"
    if text.startswith("[") and text.endswith("]"):
        return _number(text[1:-1]), "estimated"
    if text.startswith("(") and text.endswith(")"):
        return _number(text[1:-1]), "theoretical"
    return _number(text), "evaluated"


def parse_ionization(content):
    """Read NIST ASD delimited neutral-ground-state energies and flags in eV."""
    source = content.decode("utf-8-sig")
    if not source.strip():
        raise ValueError("NIST export is empty")
    header = source.splitlines()[0]
    reader = csv.reader(io.StringIO(source), delimiter="\t" if "\t" in header else ",")
    fields = [_header(name) for name in next(reader)]
    required = {"atnum", "atomicnumber", "z"}
    z_key = next((name for name in fields if name in required), None)
    energy_key = next((name for name in fields if name in ("ionizationenergyev", "energyev")), None)
    if not z_key or not energy_key:
        raise ValueError("NIST export needs an atomic number and ionization energy in eV")
    unc_key = next((name for name in fields if name.startswith("uncertainty")), None)
    data = {}
    for line in reader:
        if line and line[0].strip() == "Notes:":
            break
        if not any(cell.strip() for cell in line):
            continue
        row = dict(zip(fields, map(_cell, line)))
        charge = row.get("ioncharge")
        spectrum = row.get("spname") or row.get("spectrumname")
        if charge is not None and charge not in ("0", "0+", "+0"):
            continue
        if spectrum and not re.fullmatch(r"[A-Z][a-z]?\s+I", spectrum):
            continue
        z = int(row[z_key])
        if z in data or not 1 <= z <= len(POSITIONS):
            raise ValueError(f"Invalid or duplicate neutral spectrum atomic number: {z}")
        energy = row[energy_key]
        if energy:
            energy = (row.get("prefix", row.get("ionizationenergyprefix", "")) + energy
                      + row.get("suffix", row.get("ionizationenergysuffix", "")))
        value, status = _energy(energy)
        uncertainty, _ = _energy(row.get(unc_key, ""))
        data[z] = {"z": z, "value": value, "uncertainty": uncertainty, "status": status}
    if not data:
        raise ValueError("NIST export contains no neutral spectra")
    return [data.get(z, {"z": z, "value": None, "uncertainty": None, "status": "missing"})
            for z in range(1, len(POSITIONS) + 1)]


def parse_nuclides(content):
    """Reuse the C-0031 fit and retain estimated AME rows for display only."""
    lines = []
    for line in content.decode("ascii", errors="replace").splitlines():
        row = binding_energy.parse_line(line)
        if row is not None:
            lines.append((row, line[54:67].strip(), line[68:78].strip()))
    experimental = binding_energy.experimental([row for row, _, _ in lines])
    coefficients = binding_energy.fit([row for row in experimental if row["a"] >= 16])
    heavy_coefficients = binding_energy.fit([row for row in experimental if row["a"] >= 60])
    nuclides = {}
    for (z, n, a, symbol, ba, unc, measured), raw, raw_unc in lines:
        if z < 1:
            continue
        status = "measured" if measured else "missing"
        if "#" in raw:
            status = "estimated"
            ba = _number(raw.replace("#", "."))
            unc = _number(raw_unc.replace("#", ".")) if raw_unc and "*" not in raw_unc else None
        if (z, n) in nuclides:
            raise ValueError(f"Duplicate nuclide in AME2020: Z={z}, N={n}")
        nuclides[z, n] = {
            "z": z, "n": n, "a": a, "symbol": symbol, "status": status,
            "b": a * ba / 1000 if ba is not None else None,
            "uncertainty": a * unc / 1000 if unc is not None else None,
            "prediction": binding_energy.formula(coefficients, z, n) if a >= 2 else None,
            "heavy_fit_prediction": binding_energy.formula(heavy_coefficients, z, n) if a >= 2 else None,
        }
    return [nuclides[key] for key in sorted(nuclides)]


def sulfur_experiment(ionization):
    """Apply the period-2 step to the corresponding period-3 pair."""
    energies = {row["z"]: row["value"] for row in ionization if row["status"] == "evaluated"}
    comparisons = []
    for z in range(12, 19):
        keys = (z - 1, z - 8, z - 9)
        if any(energies.get(key) is None for key in keys):
            continue
        left, earlier_right, earlier_left = (energies[key] for key in keys)
        reference = energies.get(z)
        prediction = left + (earlier_right - earlier_left)
        comparisons.append({
            "z": z, "prediction": prediction, "reference": reference,
            "residual": reference - prediction if reference is not None else None,
            "persistence": left,
            "persistence_residual": reference - left if reference is not None else None,
        })
    sulfur = next((row for row in comparisons if row["z"] == 16), {})
    return {**sulfur, "comparisons": comparisons}


def nuclear_shell_summary(nuclides):
    """Reproduce the C-0031 contrasts on the primary fit population."""
    fit_rows = [row for row in nuclides if row["status"] == "measured" and row["a"] >= 16]
    coefficients = binding_energy.fit(fit_rows)
    summary = {}
    for axis, counts in (("z", binding_energy.PROTON_MAGIC), ("n", binding_energy.NEUTRON_MAGIC)):
        contrasts = binding_energy.shell_contrast(coefficients, fit_rows, axis, counts)
        summary[axis] = [{"count": count, "contrast_mev": contrast if at and nearby else None,
                          "at": at, "nearby": nearby}
                         for count, (contrast, at, nearby) in contrasts.items()]
    return summary


def load_atlas(root: Path):
    """Load verified snapshots without network access."""
    entries = _read_manifest(root)
    elements = parse_elements(_verified_bytes(root, ELEMENTS, entries))
    ionization = parse_ionization(_verified_bytes(root, IONIZATION, entries))
    ame = _verified_bytes(root, AME, entries)
    if entries[AME]["sha256"] != binding_energy.SHA256:
        raise ValueError("AME2020 manifest checksum differs from the C-0031 input")
    nuclides = parse_nuclides(ame)
    return {
        "elements": elements,
        "ionization": ionization,
        "nuclides": nuclides,
        "nuclear_shell_guides": {"z": list(binding_energy.PROTON_MAGIC),
                                 "n": list(binding_energy.NEUTRON_MAGIC)},
        "nuclear_shell_contrasts": nuclear_shell_summary(nuclides),
        "sources": {"elements": entries[ELEMENTS], "ionization": entries[IONIZATION],
                    "nuclides": entries[AME]},
        "experiments": {"sulfur": sulfur_experiment(ionization)},
    }
