#!/usr/bin/env python3
"""First set-up, in one command. Standard library only.

Starting a project from the boilerplate (once):

    python init.py --name "Recurrent Abiogenesis on Earth" --slug recurrent-abiogenesis \
                   --author "Jan Kowalski" --repo owner/recurrent-abiogenesis

    names the project in every file that states it, removes the worked example
    (keep it with --keep-examples), installs the commit gate and builds.

After cloning a project that already exists:

    python init.py

    checks the machine, installs the commit gate and validates.

    python init.py --self-test    is its own test
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import records as R  # noqa: E402

NAME, SLUG, AUTHOR, REPO = "Research Boilerplate", "research-boilerplate", "AUTHOR NAME", "OWNER/REPO"

# The files that state the project's name, its author or its address.
NAMED = ["tools/readme-template.md", "pyproject.toml", "CITATION.cff", "HYPOTHESIS.md",
         "LICENSES/MIT.txt", "manuscript/00-front.md"]

# The worked example: these files, every record marked `example: yes`, and every
# block between `example:start` and `example:end` in a Markdown or BibTeX file.
EXAMPLE_FILES = ["analysis/example_estimate.py", "analysis/results/example.csv", "tests/test_example.py"]
BLOCK_RE = re.compile(r"^(?:<!--|%) example:start.*?^(?:<!--|%) example:end[^\n]*\n", re.S | re.M)


def pristine():
    return NAME in R.read_text(R.path("tools", "readme-template.md"))


def rename(name, slug, author, repo):
    for rel in NAMED:
        text = R.read_text(R.path(rel))
        text = text.replace(NAME, name).replace(SLUG, slug).replace(AUTHOR, author).replace(REPO, repo)
        R.write_text(R.path(rel), text)


def start_version():
    """A new project starts as 0.1.0 in progress, whatever state the boilerplate it came from was in: the released
    sections of the boilerplate's changelog are not the project's history, and its entries stay under Unreleased."""
    import release
    log = R.read_text(R.path("CHANGELOG.md"))
    R.write_text(R.path("CHANGELOG.md"), re.sub(r"^## \d+\.\d+\.\d+ \(\d{4}-\d{2}-\d{2}\)\n", "", log, flags=re.M))
    release.set_version_files("0.1.0")


def strip_examples():
    gone = []
    for rec in R.load_all().values():
        if rec["fields"].get("example") == "yes":
            os.remove(R.path(rec["path"]))
            gone.append(rec["id"])
    keep = [i for i in R.ledger() if i not in gone]
    head = [line for line in R.read_text(R.path(R.LEDGER)).split("\n") if line.startswith("#")]
    R.write_text(R.path(R.LEDGER), "\n".join(head + keep) + "\n")
    for rel in EXAMPLE_FILES:
        if os.path.isfile(R.path(rel)):
            os.remove(R.path(rel))
    for folder, _dirs, names in os.walk(ROOT):
        if ".git" in folder.split(os.sep) or os.path.basename(folder) in ("templates", "docs", "__pycache__"):
            continue
        for n in names:
            if n.endswith((".md", ".bib")):
                p = os.path.join(folder, n)
                text = R.read_text(p)
                if "example:start" in text:
                    R.write_text(p, BLOCK_RE.sub("", text))
    return gone


def install_gate():
    if not os.path.isdir(R.path(".git")):
        return "not a git checkout: the commit gate was not installed"
    r = subprocess.run(["git", "config", "core.hooksPath", "tools/hooks"], cwd=ROOT)
    return "commit gate installed (tools/hooks/pre-commit)" if r.returncode == 0 else "git refused the hook path"


def self_test():
    if not pristine():
        print("init: self-test skipped: this project is already named, and the test names a project from the boilerplate")
        return 0
    tmp = tempfile.mkdtemp(prefix="init-test-")
    try:
        for label, extra in (("with the example removed", []), ("with the example kept", ["--keep-examples"])):
            copy = os.path.join(tmp, "copy" + str(len(extra)))
            shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
            run = lambda *a: subprocess.run([sys.executable] + list(a), cwd=copy, capture_output=True, text=True)
            r = run("init.py", "--name", "A Test Project", "--slug", "a-test-project",
                    "--author", "A. Tester", "--repo", "tester/a-test-project", *extra)
            assert r.returncode == 0, "%s, init failed:\n%s%s" % (label, r.stdout, r.stderr)
            c = run("build.py", "--check")
            assert c.returncode == 0, "%s, the validator refuses the new project:\n%s" % (label, c.stdout)
            t = run("-m", "unittest", "discover", "-s", "tests", "-t", ".")
            assert t.returncode == 0, "%s, the new project's own tests fail:\n%s" % (label, t.stderr[-3000:])
            readme = R.read_text(os.path.join(copy, "README.md"))
            assert "A Test Project" in readme and NAME not in readme, "the README still names the boilerplate"
            assert os.path.isfile(os.path.join(copy, "claims", "C-0001.md")) == bool(extra), label
            assert "in progress, draft" in readme and "**Version 0.1.0**" in readme, label + ": the new project is not 0.1 in progress"
            assert ("Last closed iteration" in readme) == bool(extra), label + ": the README misstates the iterations"
            if not extra:
                for sentence in ("No iteration has been closed yet.", "Nothing has been refuted yet.",
                                 "No claim is recorded yet.", "No version has been released yet.",
                                 "The statement of the hypothesis is not written yet."):
                    assert sentence in readme, "%s: the README of an empty project lacks %r" % (label, sentence)
                assert os.path.isfile(os.path.join(copy, "VERSIONS.md")), label
            again = run("init.py", "--name", "Another", "--slug", "another", "--author", "B", "--repo", "b/another")
            assert again.returncode != 0, "a project was named a second time"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("init: self-test passed")
    return 0


def main(argv):
    if argv == ["--self-test"]:
        return self_test()
    opts, flags = {}, set()
    i = 0
    while i < len(argv):
        if argv[i] in ("--name", "--slug", "--author", "--repo") and i + 1 < len(argv):
            opts[argv[i][2:]] = argv[i + 1]
            i += 2
        elif argv[i] == "--keep-examples":
            flags.add("keep")
            i += 1
        else:
            print(__doc__)
            return 1
    if sys.version_info < (3, 10):
        print("Python 3.10 or later is needed; this is %s" % sys.version.split()[0])
        return 1
    if opts:
        missing = [k for k in ("name", "slug", "author", "repo") if k not in opts]
        if missing:
            print("also needed: %s" % ", ".join("--" + m for m in missing))
            return 1
        if not pristine():
            print("this project is already named; `python init.py` alone sets up a clone")
            return 1
        rename(opts["name"], opts["slug"], opts["author"], opts["repo"])
        start_version()
        print("named: %s (%s)" % (opts["name"], opts["repo"]))
        if "keep" not in flags:
            print("worked example removed: %s" % ", ".join(sorted(strip_examples())))
    print(install_gate())
    code = subprocess.run([sys.executable, "build.py"], cwd=ROOT).returncode
    if code == 0 and opts:
        print("\nThe project starts as version 0.1, in progress: work on the branch version/0.1 and open the pull request to "
              "main once it is closed (`python tools/release.py --close`).")
        print("Next: state the first formulation in HYPOTHESIS.md (T-0001) and the question in Q-0001.")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
