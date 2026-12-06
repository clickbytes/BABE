"""The reference implementation: the same engine, small enough to read.

[D-0003](../decisions/D-0003.md) rule 3 makes this the authority for parity. The
GPU engine is faster and this one is right; where they disagree, this one is
taken to be correct until the disagreement is explained.

It is written with the standard library alone. That is not minimalism: `build.py
--test` runs every suite under `tests/` and the continuous integration installs
nothing, so a suite that imported anything else would fail on four
configurations. A toy run is hundreds of parcels, so plain Python is enough.

    python -m engine engine/scenarios/two_body.json --ticks 628
"""

from .state import State                     # noqa: F401
from .ledger import Ledger                   # noqa: F401
from .engine import Engine                   # noqa: F401
from .scenario import Scenario, read         # noqa: F401
from . import contract                       # noqa: F401

__all__ = ["State", "Ledger", "Engine", "Scenario", "read", "contract"]
