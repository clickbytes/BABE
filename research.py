#!/usr/bin/env python3
"""Entry point for the record command line. See tools/cli.py.

    python research.py stat
    python research.py context C-0001
    python research.py new question "TITLE"
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
import cli  # noqa: E402

if __name__ == "__main__":
    sys.exit(cli.main(sys.argv[1:]))
