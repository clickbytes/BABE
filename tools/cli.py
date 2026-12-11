#!/usr/bin/env python3
"""Questions about the records, and the two ways to change them. Standard library only.

    python research.py stat                      the state in counts
    python research.py show C-0001               one record, whole
    python research.py context C-0001            one record and what it rests on, short enough to paste
    python research.py work                      who can move what: the partition by `needs`
    python research.py new claim "TITLE"         a new record from its template, with the next identifier
    python research.py set T-0001 status done    change one field; undone if the validator refuses it
    python research.py check C-0001              run the tests a claim names as its evidence

Reach for this before writing a throwaway script.
"""

import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import records as R  # noqa: E402
import check  # noqa: E402
import generate  # noqa: E402


def _get(ident):
    rec = R.load_all().get(ident)
    if rec is None:
        sys.exit("no record %s" % ident)
    return rec


def cmd_stat(args):
    k = generate._by_kind()
    print(generate.version_line().replace("**", ""))
    for label, value in generate.status_rows(k):
        print("%-30s %s" % (label, value))
    return 0


def cmd_show(args):
    print(R.read_text(R.path(_get(args[0])["path"])))
    return 0


def cmd_context(args):
    rec, every = _get(args[0]), R.load_all()
    f = rec["fields"]
    print("%s · %s · %s" % (rec["id"], rec["kind"], f.get("title", "")))
    print("status: %s" % f.get("status", ""))
    lead = R.KINDS[rec["kind"]]["sections"][0]
    print("%s: %s" % (lead.lower(), R.one_line(R.section(rec["body"], lead))))
    if rec["kind"] == "claim":
        for i in R.aslist(rec, "assumes"):
            t = every.get(i)
            print("assumes %s (%s): %s" % (i, t["fields"].get("status") if t else "?",
                                          t["fields"].get("title") if t else "missing"))
        for i in R.aslist(rec, "sources"):
            t = every.get(i)
            print("source %s: %s, read as: %s" % (i, t["fields"].get("bibkey") if t else "?",
                                                 t["fields"].get("reading_level") if t else "?"))
        print("against its source: %s" % f.get("statement_check", ""))
        for e in R.aslist(rec, "evidence"):
            print("evidence: %s" % e)
        if f.get("proof"):
            print("proof: %s" % f["proof"])
        print("what would end it: %s" % R.one_line(R.section(rec["body"], "What would end it")))
        if R.aslist(rec, "evidence"):
            print("reproduce: python research.py check %s" % rec["id"])
    if rec["kind"] == "question":
        print("needs: %s" % ", ".join(R.aslist(rec, "needs")))
        print("what would close it: %s" % R.one_line(R.section(rec["body"], "What would close it")))
        for key in ("blocked_by", "blocks", "answered_by"):
            if R.aslist(rec, key):
                print("%s: %s" % (key.replace("_", " "), ", ".join(R.aslist(rec, key))))
    if rec["kind"] == "iteration":
        print("question: %s" % f.get("question", ""))
        print("prediction: %s" % R.one_line(R.section(rec["body"], "Prediction, written before the result")))
    return 0


def cmd_work(args):
    every = R.load_all().values()
    live = [r for r in every if (r["kind"] == "question" and r["fields"].get("status") in ("proposed", "open"))
            or (r["kind"] == "task" and r["fields"].get("status") == "open")]
    for need in R.NEEDS:
        group = [r for r in live if need in R.aslist(r, "needs")]
        print("%s (%d)%s" % (need, len(group), "  <- the project can do these unaided" if need == "data" else ""))
        for r in sorted(group, key=lambda r: r["id"]):
            print("  %s  %s" % (r["id"], r["fields"].get("title", "")))
    return 0


