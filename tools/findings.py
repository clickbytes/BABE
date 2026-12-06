#!/usr/bin/env python3
"""The project's findings as one JSON document, for the clickbytes index. Standard library only.

    python tools/findings.py              print the findings as JSON
    python tools/findings.py --out FILE   write them to FILE

The index (github.com/clickbytes/clickbytes) runs this command on a fresh clone of each project and compiles
its README from what every project prints. Nothing is written into the repository, so nothing here can drift
from the records: like every view of the project, the findings are computed from them.

The shape is the contract between a project and the index, `clickbytes-findings/1`. A change that removes or
renames a key takes a new number; a key may be added under the same one.

Nothing here judges. A claim's interest is not computed here: the index ranks, and this reports what the
records say, in their words.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import records as R  # noqa: E402
import generate as G  # noqa: E402

SCHEMA = "clickbytes-findings/1"
KEYS = ["schema", "title", "repository", "version", "state", "released", "hypothesis", "counts",
        "claims", "overturned", "last_iteration", "open_questions"]
STATEMENT_LIMIT = 400
NOT_WRITTEN = "The statement of the hypothesis is not written yet."


def title():
    """The project's name: the heading of the README template, which `init.py` names."""
    for line in R.read_text(R.path("tools", "readme-template.md")).split("\n"):
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def hypothesis():
    text = G.statement_block()
    return None if text == NOT_WRITTEN else G._plain(text, 1200)


def claim(c):
    f = c["fields"]
    return {
        "id": c["id"],
        "path": c["path"],
        "title": G._plain(f.get("title", "")),
        "type": f.get("type", ""),
        "status": f.get("status", ""),
        "novelty": f.get("novelty", ""),
        "statement_check": f.get("statement_check", ""),
        "introduced": f.get("introduced", ""),
        "statement": G._plain(R.section(c["body"], "Statement"), STATEMENT_LIMIT),
    }


def last_iteration(k):
    closed = sorted([i for i in k["iteration"] if i["fields"].get("status") == "closed"],
                    key=lambda i: (i["fields"].get("closed", ""), i["id"]))
    if not closed:
        return None
    i = closed[-1]
    f = i["fields"]
    return {
        "id": i["id"],
        "path": i["path"],
        "title": G._plain(f.get("title", "")),
        "question": f.get("question", ""),
        "closed": f.get("closed", ""),
        "decision": G.first_sentence(R.section(i["body"], "Decision")),
        "direction": G.direction_of(f.get("version", "")) or None,
    }


def counts(k):
    by_status = dict.fromkeys(R.KINDS["claim"]["enums"]["status"], 0)
    for c in k["claim"]:
        s = c["fields"].get("status", "")
        by_status[s] = by_status.get(s, 0) + 1
    return {
        "claims": by_status,
        "questions_open": len([q for q in k["question"] if q["fields"].get("status") in ("proposed", "open")]),
        "questions": len(k["question"]),
        "decisions_in_force": len([d for d in k["decision"] if d["fields"].get("status") == "accepted"]),
        "iterations_closed": len([i for i in k["iteration"] if i["fields"].get("status") == "closed"]),
        "sources": len(k["source"]),
        "changes": G.directions(),
    }


def collect():
    k = G._by_kind()
    done = R.released()
    return {
        "schema": SCHEMA,
        "title": title(),
        "repository": R.repo_url(),
        "version": R.version(),
        "state": R.state(),
        "released": {"version": done[0][0], "date": done[0][1]} if done else None,
        "hypothesis": hypothesis(),
        "counts": counts(k),
        "claims": [claim(c) for c in k["claim"]],
        "overturned": [c["id"] for c in k["claim"] if c["fields"].get("status") in ("refuted", "withdrawn")],
        "last_iteration": last_iteration(k),
        "open_questions": [{"id": q["id"], "title": G._plain(q["fields"].get("title", "")),
                            "needs": R.aslist(q, "needs")}
                           for q in k["question"] if q["fields"].get("status") in ("proposed", "open")],
    }


def render():
    return json.dumps(collect(), indent=2, ensure_ascii=False) + "\n"


def main(argv):
    if argv == []:
        # Bytes, not text: a console on Windows may not encode every character a record holds.
        sys.stdout.buffer.write(render().encode("utf-8"))
        return 0
    if len(argv) == 2 and argv[0] == "--out":
        R.write_text(argv[1], render())
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
