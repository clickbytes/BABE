"""Build an offline display of the two tracked worked examples."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = Path(__file__).with_name("preview.html")
OUTPUT = ROOT / "docs" / "atlas-preview.html"
GUIDE = "https://github.com/clickbytes/BABE/tree/main/atlas"


def render_preview(root=ROOT):
    examples = json.loads((root / "data" / "atlas" / "worked-examples.json").read_text(encoding="utf-8"))
    if examples.get("format") != "babe-atlas-examples/1":
        raise ValueError("Unsupported worked examples format")
    if (examples.get("status") != "retrospective"
            or {row.get("object") for row in examples.get("examples", ())} != {"S", "H-2"}
            or len(examples["examples"]) != 2):
        raise ValueError("The preview requires only the sulfur and deuteron examples")
    fields = {
        "object", "quantity", "unit", "model", "reference_sha256", "prediction", "reference",
        "reference_minus_prediction", "alternative_model", "alternative_prediction",
        "reference_minus_alternative", "cohort_count", "cohort_mean_absolute_residual",
        "cohort_mean_absolute_alternative_residual",
    }
    data = {"examples": [{key: value for key, value in row.items() if key in fields}
                         for row in examples["examples"]]}
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count("__ATLAS_PREVIEW__") != 1 or template.count("__ATLAS_GUIDE__") != 1:
        raise ValueError("The preview needs one data placeholder and one guide placeholder")
    return template.replace("__ATLAS_PREVIEW__", payload).replace("__ATLAS_GUIDE__", GUIDE)
