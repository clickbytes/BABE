import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from atlas import __main__ as atlas_cli
from atlas.__main__ import ROOT, ThreadingHTTPServer, fingerprint, handler_for, render, validate_run
from atlas.datasets import sulfur_experiment
from atlas.preview import render_preview


class AtlasTest(unittest.TestCase):
    def test_current_sessions_hold_predictions_that_use_the_hidden_reference(self):
        data = {"fingerprint": "test", "elements": [{"z": 16}, {"z": 17}], "nuclides": [],
                "ionization": [{"z": 16, "value": 10.36}, {"z": 17, "value": 13.0}],
                "experiments": {"sulfur": {"comparisons": [
                    {"z": 16, "prediction": 9.57, "reference": 10.36},
                    {"z": 17, "prediction": 12.0, "reference": 13.0}]}}}
        session = {"format": "babe-atlas-session/1", "dataset": "test", "model": None,
                   "question": "", "prediction": None, "result": {"reference": 13.0, "residual": None},
                   "state": {"domain": "atom", "view": "2d", "quantity": "model", "angle": 0,
                             "experiment": "sulfur", "revealed": False, "reveals": [], "selected": "Z17",
                             "pinned": None, "maskDependent": True}}
        validate_run(session, data)
        session.update(model="period-above-step/1", prediction=12.0, result={"reference": 13.0, "residual": 1.0})
        with self.assertRaisesRegex(ValueError, "do not match"):
            validate_run(session, data)
        del session["state"]["maskDependent"]
        validate_run(session, data)
        session["state"].update(maskDependent=True, revealed=True, reveals=["Z16"])
        validate_run(session, data)

    def test_preview_comes_from_only_the_tracked_worked_examples(self):
        examples = json.loads((ROOT / "data" / "atlas" / "worked-examples.json").read_text(encoding="utf-8"))
        examples["ignored_bulk_catalogue"] = ["DO-NOT-INCLUDE"]
        examples["examples"][0]["unapproved_extra"] = "DO-NOT-INCLUDE"
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            isolated = Path(directory)
            data = isolated / "data" / "atlas"
            data.mkdir(parents=True)
            (data / "worked-examples.json").write_text(json.dumps(examples), encoding="utf-8")
            page = render_preview(isolated)
            self.assertIn(str(examples["examples"][0]["reference"]), page)
            self.assertIn(str(examples["examples"][1]["reference"]), page)
            self.assertNotIn("DO-NOT-INCLUDE", page)
            self.assertNotIn("__ATLAS_PREVIEW__", page)
            self.assertNotIn("__ATLAS_GUIDE__", page)
            self.assertFalse((isolated / "external").exists())

    def test_readme_preview_matches_its_template(self):
        stored = (ROOT / "docs" / "atlas-preview.html").read_text(encoding="utf-8")
        self.assertEqual(stored, render_preview())

    def test_guided_comparison_masks_the_saved_target_until_reveal(self):
        data = {"fingerprint": "test", "elements": [{"z": 17}], "nuclides": [],
                "ionization": [{"z": 17, "value": 13.0}],
                "experiments": {"sulfur": {"comparisons": [{"z": 17, "prediction": 12.0, "reference": 13.0}]}}}
        session = {"format": "babe-atlas-session/1", "dataset": "test", "model": "period-above-step/1",
                   "question": "Chlorine?", "prediction": 12.0, "result": {"reference": None, "residual": None},
                   "study": {"cohort": "Period-3 targets", "criterion": "Absolute error exceeds 1 eV",
                             "falsifier": "Lower held-out error for the predecessor"},
                   "state": {"domain": "atom", "view": "2d", "quantity": "model", "angle": 0,
                             "experiment": "sulfur", "revealed": False, "reveals": [], "atomAxis": "period",
                             "selected": "Z17", "pinned": None, "guideTarget": "Z17", "userPrediction": 12.5,
                             "nuclearUnit": "total", "shellGuides": True}}
        validate_run(session, data)
        session["result"] = {"reference": 13.0, "residual": 1.0}
        with self.assertRaisesRegex(ValueError, "do not match"):
            validate_run(session, data)
        session["state"].update(revealed=True, reveals=["Z17"])
        validate_run(session, data)
        session["state"]["reveals"] = ["Z16"]
        with self.assertRaisesRegex(ValueError, "history"):
            validate_run(session, data)
        session["state"].update(reveals=["Z17"], shellGuides="yes")
        with self.assertRaisesRegex(ValueError, "controls"):
            validate_run(session, data)
        session["state"]["shellGuides"] = True
        session["study"]["cohort"] = "x" * 401
        with self.assertRaisesRegex(ValueError, "research notes"):
            validate_run(session, data)
        session["study"]["cohort"] = "Period-3 targets"
        session["state"]["view"] = "3d"
        with self.assertRaisesRegex(ValueError, "controls"):
            validate_run(session, data)
        session["state"].update(view="2d", experiment=None, guideTarget=None, userPrediction=None, reveals=[])
        with self.assertRaisesRegex(ValueError, "Guided forecasts"):
            validate_run(session, data)

    def test_retained_snapshot_has_its_own_fingerprint(self):
        first = {"source": "initial"}
        first["fingerprint"] = fingerprint(first)
        next_version = {"source": "later"}
        next_version["fingerprint"] = fingerprint(next_version)
        with tempfile.TemporaryDirectory(dir=ROOT) as directory, patch.object(atlas_cli, "ROOT", Path(directory)):
            atlas_cli.archive_dataset(first)
            atlas_cli.archive_dataset(next_version)
            self.assertEqual(atlas_cli.archived_dataset(first["fingerprint"]), first)
            self.assertEqual(atlas_cli.archived_dataset(next_version["fingerprint"]), next_version)
            archived = Path(directory) / "external" / "atlas" / "versions" / (first["fingerprint"] + ".json")
            archived.write_text(json.dumps({**first, "source": "modified"}))
            with self.assertRaisesRegex(ValueError, "no longer match"):
                atlas_cli.archived_dataset(first["fingerprint"])

    def test_artifact_embeds_data_without_closing_script(self):
        data = {"question": "</script>"}
        page = render(data)
        self.assertIn(r"\u003c/script\u003e", page)
        self.assertNotIn("__ATLAS_DATA__", page)
        self.assertNotIn("__ATLAS_LOCAL__", page)
        self.assertEqual(fingerprint(data), fingerprint(json.loads(json.dumps(data))))

    def test_sulfur_reuses_the_same_rule_for_its_cohort(self):
        rows = [
            {"z": z, "value": energy, "status": "evaluated", "uncertainty": None}
            for z, energy in ((7, 14.53413), (8, 13.618055), (15, 10.486686), (16, 10.3600167))
        ]
        result = sulfur_experiment(rows)
        self.assertAlmostEqual(result["prediction"], 9.570611)
        self.assertAlmostEqual(result["residual"], 0.7894057)
        self.assertEqual([row["z"] for row in result["comparisons"]], [16])
        missing_target = sulfur_experiment([row for row in rows if row["z"] != 16])
        self.assertAlmostEqual(missing_target["prediction"], 9.570611)
        self.assertIsNone(missing_target["reference"])
        self.assertIsNone(missing_target["residual"])

    def test_server_saves_repeats_and_rejects_a_forged_result(self):
        data = {"fingerprint": "test", "elements": [{"z": 16}], "nuclides": [],
                "ionization": [{"z": 16, "value": 10.36}],
                "experiments": {"sulfur": {"comparisons": [{"z": 16, "prediction": 9.57, "reference": 10.36}]}}}
        session = {"format": "babe-atlas-session/1", "dataset": "test", "model": "period-above-step/1",
                   "question": "Sulfur?", "prediction": 9.57, "result": {"reference": None, "residual": None},
                   "state": {"domain": "atom", "view": "2d", "quantity": "reference", "angle": 0,
                             "experiment": "sulfur", "revealed": False, "reveals": [],
                             "selected": "Z16", "pinned": None}}
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            runs = Path(directory)
            with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(data, runs)) as server:
                url = f"http://127.0.0.1:{server.server_port}"
                thread = threading.Thread(target=server.serve_forever)
                thread.start()

                def save():
                    request = Request(url + "/runs", data=json.dumps(session).encode(),
                                      headers={"Content-Type": "application/json", "Origin": url})
                    with urlopen(request, timeout=5) as response:
                        return json.load(response)["id"]

                try:
                    with urlopen(url, timeout=5) as response:
                        self.assertIn(b"babe-atlas-session/1", response.read())
                    run_id = save()
                    self.assertEqual(save(), run_id)
                    self.assertEqual(json.loads((runs / (run_id + ".json")).read_text()), session)
                    with urlopen(url + "/runs/" + run_id, timeout=5) as response:
                        self.assertEqual(json.load(response), session)
                    for absent in ("0" * 64, "../"):
                        with self.assertRaises(HTTPError) as error:
                            urlopen(url + "/runs/" + absent, timeout=5)
                        self.assertEqual(error.exception.code, 404)
                        error.exception.close()
                    (runs / (run_id + ".json")).write_bytes(b"{}")
                    with self.assertRaises(HTTPError) as error:
                        urlopen(url + "/runs/" + run_id, timeout=5)
                    self.assertEqual(error.exception.code, 409)
                    error.exception.close()
                    session["result"]["reference"] = 999
                    with self.assertRaises(HTTPError) as error:
                        save()
                    self.assertEqual(error.exception.code, 400)
                    error.exception.close()
                finally:
                    server.shutdown()
                    thread.join()