def cmd_new(args):
    if len(args) < 2 or args[0] not in R.KINDS:
        sys.exit('usage: python research.py new %s "TITLE" [--field value ...]' % "|".join(R.KINDS))
    kind, title, extra = args[0], args[1].replace('"', "'"), args[2:]
    ident = R.next_id(kind)
    if kind == "iteration":
        import iteration_plan
        plan = Path(R.path("plans", ident + ".json"))
        if plan.exists():
            sys.exit(f"refusing to overwrite an existing plan: {plan}")
    text = R.read_text(R.path("templates", kind + ".md"))
    values = {"id": ident, "title": title, "version": R.version(), "minor": R.minor_of(R.version()),
              "date": datetime.date.today().isoformat()}
    for key, value in values.items():
        text = text.replace("{{%s}}" % key, value)
    rel = "%s/%s.md" % (R.KINDS[kind]["folder"], ident)
    R.write_text(R.path(rel), text)
    for i in range(0, len(extra) - 1, 2):
        _set_field(rel, extra[i].lstrip("-"), extra[i + 1], kind)
    ledger = R.read_text(R.path(R.LEDGER)) if os.path.isfile(R.path(R.LEDGER)) else ""
    R.write_text(R.path(R.LEDGER), ledger.rstrip("\n") + "\n" + ident + "\n")
    if kind == "iteration":
        iteration_plan.write(plan, iteration_plan.initial_iteration(ident, title))
    print("made %s" % rel)
    print("Fill its sections, then run `python build.py`. Until then `python build.py --check` refuses it.")
    return 0


def _set_field(rel, key, value, kind):
    if key in ("id", "kind"):
        sys.exit("the %s of a record is never changed" % key)
    text = R.read_text(R.path(rel))
    end = text.find("\n---\n", 3)
    head, rest = text[:end], text[end:]
    if key in R.KINDS[kind]["lists"]:
        items = [x.strip() for x in value.strip("[]").split(",") if x.strip()]
        value = "[%s]" % ", ".join(items)
    elif key == "title":
        value = '"%s"' % value.replace('"', "'")
    line = "%s: %s" % (key, value)
    if re.search(r"^%s:.*$" % re.escape(key), head, re.M):
        head = re.sub(r"^%s:.*$" % re.escape(key), lambda m: line, head, count=1, flags=re.M)
    else:
        head = head + "\n" + line
    R.write_text(R.path(rel), head + rest)


def cmd_set(args):
    if len(args) != 3:
        sys.exit("usage: python research.py set ID FIELD VALUE")
    rec = _get(args[0])
    before = R.read_text(R.path(rec["path"]))
    _set_field(rec["path"], args[1], args[2], rec["kind"])
    state = check.run(generated=False)
    if state.errors:
        R.write_text(R.path(rec["path"]), before)
        for line in state.errors:
            print(line)
        print("\nrefused and undone: %s is as it was" % rec["path"])
        return 1
    for name in generate.write():
        print("wrote %s" % name)
    print("%s: %s is now %s" % (rec["id"], args[1], args[2]))
    return 0


def cmd_check(args):
    rec = _get(args[0])
    evidence = R.aslist(rec, "evidence") if rec["kind"] == "claim" else []
    if not evidence:
        sys.exit("%s names no evidence to run" % rec["id"])
    code = 0
    for item in evidence:
        rel, _, name = item.partition("::")
        if os.path.basename(rel).startswith("test_"):
            cmd = [sys.executable, "-m", "unittest", "-v", rel[:-3].replace("/", ".")] + (["-k", name] if name else [])
        else:
            cmd = [sys.executable, rel]
        print("$ " + " ".join(cmd[1:]))
        code = subprocess.run(cmd, cwd=R.ROOT).returncode or code
    return code


COMMANDS = {"stat": cmd_stat, "show": cmd_show, "context": cmd_context, "work": cmd_work,
            "new": cmd_new, "set": cmd_set, "check": cmd_check}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        print(__doc__)
        return 0 if not argv else 1
    if argv[0] in ("show", "context", "check") and len(argv) < 2:
        sys.exit("usage: python research.py %s ID" % argv[0])
    return COMMANDS[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
