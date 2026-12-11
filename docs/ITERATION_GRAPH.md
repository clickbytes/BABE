# Dynamic plans for research iterations

The plan is a directed acyclic graph. An arrow points from prerequisite to dependent. A node is ready only when all its prerequisites are done. Work is not done on submission, and an author decision is not implied by completed tooling. Use the same graph for a preparatory task when that work precedes a numbered iteration.

Open the [CrI3 commissioning graph](../build/graph-plans/T-0017.html) and the [workflow implementation graph](../build/graph-plans/T-0019.html) from a checkout. They are offline snapshots generated from the tracked plan files. The live view reads the same files from loopback only.

```sh
python tools/iteration_plan.py plans/T-0017.json status
python tools/iteration_plan.py plans/T-0017.json serve
```

In the live view, open the printed loopback address. It refreshes when the tracked plan changes and never writes an event. No browser server is required for the generated HTML.

## What goes in the record

When `research.py new iteration` or the numbered release tool creates an iteration, it creates `plans/I-NNNN.json` with linked prediction, execution and conclusion nodes. Prepare the real method in the iteration record as usual. Add nodes to the plan when you can state their owner, dependencies and independent reviewer. Keep the three core IDs. Put additional gates between them when needed, but preserve their order. Historical iterations I-0001 through I-0014 are not retrofitted.

Each node has a stable ID, an owner, a short title, a kind, and prerequisites. A work or review node also has a distinct reviewer. The actors are recorded roles, not an authentication mechanism. Record real review and author decisions only after they happen. For evidence, name a reproducible test, reviewed path, run or commit. For a revision or a blocker, say what has to change before work can resume. When changing the plan's structure, explain the reason in the change review and keep the event history intact.

```sh
python tools/iteration_plan.py plans/I-NNNN.json event prediction orchestrator start "Draft the falsifier"
python tools/iteration_plan.py plans/I-NNNN.json event prediction orchestrator submit "Prediction committed separately"
python tools/iteration_plan.py plans/I-NNNN.json event prediction method-review approve "Reviewed the prediction and acceptance rule"
python build.py
```

Owners can start ready work, block it, resume planning after a blocker, or submit active work. A reviewer can approve submitted work or send it back for revision. A decision node has an owner and uses `decide` after its prerequisites are done. A rejection reopens the node but does not erase the preceding submission or review. One plan owner serializes updates. Tools verify ordering and role names; they cannot verify that an actor really approved a decision.

If a later audit finds a defect in already approved work, add a new corrective node linked to that work and attach downstream work that has not started to the correction. Preserve the earlier approval as history. An active downstream node can be explicitly blocked with the new evidence instead of rewriting its old prerequisites.

`python build.py --check` validates the graph, its record link and the generated view. The build and release tool refuse to close a formal iteration with unfinished nodes. A graph change does not perform research, open a release or publish anything by itself.

Run `node tests/iteration_plan_browser.mjs` to check the real Edge view on Windows. In live mode the test appends an event through the real Python CLI to a disposable plan and watches the browser receive its new state. Set `BABE_CHROMIUM` to use another compatible browser. CI runs the same check and uploads the offline graph views with the draft. The release guard includes formal iteration plan files in the tagged record but does not version ordinary changes to preparation-task graphs.
