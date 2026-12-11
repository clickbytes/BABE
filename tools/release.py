#!/usr/bin/env python3
"""Opening and closing a version, and deciding whether a push to the main branch is a release.

    python tools/release.py --open 0.Y --question Q-NNNN   on main: the branch version/0.Y, version 0.Y.0, an iteration
    python tools/release.py --close                        on version/0.Y: close the version (changelog, citation, views)
    python tools/release.py --decide                       for the pipeline: prints `release vX.Y.Z`, `nothing` or `refuse`
    python tools/release.py --notes                        the newest released section of the changelog, as release notes
    python tools/release.py --self-test

The model: `main` is an index and always holds the highest released version. One iteration is one branch,
`version/0.Y`, and one version, `0.Y.Z` (`Y` the iteration, `Z` an erratum to it). A version has two states, both
read from the files: *in progress* (the changelog has no section for it) and *released* (it has). The merge of
`version/0.Y` into `main` is the release; the pipeline sets the tag `v0.Y.Z`, and nobody pushes one.

A version number means a change to what a reader is given. So:

- a version with no tag yet is a release, and the pipeline sets the tag;
- a push that leaves the reader's files as they were at the tag releases nothing (tooling takes no number);
- a push that changes them under a number already tagged is refused, and so is a push that holds a version
  still in progress.

Standard library only; `--decide`, `--open` and the self-test ask git.
"""

import datetime
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import records as R  # noqa: E402

# What a reader is given: the formulation, the manuscript and every record that shows in it.
# Task plans and tooling do not take a version number. Formal plans preserve
# the evidence and approvals included in an iteration's release.
READER = ["HYPOTHESIS.md", "manuscript", "claims", "questions", "decisions", "sources",
          "iterations", ":(glob)plans/I-*.json"]


def _git(root, *args):
    return subprocess.run(["git", "-c", "user.name=release", "-c", "user.email=release@example.invalid"] + list(args),
                          cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")


def _version_in(pyproject):
    m = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.M)
    return m.group(1) if m else ""


def _released_in(changelog):
    return re.findall(r"^## (\d+\.\d+\.\d+) \(\d{4}-\d{2}-\d{2}\)", changelog, re.M)


def _version_of(root):
    return _version_in(R.read_text(os.path.join(root, "pyproject.toml")))


def _is_released(root):
    p = os.path.join(root, "CHANGELOG.md")
    return os.path.isfile(p) and _version_of(root) in _released_in(R.read_text(p))


def decide(root):
    tag = "v" + _version_of(root)
    if tag not in _git(root, "tag", "--list").stdout.split():
        return "release " + tag if _is_released(root) else "refuse"
    # Git pathspecs are valid even if empty or deleted in the working tree.
    changed = _git(root, "diff", "--quiet", tag, "HEAD", "--", *READER).returncode != 0
    return "refuse" if changed else "nothing"


def notes():
    for heading, entries in R.changelog():
        if heading != "Unreleased":
            return "\n".join("- " + e for e in entries)
    return ""


def set_version_files(new, date=None):
    """The version in every file that states it; the release date in the citation only when there is one."""
    for rel, pattern, line in [
        ("pyproject.toml", r'^version\s*=\s*"[^"]+"', 'version = "%s"' % new),
        ("HYPOTHESIS.md", r"^\*\*Version:\*\* \S+", "**Version:** %s" % new),
    ]:
        text = R.read_text(R.path(rel))
        R.write_text(R.path(rel), re.sub(pattern, lambda _m: line, text, count=1, flags=re.M))
    cff = R.read_text(R.path("CITATION.cff"))
    cff = re.sub(r"^date-released:.*\n?", "", cff, flags=re.M)
    tail = ('\ndate-released: "%s"' % date) if date else ""
    cff = re.sub(r'^version:.*$', lambda _m: 'version: "%s"%s' % (new, tail), cff, count=1, flags=re.M)
    R.write_text(R.path("CITATION.cff"), cff if cff.endswith("\n") else cff + "\n")


def _open_branches(root):
    """Branches version/* whose version is still in progress, local and remote, read from the tips."""
    refs = _git(root, "for-each-ref", "--format=%(refname)", "refs/heads/version", "refs/remotes").stdout.split()
    seen, out = set(), []
    for ref in refs:
        name = re.sub(r"^refs/(heads|remotes/[^/]+)/", "", ref)
        if not R.BRANCH_RE.match(name) or name in seen:
            continue
        seen.add(name)
        py, log = _git(root, "show", ref + ":pyproject.toml"), _git(root, "show", ref + ":CHANGELOG.md")
        if py.returncode == 0 and log.returncode == 0 and _version_in(py.stdout) not in _released_in(log.stdout):
            out.append(name)
    return out


