"""Replay a reviewed iteration plan and render an offline dependency graph."""

import argparse
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,62}\Z")
RECORD = re.compile(r"[IT]-\d{4}\Z")
SCHEMA = "babe-iteration-plan/1"
MARKER = "__BABE_PLAN_DATA__"
LEGACY_ITERATIONS = frozenset(f"I-{number:04d}" for number in range(1, 15))


class PlanError(ValueError):
    """A malformed graph or impossible event."""


def _label(value, topic):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise PlanError(f"{topic} must be a non-empty trimmed string")
    return value


def _identifier(value, topic):
    if not NAME.fullmatch(_label(value, topic)):
        raise PlanError(f"{topic} is not a valid identifier")
    return value


def _object(raw, required, topic):
    if not isinstance(raw, dict) or set(raw) != required:
        raise PlanError(f"{topic} must contain exactly {', '.join(sorted(required))}")


def replay(raw):
    """Validate definition and replay recorded events into readiness and history."""
    _object(raw, {"schema", "name", "record", "title", "nodes", "events"}, "plan")
    if raw["schema"] != SCHEMA:
        raise PlanError("unsupported plan schema")
    name = _identifier(raw["name"], "plan name")
    record = _label(raw["record"], "record")
    if not RECORD.fullmatch(record):
        raise PlanError("record must be an iteration or task id")
    title = _label(raw["title"], "title")
    if not isinstance(raw["nodes"], list) or not raw["nodes"]:
        raise PlanError("plan must define at least one node")
    if not isinstance(raw["events"], list):
        raise PlanError("events must be a list")
    nodes = {}
    for spec in raw["nodes"]:
        _object(spec, {"id", "title", "kind", "requires", "owner", "reviewer"}, "node")
        key = _identifier(spec["id"], "node id")
        if key in nodes:
            raise PlanError(f"duplicate node {key}")
        _label(spec["title"], f"{key} title")
        owner = _identifier(spec["owner"], f"{key} owner")
        reviewer = spec["reviewer"]
        if spec["kind"] not in ("work", "review", "decision"):
            raise PlanError(f"{key}: kind must be work, review or decision")
        if spec["kind"] == "decision":
            if reviewer is not None:
                raise PlanError(f"{key}: decision has an owner, not a reviewer")
        elif _identifier(reviewer, f"{key} reviewer").casefold() == owner.casefold():
            raise PlanError(f"{key}: review must be independent of the owner")
        required = spec["requires"]
        if not isinstance(required, list) or any(not isinstance(d, str) for d in required):
            raise PlanError(f"{key}: dependencies must be a list of node ids")
        if len(set(required)) != len(required):
            raise PlanError(f"{key}: duplicate dependency")
        nodes[key] = {**spec, "status": "waiting", "note": ""}

    for key, node in nodes.items():
        for dep in node["requires"]:
            if dep not in nodes:
                raise PlanError(f"{key}: unknown dependency {dep}")
    layers, placed = [], set()
    while len(placed) != len(nodes):
        layer = [key for key, node in nodes.items()
                 if key not in placed and set(node["requires"]) <= placed]
        if not layer:
            raise PlanError("dependency graph contains a cycle")
        layers.append(layer)
        placed.update(layer)

    def available(node):
        return all(nodes[d]["status"] == "done" for d in node["requires"])

    for i, event in enumerate(raw["events"], 1):
        _object(event, {"node", "actor", "action", "note"}, f"event {i}")
        key = _identifier(event["node"], f"event {i} node")
        actor = _identifier(event["actor"], f"event {i} actor")
        action = _label(event["action"], f"event {i} action")
        note = _label(event["note"], f"event {i} evidence or reason")
        if key not in nodes:
            raise PlanError(f"event {i}: unknown node {key}")
        node = nodes[key]
        status = node["status"]
        owner, reviewer = node["owner"], node["reviewer"]
        result = None
        if action == "start" and status == "waiting" and available(node) and actor == owner:
            result = "active"
        elif action == "block" and status in ("waiting", "active") and actor == owner:
            result = "blocked"
        elif action == "unblock" and status == "blocked" and actor == owner:
            result = "waiting"
        elif action == "submit" and status == "active" and reviewer and actor == owner:
            result = "review"
        elif action == "approve" and status == "review" and actor == reviewer:
            result = "done"
        elif action == "revise" and status == "review" and actor == reviewer:
            result = "active"
        elif action == "decide" and status in ("waiting", "active") and available(node) and (
            node["kind"] == "decision" and actor == owner
        ):
            result = "done"
        if result is None:
            raise PlanError(f"event {i}: {actor} cannot {action} {key} from {status}")
        node.update(status=result, note=note)

    for node in nodes.values():
        if node["status"] == "waiting" and available(node):
            node["status"] = "ready"
    return {"name": name, "record": record, "title": title, "nodes": list(nodes.values()),
            "events": raw["events"], "layers": layers}


def load(path):
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise PlanError(f"duplicate JSON key {key}")
            result[key] = value
        return result
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    except (OSError, ValueError) as exc:
        raise PlanError(f"{path}: {exc}") from exc


def render(view, template=None):
    if template is None:
        template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    if template.count(MARKER) != 1:
        raise PlanError("plan template requires exactly one data marker")
    payload = json.dumps(view, sort_keys=True, ensure_ascii=True).replace("<", r"\u003c")
    return template.replace(MARKER, payload)


def write(path, raw):
    # Validate before writing. Replace on the same filesystem so readers never
    # see half an event. Serialize changes through one plan owner.
    replay(raw)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    with tmp.open("x", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(raw, ensure_ascii=False, indent=2) + "\n")
    try:
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink()


