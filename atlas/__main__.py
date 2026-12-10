"""Build, serve and export the BABE atlas using only the standard library."""

import argparse
import hashlib
import json
import math
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

from .datasets import AME, ELEMENTS, IONIZATION, _read_manifest, load_atlas
from .examples import render_examples
from .figure import render_figure
from .fileio import atomic_write
from .preview import OUTPUT as PREVIEW_OUTPUT, render_preview


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = Path(__file__).with_name("frontend.html")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def render(dataset, local=False):
    payload = canonical(dataset).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count("__ATLAS_DATA__") != 1:
        raise ValueError("Expected one atlas data placeholder")
    return template.replace("__ATLAS_LOCAL__", "true" if local else "false").replace("__ATLAS_DATA__", payload)


def fingerprint(dataset):
    return hashlib.sha256(canonical(dataset).encode("utf-8")).hexdigest()


def is_digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def coverage(dataset):
    return {
        "elements": len(dataset["elements"]),
        "electron_configurations": sum(bool(row.get("electron_configuration")) for row in dataset["elements"]),
        "ionization_status": dict(Counter(row["status"] for row in dataset["ionization"])),
        "nuclear_binding_status": dict(Counter(row["status"] for row in dataset["nuclides"])),
        "source_sha256": {name: entry["sha256"] for name, entry in dataset["sources"].items()},
    }


def archive_dataset(dataset):
    directory = ROOT / "external" / "atlas" / "versions"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (dataset["fingerprint"] + ".json")
    atomic_write(path, canonical(dataset).encode("utf-8"))


def archived_dataset(digest):
    if not is_digest(digest):
        raise ValueError("Invalid dataset fingerprint")
    path = ROOT / "external" / "atlas" / "versions" / (digest + ".json")
    dataset = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(dataset, dict) or dataset.pop("fingerprint", None) != digest or fingerprint(dataset) != digest:
        raise ValueError("Archived dataset contents no longer match their fingerprint")
    dataset["fingerprint"] = digest
    return dataset


def fetch_inputs():
    manifest = _read_manifest(ROOT)
    for relative in (ELEMENTS, IONIZATION, AME):
        entry = manifest[relative]
        path = ROOT / relative
        if (path.is_file() and path.stat().st_size == entry["size"]
                and hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]):
            print(f"Verified cached {relative}")
            continue
        url = entry["source"].split()[0]
        request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(request, timeout=30) as response:
            data = response.read(entry["size"] + 1)
        if len(data) != entry["size"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError(f"{relative} differs from the pinned input")
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, data)
        print(f"Fetched and verified {relative}")


