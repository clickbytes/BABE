"""Saving a run and resuming it, bit-for-bit.

A snapshot is JSON, for the same reason a scenario is (D-0004, forced by the
continuous integration running Python 3.10 with nothing installed). It carries
exactly what a run cannot re-derive from a scenario file alone:

- every parcel array, including fields a scenario never sets, such as the step
  level this engine may itself have moved (`Engine.update_levels`) or the
  theta a scenario never named outright but `Engine.tune_parameter` chose;
- the tick count -- an exact integer, never the physical time, which is always
  derived and never stored, so there is nothing for resuming to re-accumulate;
- the running cost counters (`work`, `visits`), so a resumed run's own totals
  describe the whole history and not only the time since it was resumed;
- the ledger the run truly began with, so drift measured after resuming is
  still measured against the one true start and not against the state at the
  moment of resuming;
- each plugin's module and version, checked against what is installed when the
  snapshot is read back, for the same reason a scenario checks a plugin's
  version (D-0002: nothing here may silently run on a different law than the
  one that produced the numbers being resumed).

**A snapshot is not a scenario.** A scenario is initial conditions, written by
a human or a generator, and the engine derives everything else from it: the
leapfrog stagger, the first ledger, the initial levels. A snapshot already
carries a run's own derived state -- a leapfrog-staggered momentum, levels this
engine already set -- and `Engine`'s `_resume` path exists precisely so that
loading one does not re-derive, and so double-apply, any of that.
"""

import json

from . import contract
from .engine import Engine
from .ledger import Ledger
from .state import State

#: The state fields carried whole, one list each, in the order State.__init__
#: creates them.
_STATE_LIST_FIELDS = ("ident", "cx", "cy", "cz", "ox", "oy", "oz",
                      "px", "py", "pz", "mass", "support", "level",
                      "internal_energy", "radiation_energy")


def to_dict(engine):
    """Everything needed to resume this engine exactly where it is."""
    state = engine.state
    state_data = {"cell_size": state.cell_size, "version": state.version}
    for field in _STATE_LIST_FIELDS:
        state_data[field] = list(getattr(state, field))
    state_data["composition"] = [list(c) for c in state.composition]
    state_data["provenance"] = [list(p) for p in state.provenance]
    return {
        "snapshot_version": 1,
        "scenario_name": engine.scenario_name,
        "tick_duration": engine.tick_duration,
        "integrator": engine.integrator,
        "adaptive_eta": engine.adaptive_eta,
        "adaptive_max_level": engine.adaptive_max_level,
        "tick": engine.tick,
        "work": engine.work,
        "visits": engine.visits,
        "first_ledger": dict(engine.first_ledger.values),
        # The per-parcel acceleration and internal-energy rate each one was
        # last kicked with, and the potential energy figure on hand. Not
        # derivable by recomputing: for a parcel not at a step boundary this
        # is deliberately stale, and read_ledger's backward half-kick must
        # undo exactly the kick that was actually applied, not a fresher
        # force from the state as it now sits.
        "ax": list(engine._ax), "ay": list(engine._ay), "az": list(engine._az),
        "energy_rate": list(engine._energy_rate),
        "potential": engine._potential,
        "state": state_data,
        "plugins": [{"module": plugin.module.__name__, "version": plugin.version,
                     "parameters": dict(plugin.parameters)}
                    for plugin in engine.plugins],
    }


def save(engine, path):
    """Write `engine`'s exact state to `path`, as JSON."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(to_dict(engine), handle)


def from_dict(data):
    """The inverse of `to_dict`: an Engine resumed exactly where it was saved."""
    if data.get("snapshot_version") != 1:
        raise ValueError("snapshot_version is %r, and this reader knows 1"
                         % (data.get("snapshot_version"),))
    sd = data["state"]
    state = State(sd["cell_size"])
    if state.version != sd["version"]:
        raise ValueError(
            "the snapshot is state version %s and this engine reads version %s"
            % (sd["version"], state.version))
    for field in _STATE_LIST_FIELDS:
        setattr(state, field, list(sd[field]))
    state.composition = [tuple(tuple(e) for e in c) for c in sd["composition"]]
    state.provenance = [tuple(p) for p in sd["provenance"]]
    n = len(state.mass)
    for field in _STATE_LIST_FIELDS + ("composition", "provenance"):
        if len(getattr(state, field)) != n:
            raise ValueError("the snapshot's %r has %d entries and mass has %d"
                             % (field, len(getattr(state, field)), n))
    for field in ("ax", "ay", "az", "energy_rate"):
        if len(data[field]) != n:
            raise ValueError("the snapshot's %r has %d entries and mass has %d"
                             % (field, len(data[field]), n))

    plugins = []
    for entry in data["plugins"]:
        plugin = contract.load(entry["module"], entry["parameters"])
        if plugin.version != entry["version"]:
            raise ValueError(
                "the snapshot was taken with %s version %s and version %s is "
                "installed; resuming on a different law would not be resuming"
                % (plugin.name, entry["version"], plugin.version))
        plugins.append(plugin)

    return Engine(state, plugins, data["tick_duration"],
                 scenario_name=data["scenario_name"], integrator=data["integrator"],
                 adaptive_eta=data["adaptive_eta"],
                 adaptive_max_level=data["adaptive_max_level"],
                 _resume={"tick": data["tick"], "work": data["work"],
                         "visits": data["visits"],
                         "first_ledger": Ledger(data["first_ledger"]),
                         "ax": data["ax"], "ay": data["ay"], "az": data["az"],
                         "energy_rate": data["energy_rate"],
                         "potential": data["potential"]})


def load(path):
    """Read a snapshot file and return the Engine it describes."""
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    return from_dict(data)
