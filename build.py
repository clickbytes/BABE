#!/usr/bin/env python3
"""One entry point for the whole repository. Standard library only.

    python build.py            validate, then write every generated file
    python build.py --check    validate, and compare the generated files with the sources; writes nothing
    python build.py --test     run every test suite, each as its own process; stops at the first that fails

Order matters: validate before building, because a build from invalid sources
produces a document that looks finished and is not.
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

# Each suite is its own process and only its exit code is read. Never pipe one
# through a filter: a pipe returns the exit code of the filter.
SUITES = [
    ("validator and tools", ["-m", "unittest", "discover", "-s", "tests", "-t", "."]),
    ("release", ["tools/release.py", "--self-test"]),
    ("init", ["init.py", "--self-test"]),
]


def run(label, args):
    print("\n=== %s ===" % label, flush=True)
    return subprocess.run([sys.executable] + args, cwd=ROOT).returncode


def main(argv):
    if argv == ["--check"]:
        return run("validate and compare", ["tools/check.py"])
    if argv == ["--test"]:
        for label, args in SUITES:
            code = run(label, args)
            if code:
                print("\nFAILED: %s" % label)
                return code
        print("\nevery suite passed")
        return 0
    if argv:
        print(__doc__)
        return 1
    code = run("validate", ["tools/check.py", "--no-generated"])
    if code:
        return code
    code = run("generate", ["tools/generate.py"])
    if code:
        return code
    return run("compare", ["tools/check.py"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