def open_version(minor, question, base="main"):
    root = R.ROOT
    if not R.MINOR_RE.match(minor):
        sys.exit("the version to open is 0.Y, for example 0.2")
    here = _git(root, "branch", "--show-current")
    if here.returncode != 0:
        sys.exit("this is not a git checkout")
    if here.stdout.strip() != base:
        sys.exit("a version is opened from %s, and this is %s" % (base, here.stdout.strip() or "a detached head"))
    if _git(root, "status", "--porcelain").stdout.strip():
        sys.exit("the working tree is not clean: commit or stash first")
    if R.state() != "released":
        sys.exit("%s holds version %s, which is in progress" % (base, R.version()))
    major, y = R.version().split(".")[:2]
    if minor != "%s.%d" % (major, int(y) + 1):
        sys.exit("the next version is %s.%d, and %s was asked for" % (major, int(y) + 1, minor))
    name = "version/" + minor
    if _git(root, "rev-parse", "--verify", "-q", name).returncode == 0:
        sys.exit("the branch %s exists already" % name)
    other = [b for b in _open_branches(root) if b != name]
    if other:
        print("warning: one numbered branch is open at a time, and %s is still in progress" % ", ".join(other))
    q = R.load_all().get(question)
    if q is None or q["kind"] != "question" or q["fields"].get("status") not in ("proposed", "open"):
        sys.exit("%s is not an open or proposed question" % question)
    made = _git(root, "switch", "-c", name)
    if made.returncode != 0:
        sys.exit(made.stderr.strip())
    set_version_files(minor + ".0")
    import cli
    cli.cmd_new(["iteration", q["fields"].get("title", "").replace('"', "'"), "--question", question,
                 "--status", "running"])
    import generate
    generate.write()
    print("opened %s: version %s.0 in progress, and an iteration on %s. Write the prediction first, commit it on its "
          "own, then work." % (name, minor, question))


def close_version(today=None):
    if R.state() != "in progress":
        sys.exit("version %s is released already; nothing is open to close" % R.version())
    log = R.read_text(R.path("CHANGELOG.md"))
    m = re.search(r"^## Unreleased[ \t]*\n(.*?)(?=^## |\Z)", log, re.S | re.M)
    if not m or not re.search(r"^- ", m.group(1), re.M):
        sys.exit("'## Unreleased' in CHANGELOG.md holds no entry: a version says what changed and which way it cut")
    minor = R.minor_of(R.version())
    done = [r for r in R.load("iteration") if r["fields"] and r["fields"].get("version") == minor
            and r["fields"].get("status") == "closed"]
    if not done:
        sys.exit("no iteration of version %s is closed: close the iteration first" % minor)
    import iteration_plan
    plan_errors = iteration_plan.record_errors(R.ROOT, R.load_all())
    if plan_errors:
        where, reason = plan_errors[0]
        sys.exit(f"iteration plan {where}: {reason}")
    today = today or datetime.date.today().isoformat()
    R.write_text(R.path("CHANGELOG.md"),
                 log.replace("## Unreleased", "## Unreleased\n\n## %s (%s)" % (R.version(), today), 1))
    set_version_files(R.version(), today)
    import generate
    generate.write()
    print("version %s closed. Review the diff, run `python build.py --test`, commit, and open the pull request "
          "from version/%s to main: its merge is the release." % (R.version(), minor))


QUESTION_RECORD = """---
id: Q-9001
kind: question
title: "A question written by the self-test"
status: open
needs: [data]
blocks: []
blocked_by: []
answered_by: []
introduced: 0.1.0
---

## The question

A question.

## What would close it

An answer.

## Where it stands
"""

ITERATION_RECORD = """---
id: I-9001
kind: iteration
title: "An iteration written by the self-test"
status: closed
question: Q-9001
version: 0.1
opened: 2026-12-03
closed: 2026-12-03
---

## Question

A question.

## Prediction, written before the result

A prediction.

## Method

A method.

## Result

A result.

## Decision

A decision.

## What it opens

Nothing.
"""


def _run(copy, env, *args):
    e = dict(os.environ, **env)
    return subprocess.run([sys.executable] + list(args), cwd=copy, capture_output=True, text=True, encoding="utf-8", errors="replace", env=e)


