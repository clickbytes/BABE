import copy
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request

from tools import iteration_plan as graph


def append(plan, node, actor, action, note="Evidence from a test fixture."):
    plan["events"].append(dict(node=node, actor=actor, action=action, note=note))


def states(plan):
    return {node["id"]: node["status"] for node in graph.replay(plan)["nodes"]}


class IterationPlanTest(unittest.TestCase):
    def setUp(self):
        self.plan = graph.initial_iteration("I-0015", "Test the falsifier")

    def test_submit_does_not_unlock_until_independent_review(self):
        self.assertEqual(states(self.plan), {"prediction": "ready", "execute": "waiting", "conclude": "waiting"})
        append(self.plan, "prediction", "orchestrator", "start")
        append(self.plan, "prediction", "orchestrator", "submit")
        self.assertEqual(states(self.plan)["prediction"], "review")
        self.assertEqual(states(self.plan)["execute"], "waiting")
        rejected = copy.deepcopy(self.plan)
        append(rejected, "prediction", "orchestrator", "approve")
        with self.assertRaisesRegex(graph.PlanError, "cannot approve"):
            graph.replay(rejected)
        append(self.plan, "prediction", "method-review", "revise")
        self.assertEqual(states(self.plan)["prediction"], "active")
        append(self.plan, "prediction", "orchestrator", "submit")
        append(self.plan, "prediction", "method-review", "approve")
        self.assertEqual(states(self.plan)["execute"], "ready")
        self.assertEqual(len(graph.replay(self.plan)["events"]), 5)

    def test_cycles_and_rushing_are_errors(self):
        cyc = copy.deepcopy(self.plan)
        cyc["nodes"][0]["requires"] = ["conclude"]
        with self.assertRaisesRegex(graph.PlanError, "cycle"):
            graph.replay(cyc)
        missing = copy.deepcopy(self.plan)
        missing["nodes"][0]["requires"] = ["not-there"]
        with self.assertRaisesRegex(graph.PlanError, "unknown dependency"):
            graph.replay(missing)
        append(self.plan, "execute", "executor", "start")
        with self.assertRaisesRegex(graph.PlanError, "cannot start"):
            graph.replay(self.plan)

    def test_decision_is_owner_only_and_not_implied_by_unblocking(self):
        self.plan["nodes"].insert(
            0, dict(id="approval", title="Pick the branch", owner="author", reviewer=None, kind="decision",
                    requires=[]))
        self.plan["nodes"][1]["requires"] = ["approval"]
        append(self.plan, "approval", "author", "block")
        self.assertEqual(states(self.plan)["approval"], "blocked")
        append(self.plan, "approval", "author", "unblock")
        self.assertEqual(states(self.plan)["approval"], "ready")
        self.assertEqual(states(self.plan)["prediction"], "waiting")
        rejected = copy.deepcopy(self.plan)
        append(rejected, "approval", "orchestrator", "decide")
        with self.assertRaisesRegex(graph.PlanError, "cannot decide"):
            graph.replay(rejected)
        append(self.plan, "approval", "author", "decide")
        self.assertEqual(states(self.plan)["prediction"], "ready")

    def test_closed_record_checks_plan_and_gate_order(self):
        record = {"kind": "iteration", "fields": {"status": "closed"}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "plans", "I-0015.json")
            self.assertEqual(graph.record_errors(tmp, {"I-0014": record}), [])
            self.assertIn("must have", graph.record_errors(tmp, {"I-0015": record})[0][1])
            graph.write(path, self.plan)
            self.assertIn("unfinished", graph.record_errors(tmp, {"I-0015": record})[0][1])
            for node in self.plan["nodes"]:
                append(self.plan, node["id"], node["owner"], "start")
                append(self.plan, node["id"], node["owner"], "submit")
                append(self.plan, node["id"], node["reviewer"], "approve")
            graph.write(path, self.plan)
            self.assertEqual(graph.record_errors(tmp, {"I-0015": record}), [])
            self.plan["nodes"][1]["requires"] = []
            graph.write(path, self.plan)
            self.assertIn("must order", graph.record_errors(tmp, {"I-0015": record})[0][1])

    def test_html_escapes_data_and_tracks_committed_views(self):
        self.plan["title"] = "</script><img src=x>"
        page = graph.render(graph.replay(self.plan), "<script>" + graph.MARKER + "</script>")
        self.assertNotIn("<img", page)
        self.assertIn(r"\u003c/script>", page)
        for path in graph.plan_paths(graph.ROOT):
            view = graph.read_plan_file(path)
            output = graph.ROOT / "build" / "graph-plans" / (view["record"] + ".html")
            self.assertEqual(output.read_text(encoding="utf-8"), graph.render(view))

    def test_loopback_replays_new_events_and_is_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "I-0015.json")
            graph.write(path, self.plan)
            with graph.live_server(path) as srv:
                thread = threading.Thread(target=srv.serve_forever)
                thread.start()
                try:
                    client = build_opener(ProxyHandler({}))
                    url = f"http://127.0.0.1:{srv.server_port}/"
                    with client.open(url, timeout=3) as response:
                        self.assertIn(b'"live": true', response.read())
                    in_review = graph.initial_iteration("I-0015", "Changed")
                    append(in_review, "prediction", "orchestrator", "start")
                    append(in_review, "prediction", "orchestrator", "submit")
                    graph.write(path, in_review)
                    with client.open(url + "state", timeout=3) as response:
                        payload = json.load(response)
                        self.assertEqual(payload["nodes"][0]["status"], "review")
                        self.assertEqual(response.headers["Cache-Control"], "no-store")
                    with self.assertRaises(HTTPError) as raised:
                        client.open(url + "I-0015.json", timeout=3)
                    self.assertEqual(raised.exception.code, 404)
                    raised.exception.close()
                    with self.assertRaises(HTTPError) as raised:
                        client.open(Request(url + "state", headers={"Host": "not-loopback.invalid"}), timeout=3)
                    self.assertEqual(raised.exception.code, 403)
                    raised.exception.close()
                    graph.write(path, graph.initial_iteration("I-0016", "Wrong record id"))
                    with self.assertRaises(HTTPError) as raised:
                        client.open(url + "state", timeout=3)
                    self.assertEqual(raised.exception.code, 503)
                    raised.exception.close()
                finally:
                    srv.shutdown()
                    thread.join(timeout=3)
