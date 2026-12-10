"""Write the two worked atlas comparisons as compact, reproducible evidence."""

import json
from statistics import fmean
from pathlib import Path

from .datasets import load_atlas
from .fileio import atomic_write


ROOT = Path(__file__).resolve().parents[1]


def display_number(value):
    return round(value, 9) if value is not None else None


def build_examples(dataset):
    nucleus = next(row for row in dataset["nuclides"] if (row["z"], row["n"]) == (1, 1))
    sulfur = dataset["experiments"]["sulfur"]
    paired = [row for row in sulfur["comparisons"] if row["residual"] is not None
              and row["persistence_residual"] is not None]
    return {
        "format": "babe-atlas-examples/1",
        "status": "retrospective",
        "decimal_places": 9,
        "examples": [
            {"object": "S", "quantity": "First ionization energy", "unit": "eV",
             "model": "period-above-step/1", "reference_sha256": dataset["sources"]["ionization"]["sha256"],
             "prediction": display_number(sulfur["prediction"]), "reference": display_number(sulfur["reference"]),
             "reference_minus_prediction": display_number(sulfur["residual"]),
             "alternative_model": "same-period-predecessor/1",
             "alternative_prediction": display_number(sulfur["persistence"]),
             "reference_minus_alternative": display_number(sulfur["persistence_residual"]),
             "cohort_count": len(paired),
             "cohort_mean_absolute_residual": display_number(fmean(abs(row["residual"]) for row in paired)) if paired else None,
             "cohort_mean_absolute_alternative_residual": (
                 display_number(fmean(abs(row["persistence_residual"]) for row in paired)) if paired else None)},
            {"object": "H-2", "quantity": "Total binding energy", "unit": "MeV",
             "model": "C-0031", "reference_sha256": dataset["sources"]["nuclides"]["sha256"],
             "prediction": display_number(nucleus["prediction"]), "reference": display_number(nucleus["b"]),
             "reference_minus_prediction": display_number(nucleus["b"] - nucleus["prediction"]),
             "alternative_model": "I-0014 fit with A >= 60",
             "alternative_prediction": display_number(nucleus["heavy_fit_prediction"])},
        ],
    }


def main():
    dataset = load_atlas(ROOT)
    output = ROOT / "data" / "atlas" / "worked-examples.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(output, render_examples(dataset).encode("utf-8"))


def render_examples(dataset):
    return json.dumps(build_examples(dataset), indent=2, allow_nan=False) + "\n"


if __name__ == "__main__":
    main()