def validate_run(session, dataset):
    if not isinstance(session, dict) or session.get("format") != "babe-atlas-session/1" or session.get("dataset") != dataset["fingerprint"]:
        raise ValueError("The session must name this exact dataset and supported format")
    state = session.get("state")
    question = session.get("question")
    if not isinstance(question, str) or len(question) > 400 or not isinstance(state, dict):
        raise ValueError("Invalid experiment question or state")
    required_state = {"domain", "view", "quantity", "angle", "experiment", "revealed", "reveals", "selected", "pinned"}
    if (set(session) - {"study"} != {"format", "dataset", "model", "question", "prediction", "result", "state"}
            or set(state) - {"atomAxis", "guideTarget", "userPrediction", "nuclearUnit", "shellGuides", "maskDependent"} != required_state):
        raise ValueError("Unexpected or missing experiment fields")
    if "study" in session:
        study = session["study"]
        if (not isinstance(study, dict) or set(study) != {"cohort", "criterion", "falsifier"}
                or any(not isinstance(value, str) or len(value) > 400 for value in study.values())):
            raise ValueError("Invalid research notes")
    if (state.get("domain") not in ("atom", "nucleus") or state.get("view") not in ("2d", "3d", "table")
            or state["domain"] == "atom" and state["view"] == "3d"
            or state.get("quantity") not in ("reference", "model", "residual")
            or state.get("atomAxis", "z") not in ("z", "group", "period")
            or state.get("nuclearUnit", "per-nucleon") not in ("total", "per-nucleon")
            or type(state.get("shellGuides", False)) is not bool
            or type(state.get("maskDependent", False)) is not bool
            or state.get("experiment") not in (None, "sulfur", "deuteron")
            or type(state.get("revealed")) is not bool
            or type(state.get("angle")) is not int or not 0 <= state["angle"] <= 360):
        raise ValueError("Invalid atlas controls")
    guided = state["experiment"] == "sulfur"
    guide_target = state.get("guideTarget", "Z16" if guided else None)
    forecast = state.get("userPrediction")
    guide_rows = {f"Z{row['z']}": row for row in dataset["experiments"]["sulfur"]["comparisons"]
                  if row["reference"] is not None}
    if guided and (not isinstance(guide_target, str) or guide_target not in guide_rows):
        raise ValueError("Unknown guided comparison target")
    if not guided and (guide_target is not None or forecast is not None or state["revealed"]):
        raise ValueError("Guided forecasts belong to the atomic comparison")
    if forecast is not None and (type(forecast) not in (int, float)
                                 or isinstance(forecast, float) and not math.isfinite(forecast)):
        raise ValueError("Expected a finite guided forecast or null")
    expected_reveals = [guide_target] if guided and state["revealed"] else []
    if state.get("reveals") != expected_reveals:
        raise ValueError("Reveal history does not match experiment state")
    result = session["result"]
    if not isinstance(result, dict) or set(result) != {"reference", "residual"}:
        raise ValueError("Invalid recorded result")
    if any(value is not None and (type(value) not in (int, float) or isinstance(value, float) and not math.isfinite(value))
           for value in (session["prediction"], result["reference"], result["residual"])):
        raise ValueError("Expected finite numerical results or null")

    atoms = {f"Z{row['z']}": row["z"] for row in dataset["elements"]}
    nuclei = {f"Z{row['z']}N{row['n']}": row for row in dataset["nuclides"]}
    selection = state.get("selected")
    pinned = state.get("pinned")
    if any(value is not None and not isinstance(value, str) for value in (selection, pinned)):
        raise ValueError("Invalid selection")
    domain = atoms if state["domain"] == "atom" else nuclei
    if (selection is not None and selection not in domain
            or pinned is not None and pinned not in atoms and pinned not in nuclei):
        raise ValueError("Unknown selected or pinned object")

    prediction = reference = model = None
    if selection in atoms:
        z = atoms[selection]
        observations = {row["z"]: row["value"] for row in dataset["ionization"]}
        comparisons = {row["z"]: row["prediction"] for row in dataset["experiments"]["sulfur"]["comparisons"]}
        prediction = comparisons.get(z)
        reference = observations.get(z)
        if selection == guide_target and guided and not state["revealed"]:
            reference = None
        if guided and not state["revealed"] and state.get("maskDependent") and guide_target == f"Z{z - 1}":
            prediction = None
        model = "period-above-step/1" if prediction is not None else None
    elif selection in nuclei:
        row = nuclei[selection]
        prediction, reference = row["prediction"], row["b"]
        model = "C-0031" if prediction is not None else None
    residual = reference - prediction if reference is not None and prediction is not None else None
    if session.get("model") != model or session.get("prediction") != prediction or session.get("result") != {"reference": reference, "residual": residual}:
        raise ValueError("Recorded values do not match the selected data and model")