def initial_iteration(record, title):
    """Create the starting graph without claiming any work has been done."""
    spec = (
        ("prediction", "Fix the prediction and acceptance tests", [], "orchestrator", "method-review"),
        ("execute", "Run the method and retain reproducible evidence", ["prediction"], "executor", "evidence-review"),
        ("conclude", "Record the decision and next question", ["execute"], "orchestrator", "final-review"),
    )
    return {
        "schema": SCHEMA, "name": record, "record": record, "title": title,
        "nodes": [{"id": key, "title": label, "kind": "work", "requires": deps,
                   "owner": owner, "reviewer": reviewer} for key, label, deps, owner, reviewer in spec],
        "events": [],
    }


def plan_paths(root):
    return sorted((Path(root) / "plans").glob("*.json"))


def read_plan_file(path):
    view = replay(load(path))
    if path.name != view["record"] + ".json":
        raise PlanError(f"file must be named {view['record']}.json")
    return view


def record_errors(root, records):
    """Check graph structure, record anchors and closure without rendering."""
    views = {}
    errors = []
    for path in plan_paths(root):
        relative = f"plans/{path.name}"
        try:
            view = read_plan_file(path)
            ident = view["record"]
            if ident not in records:
                raise PlanError(f"no record {ident}")
            views[ident] = view
        except PlanError as exc:
            errors.append((relative, str(exc)))
    for ident, rec in sorted(records.items()):
        if rec["kind"] != "iteration" or ident in LEGACY_ITERATIONS:
            continue
        where = f"plans/{ident}.json"
        view = views.get(ident)
        if not view:
            if not any(path == where for path, _ in errors):
                errors.append((where, "new iteration must have a dependency graph"))
            continue
        nodes = {node["id"]: node for node in view["nodes"]}

        def precedes(first, last):
            pending = list(nodes[last]["requires"])
            seen = set()
            while pending:
                node = pending.pop()
                if node == first:
                    return True
                if node not in seen:
                    seen.add(node)
                    pending.extend(nodes[node]["requires"])
            return False

        core = {"prediction", "execute", "conclude"}
        if not core <= nodes.keys() or any(nodes[key]["kind"] != "work" for key in core):
            errors.append((where, "formal plan needs independently reviewed prediction, execute and conclude nodes"))
        elif not precedes("prediction", "execute") or not precedes("execute", "conclude"):
            errors.append((where, "formal plan must order prediction before execution before conclusion"))
        if rec["fields"].get("status") == "closed":
            unfinished = [node["id"] for node in nodes.values() if node["status"] != "done"]
            if unfinished:
                errors.append((where, "closed iteration has unfinished nodes: " + ", ".join(unfinished)))
    return errors


def live_server(plan, port=0):
    """Local read-only server. Fresh validated state is read per request."""
    plan = plan.resolve()
    read_plan_file(plan)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            port_suffix = "" if self.server.server_port == 80 else f":{self.server.server_port}"
            if self.headers.get("Host", "").lower() not in {
                f"127.0.0.1{port_suffix}", f"localhost{port_suffix}"
            }:
                self.send_error(403, "Use a loopback host")
                return
            if self.path not in ("/", "/state"):
                self.send_error(404)
                return
            try:
                view = {**read_plan_file(plan), "live": True}
                if self.path == "/state":
                    body = json.dumps(view, ensure_ascii=True).encode("utf-8")
                    mime = "application/json"
                else:
                    body = render(view).encode("utf-8")
                    mime = "text/html"
            except (OSError, PlanError):
                self.send_error(503, "Plan data is temporarily unavailable")
                return
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan", type=Path)
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="print the derived node states")
    html = sub.add_parser("html", help="write or check an offline graph")
    html.add_argument("output", type=Path)
    html.add_argument("--check", action="store_true")
    serve = sub.add_parser("serve", help="serve a live graph to a local browser")
    serve.add_argument("--port", type=int, default=0, help="loopback port (0 chooses a free port)")
    event = sub.add_parser("event", help="append one validated transition")
    for field in ("node", "actor", "action", "note"):
        event.add_argument(field)
    args = cli.parse_args(argv)
    try:
        raw = load(args.plan)
        view = replay(raw)
        if args.plan.name != view["record"] + ".json":
            raise PlanError(f"file must be named {view['record']}.json")
        if args.command == "status":
            print(f"{view['record']} - {view['title']}")
            states = {node["id"]: node["status"] for node in view["nodes"]}
            for node in view["nodes"]:
                missing = [d for d in node["requires"] if states[d] != "done"]
                detail = f" <- {', '.join(missing)}" if missing else ""
                print(f"{node['status']:8} {node['id']}{detail} - {node['owner']}")
        elif args.command == "html":
            page = render(view)
            if args.check:
                if args.output.read_text(encoding="utf-8") != page:
                    raise PlanError(f"{args.output} differs from the current plan")
            else:
                args.output.write_text(page, encoding="utf-8")
            print(args.output)
        elif args.command == "serve":
            if not 0 <= args.port <= 65535:
                raise PlanError("port must be between 0 and 65535")
            with live_server(args.plan, args.port) as server:
                print(f"http://127.0.0.1:{server.server_port}/", flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
        else:
            raw["events"].append({key: getattr(args, key) for key in ("node", "actor", "action", "note")})
            write(args.plan, raw)
            print(f"{args.node}: recorded {args.action}")
    except (OSError, PlanError) as exc:
        cli.exit(1, f"plan: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
