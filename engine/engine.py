"""The clock, the step, and the ledger around it. Fixed; the physics is a plugin.

[D-0004](../decisions/D-0004.md): time is kept in physical units, simulation time
is an integer count of ticks, and a parcel's own step is a power of two of the
tick. An integer count is not a detail. A float time accumulates its own error,
so two runs that should be at the same instant are not, and a result that depends
on when a snapshot was taken becomes impossible to reproduce. An integer cannot
drift.

The integrator is kick-drift-kick, which is symplectic: the energy error of a
bound orbit oscillates and does not grow without bound. With every parcel at the
same level this is exactly leapfrog and the two-body orbit is exact to the order
of the scheme. With parcels at different levels it is not symplectic, and
[D-0005](../decisions/D-0005.md) rule 8 says what to do about that: measure the
drift and report it, never suppress it. The engine does that here, and
`tests/test_engine.py` checks that the drift from mixed levels is larger than
from uniform levels, so the cost of rule 8 is a measured quantity and not a
footnote.
"""

import math

from . import ledger as ledger_module
from .ledger import Ledger


class Engine:
    """One state, one clock, and the plugins that act on it."""

    #: Bumped when the step or the clock changes in a way that moves a result.
    version = "1"

    def __init__(self, state, plugins, tick_duration, scenario_name="(none)"):
        if not tick_duration > 0.0:
            raise ValueError("a tick must have a positive duration")
        self.state = state
        self.plugins = list(plugins)
        if not self.plugins:
            raise ValueError("an engine with no plugin has no physics")
        for plugin in self.plugins:
            plugin.check_against(state)
        #: The physical length of one tick, in the scenario's unit of time.
        self.tick_duration = float(tick_duration)
        #: Simulation time, as an exact count. Never a float.
        self.tick = 0
        self.scenario_name = scenario_name
        #: Pair interactions, and nodes examined. Two counters, because a plugin
        #: can trade one for the other; see engine/contract.py.
        self.work = 0
        self.visits = 0
        self._ax = [0.0] * len(state)
        self._ay = [0.0] * len(state)
        self._az = [0.0] * len(state)
        self._potential = 0.0
        self._recompute()
        #: The ledger as the run began, which every later reading is measured against.
        self.first_ledger = self.read_ledger()

    # -- time -------------------------------------------------------------

    @property
    def time(self):
        """Physical time. Derived from the integer count, never accumulated."""
        return self.tick * self.tick_duration

    def step_of(self, i):
        """The physical step of one parcel: a power of two of the tick."""
        return (1 << self.state.level[i]) * self.tick_duration

    def active_at(self, tick):
        """The parcels whose own step begins at this tick."""
        return [i for i in range(len(self.state))
                if tick % (1 << self.state.level[i]) == 0]

    @property
    def longest_step(self):
        """The tick at which every parcel is in step again."""
        return 1 << max(self.state.level) if len(self.state) else 1

    # -- the step ---------------------------------------------------------

    def _recompute(self):
        """Ask every plugin for its contribution and add them up.

        The engine adds; a plugin never sees another plugin's answer. Two laws
        that had to be composed by a plugin would not be two laws.
        """
        n = len(self.state)
        ax = [0.0] * n
        ay = [0.0] * n
        az = [0.0] * n
        potentials = []
        for plugin in self.plugins:
            result = plugin.contribute(self.state)
            self.work += result.work
            self.visits += result.visits
            if result.acceleration is not None:
                px, py, pz = result.acceleration
                for i in range(n):
                    ax[i] += px[i]
                    ay[i] += py[i]
                    az[i] += pz[i]
            potentials.append(result.potential_energy)
        self._ax, self._ay, self._az = ax, ay, az
        self._potential = math.fsum(potentials)

    def step(self):
        """Advance one tick: kick, drift, recompute, kick."""
        state = self.state
        active = self.active_at(self.tick)
        if not active:
            # No parcel begins a step here. Time still moves; nothing else does.
            self.tick += 1
            return

        for i in active:
            h = self.step_of(i)
            m = state.mass[i]
            # First half kick, in momentum, because that is what is stored.
            state.px[i] += m * self._ax[i] * 0.5 * h
            state.py[i] += m * self._ay[i] * 0.5 * h
            state.pz[i] += m * self._az[i] * 0.5 * h
            # Drift. The position is reassembled and restored, so a parcel that
            # leaves its cell is given a new cell rather than a large offset.
            x, y, z = state.position(i)
            state.set_position(i,
                               x + state.px[i] / m * h,
                               y + state.py[i] / m * h,
                               z + state.pz[i] / m * h)

        self._recompute()

        for i in active:
            h = self.step_of(i)
            m = state.mass[i]
            state.px[i] += m * self._ax[i] * 0.5 * h
            state.py[i] += m * self._ay[i] * 0.5 * h
            state.pz[i] += m * self._az[i] * 0.5 * h

        self.tick += 1

    def run(self, ticks):
        for _ in range(int(ticks)):
            self.step()
        return self

    # -- the ledger -------------------------------------------------------

    def read_ledger(self):
        return Ledger.of(self.state, self._potential)

    def drift(self):
        """How far the ledger has moved since the run began.

        Energy is measured against the total energy at the start, not against each
        part, because the parts trade with one another: kinetic energy rising as
        potential falls is the system working, not an error. Momentum is measured
        against the total momentum of the matter, since a system at rest has a
        total momentum of zero and a relative drift from zero means nothing.
        """
        now = self.read_ledger()
        first = self.first_ledger
        scale_energy = abs(first.energy_total)
        scale_momentum = math.fsum(
            math.sqrt(self.state.px[i] ** 2 + self.state.py[i] ** 2
                      + self.state.pz[i] ** 2) for i in range(len(self.state)))
        out = {}
        for part in ledger_module.PARTS:
            moved = now[part] - first[part]
            if part.startswith("energy_"):
                scale = scale_energy
            elif part.startswith("momentum_") or part.startswith("angular_momentum_"):
                scale = scale_momentum
            else:
                scale = abs(first[part])
            out[part] = moved / scale if scale else moved
        out["energy_total"] = ((now.energy_total - first.energy_total) / scale_energy
                              if scale_energy else now.energy_total - first.energy_total)
        return out

    def worst_drift(self):
        drift = self.drift()
        part = max(drift, key=lambda k: abs(drift[k]))
        return part, drift[part]

    # -- what a run says about itself -------------------------------------

    def describe(self):
        """Every version that produced the numbers, and what the run cost.

        [D-0005](../decisions/D-0005.md) rule 2: the cost is reported beside the
        error, never on its own. The error here is the drift of the ledger, which
        is the only error the engine can know without a reference run; an error
        against a reference belongs to the analysis that made the reference.
        """
        part, worst = self.worst_drift()
        levels = sorted(set(self.state.level))
        lines = [
            "scenario                %s" % self.scenario_name,
            "engine version          %s" % self.version,
            "state description       version %s" % self.state.version,
        ]
        for plugin in self.plugins:
            lines.append("plugin                  %s" % plugin.describe())
        lines += [
            "parcels                 %d" % len(self.state),
            "bytes a parcel          %.1f (%d in all, version %s of the layout)"
            % (self.state.bytes_on_the_card() / max(1, len(self.state)),
               self.state.bytes_on_the_card(), self.state.version),
            "step levels             %s, so the longest step is %d ticks"
            % (", ".join(str(l) for l in levels), self.longest_step),
            "ticks run               %d" % self.tick,
            "tick duration           %g" % self.tick_duration,
            "simulation time         %g" % self.time,
            "pair interactions       %d" % self.work,
            "nodes examined          %d" % self.visits,
            "worst ledger drift      %s, %+.3e relative" % (part, worst),
        ]
        return "\n".join(lines)
