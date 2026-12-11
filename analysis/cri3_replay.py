"""Replay the source-reported CrI3 anchors without evaluating any new geometry."""

import argparse
import hashlib
import json
from fractions import Fraction
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "data" / "materials" / "cri3_anchors.json"
BABE_ENERGY = "E_AFM-E_FM"
SOURCE_ENERGY = "E_FM-E_AFM"
REFERENCE_SHA256 = "9a8e574f7d36da8db22bf128fc9554033e009262e9f8eff76fd7bbd83b5d40d2"


def load_reference(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["schema"] != "babe-cri3-anchors/1" or data["material"] != "CrI3" or data["layer_count"] != 2:
        raise ValueError("Unsupported literature reference")
    context = data["anchor_context"]
    if (context["evidence"], context["source_energy"], context["babe_energy"]) != (
            "literature-calculation", SOURCE_ENERGY, BABE_ENERGY):
        raise ValueError("Unexpected reference evidence or sign convention")
    rows = data["anchors"]
    if len(rows) != 2 or {row["id"] for row in rows} != {"AB", "ABprime"}:
        raise ValueError("Expected the two literature anchors")
    for row in rows:
        sign = {"parallel": 1, "antiparallel": -1}[row["preference"]]
        if type(row["babe_sign"]) is not int or row["babe_sign"] != sign:
            raise ValueError(f"{row['id']} has a reversed BABE sign")
        if row["geometry_ready"] is not False:
            raise ValueError(f"{row['id']} only supplies registry references")
        frames = {(item["source"], item["frame"]) for item in row["registries"]}
        if len(row["registries"]) != 2 or frames != {
                ("S-0026", "upper-from-unshifted"), ("S-0024", "bottom-from-AB")}:
            raise ValueError(f"{row['id']} is missing a source-specific registry frame")
        for item in row["registries"]:
            if len(item["shift"]) != 2 or any(not isinstance(value, str) for value in item["shift"]):
                raise ValueError(f"{row['id']} requires two exact fractional components")
            tuple(Fraction(value) for value in item["shift"])
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    if hashlib.sha256(canonical.encode()).hexdigest() != REFERENCE_SHA256:
        raise ValueError("Reference values differ from the reviewed anchor record")
    return data


def report(data):
    context = data["anchor_context"]
    print(f"{data['material']} bilayer: {context['evidence']} ({context['source']}, {context['locator']})")
    print(f"Figure 2: {SOURCE_ENERGY} in meV per bilayer cell; BABE: {BABE_ENERGY} per Cr")
    for row in data["anchors"]:
        print(f"{row['id']}: {row['preference']} (BABE sign {row['babe_sign']:+d}), {row['sensitivity']}")
        for item in row["registries"]:
            print(f"  {item['source']} {item['frame']}: ({', '.join(item['shift'])})")
    print("Both anchors are retrospective reference labels. Complete coordinate inputs and held-out labels are absent.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT)
    args = parser.parse_args(argv)
    try:
        report(load_reference(args.input))
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as error:
        parser.exit(1, f"CrI3 replay: {error}\n")


if __name__ == "__main__":
    main()
