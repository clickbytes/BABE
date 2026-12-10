"""Exercise the actual atlas JavaScript against a temporary local server."""

import csv
import os
import subprocess
import tempfile
import threading
from pathlib import Path

from atlas.__main__ import ROOT, ThreadingHTTPServer, fingerprint, handler_for
from atlas.datasets import load_atlas


def verify_csv_exports(directory, dataset):
    with (directory / "atoms.csv").open(newline="", encoding="utf-8") as file:
        atoms = list(csv.DictReader(file))
    with (directory / "nuclei.csv").open(newline="", encoding="utf-8") as file:
        nuclei = list(csv.DictReader(file))
    for rows, source, unit in ((atoms, "ionization", "eV"), (nuclei, "nuclides", "MeV total")):
        assert rows, "comparison scope has no exported data"
        assert {row["dataset_sha256"] for row in rows} == {dataset["fingerprint"]}
        assert {row["reference_sha256"] for row in rows} == {dataset["sources"][source]["sha256"]}
        assert {row["unit"] for row in rows} == {unit}
    expected_atoms = {f"Z{row['z']}" for row in dataset["elements"] if row["period"] == 4}
    assert {row["object"] for row in atoms} == expected_atoms
    expected_ionization = {f"Z{row['z']}": row for row in dataset["ionization"]}
    for row in atoms:
        original = expected_ionization[row["object"]]
        assert row["reference_status"] == original["status"]
        for column, key in (("reference", "value"), ("reference_uncertainty", "uncertainty")):
            assert (None if not row[column] else float(row[column])) == original[key]
    expected_nuclei = {f"Z1N{row['n']}": row for row in dataset["nuclides"] if row["z"] == 1}
    assert {row["object"] for row in nuclei} == set(expected_nuclei)
    for row in nuclei:
        original = expected_nuclei[row["object"]]
        for column, key in (("reference", "b"), ("prediction", "prediction")):
            assert (None if not row[column] else float(row[column])) == original[key]
        if original["b"] is None or original["prediction"] is None:
            assert row["reference_minus_prediction"] == ""
        else:
            assert float(row["reference_minus_prediction"]) == original["b"] - original["prediction"]


def main():
    dataset = load_atlas(ROOT)
    dataset["fingerprint"] = fingerprint(dataset)
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dist) as directory:
        path = Path(directory)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(dataset, path)) as server:
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                subprocess.run(["node", "tests/atlas_ui_smoke.mjs", f"http://127.0.0.1:{server.server_port}/"],
                               cwd=ROOT, timeout=30, check=True,
                               env={**os.environ, "BABE_ATLAS_SMOKE_CSV": str(path)})
                verify_csv_exports(path, dataset)
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    main()
