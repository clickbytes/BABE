"""Generate the README illustration from the atlas calculation."""

import argparse
from pathlib import Path

from .datasets import load_atlas
from .fileio import atomic_write


ROOT = Path(__file__).resolve().parents[1]


def render_figure(dataset):
    row = next(row for row in dataset["nuclides"] if (row["z"], row["n"]) == (1, 1))
    reference, prediction = row["b"], row["prediction"]
    axis = 435
    scale = 55
    model_x, reference_x = axis + scale * prediction, axis + scale * reference
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="780" height="270" viewBox="0 0 780 270" role="img" aria-labelledby="title summary">
<title id="title">Deuterium and the liquid-drop model</title>
<desc id="summary">AME2020 gives {reference:.3f} MeV, while the BABE model predicts {prediction:.3f} MeV for deuterium.</desc>
<rect width="780" height="270" rx="18" fill="#f3f6f1"/>
<g font-family="system-ui, sans-serif" fill="#173c36">
<text x="34" y="46" font-size="29" font-weight="700">A sign error for deuterium</text>
<text x="34" y="76" font-size="16">Total binding energy · MeV</text>
<line x1="140" y1="170" x2="680" y2="170" stroke="#718780"/>
<line x1="{axis}" y1="150" x2="{axis}" y2="190" stroke="#42635a" stroke-dasharray="3 3"/>
<circle cx="{model_x}" cy="170" r="8" fill="#a45b25"/>
<circle cx="{reference_x}" cy="170" r="8" fill="#16705d"/>
<text x="{model_x}" y="138" text-anchor="middle" font-size="19" font-weight="700">{prediction:+.3f}</text>
<text x="{reference_x}" y="138" text-anchor="middle" font-size="19" font-weight="700">{reference:+.3f}</text>
<text x="{model_x}" y="204" text-anchor="middle" font-size="15">Liquid-drop model</text>
<text x="{axis}" y="207" text-anchor="middle" font-size="15">0</text>
<text x="{reference_x}" y="204" text-anchor="middle" font-size="15">AME2020</text>
<text x="34" y="248" font-size="14">BABE C-0031 · The fit uses nuclei with mass number 16 and above.</text>
</g>
</svg>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "assets" / "atlas-deuterium.svg")
    args = parser.parse_args()
    atomic_write(args.output, render_figure(load_atlas(ROOT)).encode("utf-8"))


if __name__ == "__main__":
    main()
