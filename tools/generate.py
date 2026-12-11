#!/usr/bin/env python3
"""Everything that is generated from the records. Standard library only.

    python tools/generate.py     write every generated file

`outputs()` returns {relative path: text} and writes nothing, so the validator
can compare what is on disk with what the sources produce. Nothing here prints a
date or a time: a generated file changes only when a source changes.

A marker is a line of its own, never a string inside a sentence:

    <!-- version -->            the version line
    <!-- status -->             the state of the records, in counts
    <!-- latest -->             the newest released section of the changelog
    <!-- statement -->          the Statement section of HYPOTHESIS.md
    <!-- state -->              the version, released or in progress, and the last released one
    <!-- now -->                the last closed iteration, what is under way, the question recommended next
    <!-- overturned -->         what was refuted, withdrawn or superseded
    <!-- standing -->           what stands: counts by status, and the claims
    <!-- open -->               open questions and tasks, by who has to move them
    <!-- versions -->           the newest rows of VERSIONS.md
    <!-- table: claims -->      every claim with its status
    <!-- table: questions -->   the questions that are not settled
    <!-- table: decisions -->   the decisions in force
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import records as R  # noqa: E402

NOTE = R.GENERATED_NOTE
AWAY = ["access", "laboratory", "field", "author", "person"]

MARKERS = ["version", "status", "latest", "statement", "state", "now", "overturned", "standing", "open",
           "versions", "table: claims", "table: questions", "table: decisions"]
# Any marker-shaped line, known or not, so that the validator can name an unknown one.
ANY_MARKER_RE = re.compile(r"^<!-- ([a-z]+(?:: [a-z]+)?) -->[ 	]*$", re.M)
RECENT = 5


def _by_kind():
    return {kind: [r for r in R.load(kind) if r["fields"] is not None] for kind in R.KINDS}


def _link(rec, base):
    return "[%s](%s%s)" % (rec["id"], base, rec["path"])


def _plain(text, limit=0):
    """A record's words quoted into another file: one line, and links reduced to
    their text, because a relative link is only right in the file it was written in."""
    return R.one_line(re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text or ""), limit)


def _cell(text):
    return _plain(text).replace("|", "\\|")


def _counts(recs, key):
    counts = {}
    for r in recs:
        counts[r["fields"].get(key, "")] = counts.get(r["fields"].get(key, ""), 0) + 1
    return counts


def _spell(counts, order):
    parts = ["%d %s" % (counts[k], k) for k in order if counts.get(k)]
    return ", ".join(parts) if parts else "none"


def directions():
    counts = dict.fromkeys(R.DIRECTIONS, 0)
    for heading, entries in R.changelog():
        for e in entries:
            m = re.match(r"^\[(\w+)\]", e)
            if m and m.group(1) in counts:
                counts[m.group(1)] += 1
    return counts


def version_line():
    return "**Version %s** · a research programme, not peer reviewed" % R.version()


def net(counts):
    """One word for the way a set of changes cut: more against than for is against, and the reverse."""
    if counts["against"] > counts["for"]:
        return "against"
    if counts["for"] > counts["against"]:
        return "for"
    return "neutral"


def _count(entries):
    counts = dict.fromkeys(R.DIRECTIONS, 0)
    for e in entries:
        m = re.match(r"^\[(\w+)\]", e)
        if m and m.group(1) in counts:
            counts[m.group(1)] += 1
    return counts


def direction_of(minor):
    """The way the changes of one iteration's version (0.Y) cut, from the changelog sections of that version,
    the unreleased one included while the version is in progress. '' when no entry says."""
    entries = []
    for heading, items in R.changelog():
        v = heading.split(" ")[0]
        if (heading == "Unreleased" and R.state() == "in progress" and R.minor_of(R.version()) == minor) or                 (R.VERSION_RE.match(v) and R.minor_of(v) == minor):
            entries += items
    counts = _count(entries)
    return net(counts) if any(counts.values()) else ""


def first_sentence(text, limit=240):
    text = _plain(text)
    return R.one_line(re.split(r"(?<=[.!?])\s", text)[0], limit)


def status_rows(k):
    claims, questions, decisions, tasks, iterations = (
        k["claim"], k["question"], k["decision"], k["task"], k["iteration"])
    unsettled = [q for q in questions if q["fields"].get("status") in ("proposed", "open")]
    open_tasks = [t for t in tasks if t["fields"].get("status") == "open"]
    away = [t for t in open_tasks
            if t["fields"].get("sort") == "decide" or set(R.aslist(t, "needs")) & set(AWAY)]
    d = directions()
    rows = [
        ("Claims", "%d: %s" % (len(claims), _spell(_counts(claims, "status"), R.KINDS["claim"]["enums"]["status"]))),
        ("Questions", "%d open or proposed, of %d" % (len(unsettled), len(questions))),
        ("Decisions", "%d in force, %d superseded" % (
            len([x for x in decisions if x["fields"].get("status") == "accepted"]),
            len([x for x in decisions if x["fields"].get("status") == "superseded"]))),
        ("Iterations", "%d: %s" % (len(iterations), _spell(_counts(iterations, "status"),
                                                       R.KINDS["iteration"]["enums"]["status"]))),
        ("Sources", "%d: %s" % (len(k["source"]), _spell(_counts(k["source"], "reading_level"),
                                                    R.KINDS["source"]["enums"]["reading_level"]))),
        ("Open tasks", "%d, of which %d wait for a decision or for someone outside" % (len(open_tasks), len(away))),
        ("Changes, by the way each cut", "%d against, %d for, %d neutral" % (d["against"], d["for"], d["neutral"])),
    ]
    return rows


def status_block(k):
    out = ["| | |", "| --- | --- |"]
    out += ["| %s | %s |" % row for row in status_rows(k)]
    return "\n".join(out)


def latest_block():
    for heading, entries in R.changelog():
        if heading != "Unreleased":
            return "\n".join(["**%s**" % heading, ""] + ["- " + e for e in entries])
    return "Nothing released yet."


def table_claims(k, base):
    out = ["| Id | Claim | Type | Status | Novelty | Against its source |", "| --- | --- | --- | --- | --- | --- |"]
    for r in k["claim"]:
        f = r["fields"]
        out.append("| %s | %s | %s | %s | %s | %s |" % (
            _link(r, base), _cell(f.get("title", "")), f.get("type", ""), f.get("status", ""),
            f.get("novelty", ""), f.get("statement_check", "")))
    if len(out) == 2:
        out.append("| | No claim is recorded yet. | | | | |")
    return "\n".join(out)


def table_questions(k, base):
    out = ["| Id | Question | Status | Needs | What would close it |", "| --- | --- | --- | --- | --- |"]
    for r in k["question"]:
        f = r["fields"]
        if f.get("status") in ("proposed", "open"):
            out.append("| %s | %s | %s | %s | %s |" % (
                _link(r, base), _cell(f.get("title", "")), f.get("status", ""),
                ", ".join(R.aslist(r, "needs")), _cell(_plain(R.section(r["body"], "What would close it"), 220))))
    if len(out) == 2:
        out.append("| | No question is open. | | | |")
    return "\n".join(out)


def table_decisions(k, base):
    out = ["| Id | Decision | Date |", "| --- | --- | --- |"]
    for r in k["decision"]:
        f = r["fields"]
        if f.get("status") == "accepted":
            out.append("| %s | %s | %s |" % (_link(r, base), _cell(f.get("title", "")), f.get("date", "")))
    if len(out) == 2:
        out.append("| | No decision is recorded yet. | |")
    return "\n".join(out)


def statement_block():
    text = R.section(R.read_text(R.path("HYPOTHESIS.md")), "Statement") or ""
    if not text or text.startswith("*Not yet written"):
        return "The statement of the hypothesis is not written yet."
    return text


def state_block():
    v = R.version()
    done = R.released()
    if R.state() == "released":
        date = [d for ver, d, _ in done if ver == v][0]
        return "**Version %s**, released %s." % (v, date)
    last = ("The last released version is %s, on %s." % (done[0][0], done[0][1])) if done \
        else "No version has been released yet."
    return "**Version %s**, in progress, draft: this is not a release. %s" % (v, last)


def _titled(rec, base):
    return "%s %s" % (_link(rec, base), _plain(rec["fields"].get("title", "")))


def now_block(k, base=""):
    minor = R.minor_of(R.version())
    iterations = k["iteration"]
    closed = sorted([i for i in iterations if i["fields"].get("status") == "closed"],
                    key=lambda i: (i["fields"].get("closed", ""), i["id"]))
    questions = {q["id"]: q for q in k["question"]}
    out = []
    if closed:
        i = closed[-1]
        q = questions.get(i["fields"].get("question"))
        way = direction_of(i["fields"].get("version", ""))
        out.append("- Last closed iteration: %s" % _titled(i, base))
        out.append("  - Question: %s" % (_titled(q, base) if q else i["fields"].get("question", "")))
        out.append("  - Decision: %s" % (first_sentence(R.section(i["body"], "Decision")) or "none written"))
        out.append("  - Direction of its changes: %s" % way if way else "  - No changelog entry says which way it cut.")
    else:
        out.append("- No iteration has been closed yet.")
    busy = [i for i in iterations if i["fields"].get("status") in ("planned", "running")]
    for i in busy:
        out.append("- Under way: %s · %s · on the branch `version/%s`" % (
            _titled(i, base), i["fields"].get("status"), i["fields"].get("version", "")))
    taken = {i["fields"].get("question") for i in busy}
    live = [q for q in k["question"] if q["fields"].get("status") in ("proposed", "open") and q["id"] not in taken]
    order = [m.group(0) for m in R.ID_RE.finditer(R.section(R.read_text(R.path("HYPOTHESIS.md")), "What remains") or "")
             if m.group(0).startswith("Q-")]
    pick = next((questions[i] for i in order if questions.get(i) in live), live[0] if live else None)
    if pick is None:
        out.append("- No question is open to be taken next.")
    else:
        y = int(minor.split(".")[1])
        fresh = R.state() == "in progress" and not any(i["fields"].get("version") == minor for i in iterations)
        out.append("- Recommended next: %s" % _titled(pick, base))
        out.append("  - Needs: %s" % ", ".join(R.aslist(pick, "needs")))
        out.append("  - To be worked on the branch `version/%s.%d`" % (minor.split(".")[0], y if fresh else y + 1))
    return "\n".join(out)


def overturned_block(k, base=""):
    out = ["- %s · %s · %s" % (_link(c, base), c["fields"].get("status"), _plain(c["fields"].get("title", "")))
           for c in k["claim"] if c["fields"].get("status") in ("refuted", "withdrawn")]
    out += ["- %s · superseded by %s · %s" % (_link(d, base), d["fields"].get("superseded_by", ""),
                                            _plain(d["fields"].get("title", "")))
            for d in k["decision"] if d["fields"].get("status") == "superseded"]
    return "\n".join(out or ["Nothing has been refuted yet."])


def standing_block(k, base=""):
    order = R.KINDS["claim"]["enums"]["status"]
    standing = [c for c in k["claim"] if c["fields"].get("status") not in ("refuted", "withdrawn")]
    out = ["%d claims stand: %s." % (len(standing), _spell(_counts(standing, "status"), order))
           if standing else "No claim is recorded yet.", ""]
    if standing and not any(c["fields"].get("status") == "derived" for c in k["claim"]):
        out += ["No claim is derived yet.", ""]
    out += ["- %s · %s, %s · %s" % (_link(c, base), c["fields"].get("type"), c["fields"].get("status"),
                                   first_sentence(R.section(c["body"], "Statement"))) for c in standing]
    return "\n".join(out).rstrip()


def open_block(k, base=""):
    live = [q for q in k["question"] if q["fields"].get("status") in ("proposed", "open")]
    live += [t for t in k["task"] if t["fields"].get("status") == "open"]
    out = ["| Needs | Open |", "| --- | --- |"]
    for need in R.NEEDS:
        group = sorted((r for r in live if need in R.aslist(r, "needs")), key=lambda r: r["id"])
        if group:
            who = need + (" (the project can do these unaided)" if need == "data" else "")
            out.append("| %s | %s |" % (who, "<br>".join(_cell(_titled(r, base)) for r in group)))
    if len(out) == 2:
        return "No question or task is open."
    return "\n".join(out)


def iteration_of(k, minor):
    found = [i for i in k["iteration"] if i["fields"].get("version") == minor and i["fields"].get("status") == "closed"]
    return found[0] if found else None


def versions_rows(k, base=""):
    url = R.repo_url()
    questions = {q["id"]: q for q in k["question"]}
    rows = []
    for v, date, entries in R.released():
        minor = R.minor_of(v)
        it = iteration_of(k, minor)
        q = questions.get(it["fields"].get("question")) if it else None
        changed = any(d["fields"].get("formulation") == "changed" and R.minor_of(d["fields"].get("introduced", "")) == minor
                      for d in k["decision"] if R.VERSION_RE.match(d["fields"].get("introduced", "")))
        counts = _count(entries)
        rows.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            v, date, _link(it, base) if it else "none", _cell(_titled(q, base)) if q else "none",
            first_sentence(R.section(it["body"], "Decision")).replace("|", "\\|") if it else "none",
            "yes" if changed else "no", net(counts) if any(counts.values()) else "none",
            "[v%s](%s/tree/v%s)" % (v, url, v), "[notes](%s/releases/tag/v%s)" % (url, v)))
    return rows


VERSIONS_HEAD = ["| Version | Released | Iteration | Question | Decision | Formulation changed | Cut | Tag | Release |",
                 "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]


def versions_block(k, base=""):
    rows = versions_rows(k, base)
    if not rows:
        return "No version has been released yet."
    more = "" if len(rows) <= RECENT else "\n\nThe %d newest of %d. All of them: [VERSIONS.md](%sVERSIONS.md)." % (
        RECENT, len(rows), base)
    return "\n".join(VERSIONS_HEAD + rows[:RECENT]) + more


def versions_index(k):
    out = [NOTE, "", "# Versions", "",
           "One row per released version, newest first. Computed from `CHANGELOG.md`, the iteration and decision "
           "records and the repository address in `CITATION.cff`; no tag is read. A version is `0.Y.Z`: `Y` is "
           "the iteration, `Z` an erratum to it. The truth about a version is its tag.", ""]
    out += versions_block_all(k)
    out += ["", ("In progress: version %s, on the branch `version/%s`; not released." % (R.version(), R.minor_of(R.version())))
            if R.state() == "in progress" else "No version is in progress.", ""]
    return "\n".join(out)


def versions_block_all(k):
    rows = versions_rows(k)
    return VERSIONS_HEAD + rows if rows else ["No version has been released yet."]


def render(text, k, base=""):
    """Replace every marker line of a text by what it stands for."""
    def swap(m):
        name = m.group(1)
        if name == "statement":
            return statement_block()
        if name == "state":
            return state_block()
        if name == "now":
            return now_block(k, base)
        if name == "overturned":
            return overturned_block(k, base)
        if name == "standing":
            return standing_block(k, base)
        if name == "open":
            return open_block(k, base)
        if name == "versions":
            return versions_block(k, base)
        if name == "version":
            return version_line()
        if name == "status":
            return status_block(k)
        if name == "latest":
            return latest_block()
        if name == "table: claims":
            return table_claims(k, base)
        if name == "table: questions":
            return table_questions(k, base)
        if name == "table: decisions":
            return table_decisions(k, base)
        raise ValueError("unknown marker '%s'" % name)
    return re.sub(r"^<!-- (%s) -->[ \t]*$" % "|".join(re.escape(m) for m in MARKERS), swap, text, flags=re.M)


def readme(k):
    return NOTE.replace("the records", "tools/readme-template.md and the records") + "\n" + render(
        R.read_text(R.path("tools", "readme-template.md")), k)


def paper(k):
    order = [x.strip() for x in R.read_text(R.path("manuscript", "ORDER.txt")).split("\n")
             if x.strip() and not x.startswith("#")]
    parts = [render(R.read_text(R.path("manuscript", name)).strip(), k, base="../") for name in order]
    return NOTE + "\n\n" + "\n\n".join(parts) + "\n"


def todo(k):
    tasks = k["task"]
    open_tasks = [t for t in tasks if t["fields"].get("status") == "open"]
    out = [NOTE, "", "# Outstanding work", "",
           "Generated from the task records in `tasks/`. A task is made with `python research.py new task "
           "\"TITLE\"` and closed with `python research.py set T-NNNN status done`, with a line in its file "
           "saying by what. A task is never deleted.", ""]
    groups = [
        ("Needs a decision", [t for t in open_tasks if t["fields"].get("sort") == "decide"]),
        ("Work the project can do unaided", [t for t in open_tasks if t["fields"].get("sort") == "work"
                                             and not set(R.aslist(t, "needs")) & set(AWAY)]),
        ("Work that needs someone or something outside", [t for t in open_tasks if t["fields"].get("sort") == "work"
                                                          and set(R.aslist(t, "needs")) & set(AWAY)]),
        ("Blocked", [t for t in open_tasks if t["fields"].get("sort") == "blocked"]),
    ]
    for title, group in groups:
        out += ["## %s" % title, ""]
        if not group:
            out += ["Nothing.", ""]
            continue
        for t in group:
            out.append("- %s · %s · needs %s · raised in %s" % (
                _link(t, ""), R.one_line(t["fields"].get("title", "")),
                ", ".join(R.aslist(t, "needs")), t["fields"].get("raised", "")))
        out.append("")
    closed = _counts([t for t in tasks if t["fields"].get("status") != "open"], "status")
    out += ["## Closed", "", "%s." % _spell(closed, ["done", "dropped", "superseded"]).capitalize(), ""]
    return "\n".join(out)


def open_questions(k):
    out = [NOTE, "", "# Open questions", "",
           "Generated from the question records in `questions/`: where the thinking forks, what would close "
           "each fork, and what it needs.", ""]
    unsettled = [q for q in k["question"] if q["fields"].get("status") in ("proposed", "open")]
    if not unsettled:
        out += ["No question is open.", ""]
    for q in unsettled:
        f = q["fields"]
        out += ["## %s · %s" % (q["id"], R.one_line(f.get("title", ""))), "",
                "**Status:** %s · **Needs:** %s · [record](%s)" % (
                    f.get("status", ""), ", ".join(R.aslist(q, "needs")), q["path"]), ""]
        if R.aslist(q, "blocked_by"):
            out += ["**Blocked by:** %s" % ", ".join(R.aslist(q, "blocked_by")), ""]
        if R.aslist(q, "blocks"):
            out += ["**Blocks:** %s" % ", ".join(R.aslist(q, "blocks")), ""]
        out += ["**What would close it.** %s" % _plain(R.section(q["body"], "What would close it")), ""]
    settled = [q for q in k["question"] if q["fields"].get("status") in ("answered", "closed")]
    out += ["## Settled", ""]
    if not settled:
        out += ["None yet.", ""]
    for q in settled:
        by = ", ".join(R.aslist(q, "answered_by"))
        out.append("- %s · %s · %s%s" % (_link(q, ""), R.one_line(q["fields"].get("title", "")),
                                        q["fields"].get("status", ""), (" by " + by) if by else ""))
    if settled:
        out.append("")
    return "\n".join(out)


def claims_index(k):
    return "\n".join([NOTE, "", "# Claims", "",
                      "One file per claim. A claim changes status, never statement; a wrong claim stays, "
                      "as `refuted` or `withdrawn`.", "", table_claims(k, "../"), ""])


def brief(k):
    """The state of the project as one page to hand to a reviewer or an agent. It leads with what was overturned."""
    base = "../"
    out = [NOTE, "", "# Brief", "", version_line(), "",
           "The state of the project in computed numbers, for a reviewer or an agent that starts cold. "
           "Nothing here is typed by hand.", "", status_block(k), "", "## What has been overturned", ""]
    fallen = ["- %s · %s · %s" % (_link(c, base), c["fields"].get("status"), R.one_line(c["fields"].get("title", "")))
              for c in k["claim"] if c["fields"].get("status") in ("refuted", "withdrawn")]
    fallen += ["- %s · superseded by %s · %s" % (_link(d, base), d["fields"].get("superseded_by", ""),
                                               R.one_line(d["fields"].get("title", "")))
               for d in k["decision"] if d["fields"].get("status") == "superseded"]
    out += fallen or ["Nothing yet."]
    out += ["", "## What stands", ""]
    standing = [c for c in k["claim"] if c["fields"].get("status") not in ("refuted", "withdrawn")]
    out += ["- %s · %s, %s · %s" % (_link(c, base), c["fields"].get("type"), c["fields"].get("status"),
                                   _plain(R.section(c["body"], "Statement"), 260)) for c in standing] or ["Nothing yet."]
    out += ["", "## Open questions", "", table_questions(k, base), "", "## Iterations under way", ""]
    running = ["- %s · %s · %s · on %s" % (_link(i, base), i["fields"].get("status"),
                                          R.one_line(i["fields"].get("title", "")), i["fields"].get("question", ""))
               for i in k["iteration"] if i["fields"].get("status") in ("planned", "running")]
    out += running or ["None."]
    from iteration_plan import plan_paths, read_plan_file
    plans = []
    for path in plan_paths(R.ROOT):
        view = read_plan_file(path)
        counts = {state: sum(n["status"] == state for n in view["nodes"])
                  for state in ("ready", "review", "blocked")}
        plans.append("- [%s](graph-plans/%s.html) · %s · %d ready, %d in review, %d explicitly blocked"
                     % (view["record"], view["record"], R.one_line(view["title"]),
                        counts["ready"], counts["review"], counts["blocked"]))
    if plans:
        out += ["", "## Dynamic dependency graphs", "", *plans]
    out += ["", "## What waits for a decision or for someone outside", ""]
    waiting = ["- %s · %s · needs %s · %s" % (_link(t, base), t["fields"].get("sort"),
                                             ", ".join(R.aslist(t, "needs")), R.one_line(t["fields"].get("title", "")))
               for t in k["task"] if t["fields"].get("status") == "open"
               and (t["fields"].get("sort") == "decide" or set(R.aslist(t, "needs")) & set(AWAY))]
    out += waiting or ["Nothing."]
    out += ["", "## Latest released changes", "", latest_block(), ""]
    return "\n".join(out)


def outputs():
    k = _by_kind()
    import iteration_plan
    result = {
        "README.md": readme(k),
        "VERSIONS.md": versions_index(k),
        "TODO.md": todo(k),
        "OPEN_QUESTIONS.md": open_questions(k),
        "claims/README.md": claims_index(k),
        "build/paper.md": paper(k),
        "build/BRIEF.md": brief(k),
    }
    for path in iteration_plan.plan_paths(R.ROOT):
        view = iteration_plan.read_plan_file(path)
        result[f"build/graph-plans/{view['record']}.html"] = iteration_plan.render(view)
    return result


def write():
    changed = []
    for rel, text in sorted(outputs().items()):
        p = R.path(rel)
        if not os.path.isfile(p) or R.read_text(p).replace("\r\n", "\n") != text:
            R.write_text(p, text)
            changed.append(rel)
    return changed


if __name__ == "__main__":
    for name in write():
        print("wrote %s" % name)