def self_test():
    """decide() on a scratch repository, through its answers; then a whole cycle on a copy of this repository:
    close 0.1, merge, release, open 0.2, work, close, merge, release, then a change of tooling alone."""
    tmp = tempfile.mkdtemp(prefix="release-test-")
    try:
        repo = os.path.join(tmp, "scratch")
        os.makedirs(os.path.join(repo, "tools"))
        released = lambda v: "# Changelog\n\n## Unreleased\n\n## %s (2026-01-01)\n\n- [neutral] x\n" % v
        R.write_text(os.path.join(repo, "pyproject.toml"), 'version = "0.1.0"\n')
        R.write_text(os.path.join(repo, "CHANGELOG.md"), "# Changelog\n\n## Unreleased\n\n- [neutral] x\n")
        R.write_text(os.path.join(repo, "HYPOTHESIS.md"), "first\n")
        R.write_text(os.path.join(repo, "tools", "x.py"), "pass\n")
        _git(repo, "init", "-q")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "one")
        assert decide(repo) == "refuse", "a version in progress was released: " + decide(repo)
        R.write_text(os.path.join(repo, "CHANGELOG.md"), released("0.1.0"))
        _git(repo, "commit", "-q", "-am", "closed")
        assert decide(repo) == "release v0.1.0", decide(repo)
        _git(repo, "tag", "v0.1.0")
        assert decide(repo) == "nothing", decide(repo)
        R.write_text(os.path.join(repo, "tools", "x.py"), "print(1)\n")
        _git(repo, "commit", "-q", "-am", "tooling")
        assert decide(repo) == "nothing", "tooling takes no version number"
        R.write_text(os.path.join(repo, "HYPOTHESIS.md"), "second\n")
        _git(repo, "commit", "-q", "-am", "formulation")
        assert decide(repo) == "refuse", "a reader's file changed under a number already tagged"
        R.write_text(os.path.join(repo, "pyproject.toml"), 'version = "0.2.0"\n')
        R.write_text(os.path.join(repo, "CHANGELOG.md"), released("0.2.0"))
        _git(repo, "commit", "-q", "-am", "version")
        assert decide(repo) == "release v0.2.0", decide(repo)

        copy = os.path.join(tmp, "copy")
        shutil.copytree(R.ROOT, copy, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".venv"))
        # The records the cycle needs are written here, so that the test holds in a project whose example is removed.
        R.write_text(os.path.join(copy, "questions", "Q-9001.md"), QUESTION_RECORD)
        R.write_text(os.path.join(copy, "iterations", "I-9001.md"), ITERATION_RECORD)
        import iteration_plan

        def finish_test_plan(plan):
            for node in plan["nodes"]:
                for action, actor in (("start", node["owner"]), ("submit", node["owner"]),
                                      ("approve", node["reviewer"])):
                    plan["events"].append({"node": node["id"], "actor": actor,
                                           "action": action, "note": "Recorded by the release self-test."})
            return plan

        iteration_plan.write(Path(copy, "plans", "I-9001.json"), finish_test_plan(
            iteration_plan.initial_iteration("I-9001", "Release self-test")))
        ids = os.path.join(copy, "IDS.txt")
        R.write_text(ids, R.read_text(ids).rstrip("\n") + "\nQ-9001\nI-9001\n")
        # Start from a version in progress, whatever state this repository is in.
        log = os.path.join(copy, "CHANGELOG.md")
        R.write_text(log, re.sub(r"^## \d+\.\d+\.\d+ \(\d{4}-\d{2}-\d{2}\)\n", "", R.read_text(log), flags=re.M))
        cff = os.path.join(copy, "CITATION.cff")
        R.write_text(cff, re.sub(r"^date-released:.*\n?", "", R.read_text(cff), flags=re.M))
        git = lambda *a: _git(copy, *a)
        rel = lambda *a, **env: _run(copy, env, "tools/release.py", *a)
        on = lambda branch: {"RESEARCH_BRANCH": branch}

        cur = _version_of(copy)
        a = R.minor_of(cur)
        b = "0.%d" % (int(a.split(".")[1]) + 1)
        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        git("switch", "-q", "-c", "version/" + a)
        assert rel("--close", **on("version/" + a)).returncode == 0, "0.1 was not closed"
        r = _run(copy, on("version/" + a), "tools/check.py")
        assert r.returncode == 0, "after closing a version the validator refuses the repository:\n" + r.stdout
        assert rel("--close", **on("version/" + a)).returncode != 0, "a released version was closed again"
        git("add", "-A")
        git("commit", "-q", "-m", "close 0.1")
        git("switch", "-q", "main")
        git("merge", "-q", "--no-ff", "-m", "merge version/0.1", "version/" + a)
        r = _run(copy, on("main"), "tools/check.py")
        assert r.returncode == 0, "main refuses its own released version:\n" + r.stdout
        answer = rel("--decide", **on("main"))
        assert answer.stdout.strip() == "release v" + cur, answer.stdout + answer.stderr
        git("tag", "v" + cur)

        question = "Q-9001"
        assert rel("--open", "0.%d" % (int(b.split(".")[1]) + 1), "--question", question, **on("main")).returncode != 0, "a number was skipped"
        assert rel("--open", b, "--question", "Q-9999", **on("main")).returncode != 0, "a question that is not there"
        done = rel("--open", b, "--question", question, **on("main"))
        assert done.returncode == 0, done.stdout + done.stderr
        assert git("branch", "--show-current").stdout.strip() == "version/" + b
        assert _version_of(copy) == b + ".0"
        iteration = [n for n in os.listdir(os.path.join(copy, "iterations")) if n.startswith("I-") and
                     ("version: " + b) in R.read_text(os.path.join(copy, "iterations", n))][0]
        p = os.path.join(copy, "iterations", iteration)
        fill = lambda text, names: re.sub(r"(## (?:%s)\n\n)<!--.*?-->" % "|".join(names),
                                          lambda m: m.group(1) + "Written by the self-test.", text, flags=re.S)
        R.write_text(p, fill(R.read_text(p), ["Question", "Prediction, written before the result", "Method"]))
        r = _run(copy, on("main"), "tools/check.py")
        assert "[branch]" in r.stdout, "main holding a version in progress went unremarked"
        r = _run(copy, on("version/" + b), "tools/check.py")
        assert r.returncode == 0, "a freshly opened version is refused:\n" + r.stdout
        assert rel("--close", **on("version/" + b)).returncode != 0, "a version was closed with no closed iteration"
        git("add", "-A")
        git("commit", "-q", "-m", "open 0.2")

        text = R.read_text(p).replace("status: running", "status: closed").replace("closed:", "closed: 2026-12-04", 1)
        R.write_text(p, fill(text, ["Result", "Decision"]))
        log = os.path.join(copy, "CHANGELOG.md")
        R.write_text(log, R.read_text(log).replace("## Unreleased", "## Unreleased\n\n- [neutral] A change made by the self-test.", 1))
        incomplete = rel("--close", **on("version/" + b))
        assert incomplete.returncode != 0 and "unfinished nodes" in incomplete.stderr
        plan = Path(copy, "plans", iteration.removesuffix(".md") + ".json")
        iteration_plan.write(plan, finish_test_plan(iteration_plan.load(plan)))
        assert rel("--close", **on("version/" + b)).returncode == 0, "0.2 was not closed"
        git("add", "-A")
        git("commit", "-q", "-m", "close 0.2")
        git("switch", "-q", "main")
        git("merge", "-q", "--no-ff", "-m", "merge version/0.2", "version/" + b)
        r = _run(copy, on("main"), "tools/check.py")
        assert r.returncode == 0, "main refuses the released 0.2:\n" + r.stdout
        answer = rel("--decide", **on("main"))
        assert answer.stdout.strip() == "release v" + b + ".0", answer.stdout + answer.stderr
        git("tag", "v" + b + ".0")
        versions = R.read_text(os.path.join(copy, "VERSIONS.md"))
        assert ("| " + b + ".0 |") in versions and ("| " + cur + " |") in versions, "the index of versions lacks a released version"
        R.write_text(os.path.join(copy, "tools", "extra.py"), "pass\n")
        git("add", "-A")
        git("commit", "-q", "-m", "tooling")
        assert rel("--decide", **on("main")).stdout.strip() == "nothing", "tooling took a version number"
        changed_plan = iteration_plan.load(plan)
        changed_plan["title"] += " (edited after tagging)"
        iteration_plan.write(plan, changed_plan)
        git("commit", "-q", "-am", "change the released formal plan")
        assert rel("--decide", **on("main")).stdout.strip() == "refuse", "released graph revision escaped the version guard"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("release: self-test passed")
    return 0


def _option(argv, name):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None


def main(argv):
    if argv == ["--decide"]:
        answer = decide(R.ROOT)
        print(answer)
        if answer == "refuse":
            sys.stderr.write("refused: either a file among %s changed under version %s, which is already tagged, "
                             "or version %s is still in progress. A change to what a reader is given needs a new "
                             "version, opened with --open on main and closed with --close on its branch.\n"
                             % (", ".join(READER), R.version(), R.version()))
        return 1 if answer == "refuse" else 0
    if argv == ["--notes"]:
        print(notes())
        return 0
    if argv == ["--self-test"]:
        return self_test()
    if argv == ["--close"]:
        close_version()
        return 0
    if argv[:1] == ["--open"] and _option(argv, "--open") and _option(argv, "--question"):
        open_version(_option(argv, "--open"), _option(argv, "--question"), _option(argv, "--from") or "main")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
