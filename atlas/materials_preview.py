"""Export an offline, geometry-only CrI3 preview."""

import argparse
import json
from pathlib import Path

from analysis.cri3_geometry import ROOT, build_manifest
from analysis.cri3_replay import load_reference

TEMPLATE = Path(__file__).with_name("materials_preview.html")
OUTPUT = ROOT / "docs" / "materials-preview.html"
MARKER = "__BABE_MATERIALS_DATA__"
REFERENCES = [
    {"id": "S-0028", "title": "Wu et al. (2019), monolayer structural input",
     "url": "https://doi.org/10.1038/s41467-019-10325-7",
     "scope": "Source of the single-layer cell and atom positions, adapted from supplementary section L (CC BY 4.0)."},
    {"id": "S-0026", "title": "Wang et al. (2021), stacking translations",
     "url": "https://doi.org/10.1021/acs.jpcc.1c04311",
     "scope": "Source of the upper-layer translations. The displayed pair is not either paper's relaxed bilayer."},
    {"id": "S-0024", "title": "Sivadas et al. (2018), magnetic calculations",
     "url": "https://doi.org/10.1021/acs.nanolett.8b03321",
     "scope": "Literature comparison of magnetic alignments, not a result for the displayed coordinates."},
    {"id": "S-0025", "title": "Li et al. (2019), pressure experiments",
     "url": "https://doi.org/10.1038/s41563-019-0506-1",
     "scope": "Literature association between structure and magnetism under pressure, not a fixed-spacing test."},
]


def render_preview(root=ROOT):
    data = root / "data" / "materials"
    anchors = load_reference(data / "cri3_anchors.json")
    monolayer = json.loads((data / "cri3_monolayer.json").read_text(encoding="utf-8"))
    payload = {
        "schema": "babe-cri3-preview/1",
        "geometry": build_manifest(anchors, monolayer, 6.8, 15),
        "references": REFERENCES,
    }
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count(MARKER) != 1:
        raise ValueError("the materials template needs exactly one data marker")
    snapshot = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return template.replace(MARKER, snapshot.replace("<", r"\u003c"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    page = render_preview()
    if args.check:
        if not args.output.is_file() or args.output.read_text(encoding="utf-8") != page:
            parser.exit(1, "Materials preview is missing or stale. Run python -m atlas.materials_preview.\n")
        print("Materials preview matches the tracked geometry inputs.")
    else:
        args.output.write_text(page, encoding="utf-8")
        print(args.output)


if __name__ == "__main__":
    main()