def handler_for(dataset, runs):
    page = render(dataset, local=True).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, body, content_type="application/json"):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                self.respond(200, page, "text/html; charset=utf-8")
                return
            prefix = "/runs/"
            run_id = self.path[len(prefix):]
            if not self.path.startswith(prefix) or not is_digest(run_id):
                self.send_error(404)
                return
            try:
                with (runs / (run_id + ".json")).open("rb") as file:
                    content = file.read(65537)
            except FileNotFoundError:
                self.send_error(404, "Unknown atlas run")
                return
            except OSError:
                self.send_error(500, "Could not read the atlas run")
                return
            if len(content) > 65536 or hashlib.sha256(content).hexdigest() != run_id:
                self.send_error(409, "Stored run content does not match the identifier")
                return
            self.respond(200, content)

        def do_POST(self):
            if self.path != "/runs":
                self.send_error(404)
                return
            try:
                origin = self.headers.get("Origin")
                if origin != f"http://127.0.0.1:{self.server.server_port}":
                    self.send_error(403)
                    return
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 65536 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Expected a JSON experiment of at most 64 KiB")
                session = json.loads(self.rfile.read(size))
                validate_run(session, dataset)
                record = canonical(session).encode("utf-8")
            except ValueError as error:
                self.send_error(400, str(error))
                return
            run_id = hashlib.sha256(record).hexdigest()
            runs.mkdir(parents=True, exist_ok=True)
            destination = runs / f"{run_id}.json"
            atomic_write(destination, record)
            self.respond(200, canonical({"id": run_id}).encode("utf-8"))

    return Handler


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch")
    commands.add_parser("check", help="compare generated assets against the pinned source data")
    commands.add_parser("coverage", help="summarize the data available from the pinned sources")
    preview = commands.add_parser("preview", help="export two worked examples without the reference tables")
    preview.add_argument("--output", type=Path, default=PREVIEW_OUTPUT)
    preview.add_argument("--check", action="store_true", help="verify output without writing it")
    replay = commands.add_parser("replay", help="verify a saved comparison against its pinned dataset")
    replay.add_argument("session", type=Path)
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--dataset", metavar="SHA256", help="open a retained dataset instead of current inputs")
    export = commands.add_parser("export")
    export.add_argument("--output", type=Path, default=ROOT / "dist" / "atlas.html")
    export.add_argument("--dataset", metavar="SHA256", help="export a retained dataset instead of current inputs")
    args = parser.parse_args(argv)
    try:
        if args.command == "fetch":
            fetch_inputs()
            return
        if args.command == "replay":
            session = json.loads(args.session.read_text(encoding="utf-8"))
            if not isinstance(session, dict):
                raise ValueError("A session must be a JSON object")
            dataset = archived_dataset(session.get("dataset"))
            validate_run(session, dataset)
            print(canonical(session["result"]))
            return
        if args.command == "coverage":
            print(json.dumps(coverage(load_atlas(ROOT)), indent=2, sort_keys=True))
            return
        if args.command == "preview":
            content = render_preview(ROOT)
            if args.check:
                if args.output.read_text(encoding="utf-8") != content:
                    raise ValueError(f"{args.output} differs from the worked examples")
                print("Atlas preview matches the tracked examples.")
            else:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                atomic_write(args.output, content.encode("utf-8"))
                print(args.output.resolve())
            return
        if getattr(args, "dataset", None):
            dataset = archived_dataset(args.dataset)
        else:
            dataset = load_atlas(ROOT)
            dataset["fingerprint"] = fingerprint(dataset)
            if args.command != "check":
                archive_dataset(dataset)
        if args.command == "check":
            expected = {
                "docs/assets/atlas-deuterium.svg": render_figure(dataset),
                "data/atlas/worked-examples.json": render_examples(dataset),
            }
            for path, content in expected.items():
                if (ROOT / path).read_text(encoding="utf-8") != content:
                    raise ValueError(f"{path} differs from the verified calculation")
            print("Atlas figure and worked examples match the pinned inputs.")
            return
        if args.command == "export":
            args.output.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(args.output, render(dataset).encode("utf-8"))
            print(args.output.resolve())
        else:
            with ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(dataset, ROOT / "data" / "atlas" / "runs")) as server:
                print(f"Atlas available at http://127.0.0.1:{server.server_port}/", flush=True)
                server.serve_forever()
    except (OSError, ValueError) as error:
        parser.exit(1, f"Atlas: {error}\n")
    except KeyboardInterrupt:
        return


if __name__ == "__main__":
    main()
