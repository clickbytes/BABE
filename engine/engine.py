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
import random

from . import contract
from . import ledger as ledger_module
from .ledger import Ledger


class Engine:
    """One state, one clock, and the plugins that act on it."""

    #: Bumped when the step or the clock changes in a way that moves a result.
    version = "1"

    #: The two integrators. Both are kick-drift-kick for a parcel's own step;
    #: they differ in what the other parcels are doing while it takes that step.
    #:
    #: "paired" drifts only the parcels that are taking a step. It is exactly
    #: leapfrog when every parcel is at the same level, and when they are not, a
    #: slow parcel jumps a whole step ahead while the fast ones are still behind
    #: it, so the force they feel comes from a position in their future.
    #:
    #: "block" drifts **every** parcel every tick and recomputes the force only
    #: for the parcels taking a step. The positions are then always at one
    #: common time, which removes that inconsistency, and the saving is kept
    #: because a drift is three multiplications and a force is the expensive part.
    #:
    #: **"block" is the default**, measured on 2026-12-06 to beat "paired" on
    #: both axes at once, not traded against each other: conservation under
    #: mixed levels about 104 times better, and the only one of the two that
    #: realises any computational saving from individual steps at all.
    #: "paired" must recompute every parcel's force every tick regardless of
    #: how many are active, because an inactive parcel's stored acceleration
    #: is what its own next kick will use, and letting it go stale against the
    #: parcels that did move would make the inconsistency worse, not better.
    #: Measured: force work over 16 ticks of a graded Plummer cloud was
    #: identical under "paired" whether levels were uniform or graded (954534
    #: against 954567), and fell to 683783, about 28% less, under "block" with
    #: the same graded levels. So "paired" pays the full cost of D-0005 rule 8
    #: and keeps none of its saving. It is kept for comparison, not for use.
    INTEGRATORS = ("paired", "block")

    def __init__(self, state, plugins, tick_duration, scenario_name="(none)",
                 integrator="block", adaptive_eta=None, adaptive_max_level=20,
                 _resume=None):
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
        if integrator not in self.INTEGRATORS:
            raise ValueError("integrator is one of %s, not %r"
                             % (", ".join(self.INTEGRATORS), integrator))
        self.integrator = integrator
        if adaptive_eta is not None and not adaptive_eta > 0.0:
            raise ValueError("adaptive_eta must be positive")
        #: When set, the engine sets its own step levels after every
        #: synchronized tick, from this project's own measured force -- see
        #: `update_levels`. When None, a scenario's levels are fixed for the run.
        self.adaptive_eta = adaptive_eta
        self.adaptive_max_level = adaptive_max_level
        #: Simulation time, as an exact count. Never a float.
        self.tick = 0
        self.scenario_name = scenario_name
        #: Pair interactions, and nodes examined. Two counters, because a plugin
        #: can trade one for the other; see engine/contract.py.
        self.work = 0
        self.visits = 0
        if _resume is not None:
            # A snapshot already carries a leapfrog-staggered, already-leveled
            # state and the exact per-parcel acceleration each one was last
            # kicked with. Recomputing that acceleration fresh here, as a plain
            # construction does, would make it current rather than the (possibly
            # stale, for a parcel not at a step boundary) value the forward kick
            # actually used -- which read_ledger's backward half-kick depends on
            # being exact. So resuming restores it instead of asking for it, and
            # none of the derivation below runs. See engine/snapshot.py.
            self._ax = list(_resume["ax"])
            self._ay = list(_resume["ay"])
            self._az = list(_resume["az"])
            self._energy_rate = list(_resume["energy_rate"])
            self._potential = _resume["potential"]
            self.tick = _resume["tick"]
            self.work = _resume["work"]
            self.visits = _resume["visits"]
            self.first_ledger = _resume["first_ledger"]
            return
        self._ax = [0.0] * len(state)
        self._ay = [0.0] * len(state)
        self._az = [0.0] * len(state)
        self._energy_rate = [0.0] * len(state)
        self._potential = 0.0
        self._recompute()
        if self.adaptive_eta is not None:
            # Set before the stagger kick below, which reads step_of(i) and
            # must not use levels from before the force that justifies them.
            self.update_levels(self.adaptive_eta, self.adaptive_max_level)
        if self.integrator == "block":
            # Stagger the velocities, which is what leapfrog needs to start: each
            # parcel is given the opening half of its own first step. From here
            # on a boundary carries a full kick, being the close of one step and
            # the open of the next. Internal energy is staggered the same way,
            # for the same reason: read_ledger's undo below assumes it is.
            self._kick(range(len(state)), 0.5)
            self._energy_kick(range(len(state)), 0.5)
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

    def update_levels(self, eta, max_level=20):
        """Set each parcel's step level from its own acceleration, measured now.

        D-0005 rule 1 asks for a single resolution parameter and a ladder built
        from it, and `eta` is that parameter: it scales every parcel's step at
        once, rather than a level picked by hand per parcel or per scenario. A
        parcel's own free-fall time across one cell is about `sqrt(length /
        |a|)`; its level is that time, scaled by `eta`, expressed as how many
        times the tick can be doubled and still fit -- floored, and clamped to
        `max_level` so a parcel feeling almost nothing does not claim an
        unbounded step. A parcel pulled harder gets a finer level and a parcel
        in open space gets a coarser one, decided here from the force the
        engine already holds, not read off a profile built for a different
        cloud (the same complaint `tune_parameter` answers for an accuracy
        parameter; this is its counterpart for a cost parameter).

        May only be called when `self.synchronized`: between boundaries, a
        slow parcel's stored acceleration is one or more of its own steps
        stale, and a level set from a stale force is not the measurement it
        claims to be. With `adaptive_eta` given to the constructor, the engine
        calls this itself, once before the run starts and again after every
        tick at which `self.synchronized` holds, so a scenario needs no
        explicit call.
        """
        if not self.synchronized:
            raise RuntimeError(
                "levels can only be set when every parcel is at a step boundary "
                "together (self.synchronized); a slow parcel's stored "
                "acceleration would otherwise be stale")
        if not eta > 0.0:
            raise ValueError("eta must be positive")
        length = self.state.cell_size
        levels = []
        for i in range(len(self.state)):
            a = math.sqrt(self._ax[i] ** 2 + self._ay[i] ** 2 + self._az[i] ** 2)
            if a <= 0.0:
                levels.append(max_level)
                continue
            step = eta * math.sqrt(length / a)
            if step <= self.tick_duration:
                levels.append(0)
            else:
                levels.append(min(max_level, int(math.log(step / self.tick_duration, 2.0))))
        self.state.level[:] = levels

    # -- the step ---------------------------------------------------------

    def _recompute(self, active=None):
        """Ask every plugin for its contribution and add them up.

        The engine adds; a plugin never sees another plugin's answer. Two laws
        that had to be composed by a plugin would not be two laws.

        With `active` given, only those parcels get a new acceleration. The rest
        **keep the one they had**, and that is deliberate rather than lazy: the
        stored value is the one that was used at that parcel's last kick, which
        is exactly what the ledger needs to undo the half-kick and read an
        on-time velocity.
        """
        n = len(self.state)
        rows = range(n) if active is None else active
        ax = [0.0] * n
        ay = [0.0] * n
        az = [0.0] * n
        energy_rate = [0.0] * n
        potentials = []
        for plugin in self.plugins:
            result = plugin.contribute(self.state, active)
            self.work += result.work
            self.visits += result.visits
            if result.acceleration is not None:
                px, py, pz = result.acceleration
                for i in rows:
                    ax[i] += px[i]
                    ay[i] += py[i]
                    az[i] += pz[i]
            if result.internal_energy_rate is not None:
                rate = result.internal_energy_rate
                for i in rows:
                    energy_rate[i] += rate[i]
            if result.potential_energy is not None:
                potentials.append(result.potential_energy)
        if active is None:
            self._ax, self._ay, self._az = ax, ay, az
            self._energy_rate = energy_rate
        else:
            for i in rows:
                self._ax[i], self._ay[i], self._az[i] = ax[i], ay[i], az[i]
                self._energy_rate[i] = energy_rate[i]
        if len(potentials) == len(self.plugins):
            self._potential = math.fsum(potentials)
        # Otherwise some plugin did not compute it, and the figure it had stands
        # until the ledger is read and asks for a full one.

    def step(self):
        """Advance one tick, by whichever integrator the run was opened with."""
        if self.integrator == "block":
            self._step_block()
        else:
            self._step_paired()
        if self.adaptive_eta is not None and self.synchronized:
            self.update_levels(self.adaptive_eta, self.adaptive_max_level)

    def _kick(self, rows, steps):
        """Add `steps` of each parcel's own step to its momentum."""
        state = self.state
        for i in rows:
            weight = steps * self.step_of(i) * state.mass[i]
            state.px[i] += self._ax[i] * weight
            state.py[i] += self._ay[i] * weight
            state.pz[i] += self._az[i] * weight

    def _energy_kick(self, rows, steps):
        """Add `steps` of each parcel's own step to its internal energy.

        The second kick [T-0009](../tasks/T-0009.md) asked for, alongside the
        one above: `internal_energy_rate` is a rate of the parcel's own total
        internal energy, not a specific (per-unit-mass) rate, so unlike `_kick`
        this carries no `mass[i]` factor -- the same distinction `potential_energy`
        already makes against `acceleration`.
        """
        state = self.state
        for i in rows:
            state.internal_energy[i] += self._energy_rate[i] * steps * self.step_of(i)

    def _drift(self, dt):
        state = self.state
        for i in range(len(state)):
            m = state.mass[i]
            x, y, z = state.position(i)
            state.set_position(i,
                               x + state.px[i] / m * dt,
                               y + state.py[i] / m * dt,
                               z + state.pz[i] / m * dt)

    def _step_block(self):
        """Drift every parcel, then kick the ones whose step boundary this is.

        Drifting everybody is what removes the inconsistency the paired
        integrator has: every position is at the same time whenever a force is
        evaluated. It is also cheap, three multiplications a parcel, while the
        force is the expensive part and is still computed only for the parcels
        taking a step.

        A parcel at level L is kicked every 2^L ticks with its own step and
        travels in a straight line in between, which is exactly what leapfrog
        prescribes for it. So each parcel is integrated by the same scheme as in
        a uniform run, and only the force it feels is a little out of date.

        Drift first and kick second, in that order, so that when the step returns
        the positions and the stored accelerations are both at the new time. The
        momenta are then half of each parcel's step ahead, as leapfrog's always
        are, and `read_ledger` takes that off exactly.
        """
        self._drift(self.tick_duration)
        self.tick += 1
        active = self.active_at(self.tick)
        if active:
            self._recompute(active)
            self._kick(active, 1.0)
            self._energy_kick(active, 1.0)

    def _step_paired(self):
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
            state.internal_energy[i] += self._energy_rate[i] * 0.5 * h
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
            state.internal_energy[i] += self._energy_rate[i] * 0.5 * h

        self.tick += 1

    def run(self, ticks):
        for _ in range(int(ticks)):
            self.step()
        return self

    # -- the ledger -------------------------------------------------------

    @property
    def synchronized(self):
        """Whether every parcel has just reached a step boundary together.

        The ledger of a block-stepped run is only meaningful here. Between
        boundaries a slow parcel's momentum sits at the middle of its own step
        and no correction brings it on time to better than the order of the
        scheme, so a reading taken then mixes the scheme's error into what is
        supposed to be a measurement of drift.
        """
        return self.tick % self.longest_step == 0

    def _full_potential(self):
        """The potential energy of the whole state, from a full evaluation.

        **This costs a complete force evaluation**, which is why a run does not
        read its ledger every tick. During a step the engine asks the plugins only
        about the parcels that are moving, and the whole state's potential is not
        part of that answer. The counters are charged for this, so the cost of
        measuring shows up in the measurement rather than hiding in it.
        """
        terms = []
        for plugin in self.plugins:
            result = plugin.contribute(self.state, None)
            self.work += result.work
            self.visits += result.visits
            if result.potential_energy is not None:
                terms.append(result.potential_energy)
        return math.fsum(terms)

    def read_ledger(self):
        """The ledger, with leapfrog's half-step offset removed.

        Under the block integrator a parcel's stored momentum is half of its own
        step ahead of its position, because that is what leapfrog does between
        kicks. Reading the ledger off it would report a kinetic energy wrong by a
        fixed amount, and that error would be mistaken for drift. The
        acceleration each parcel was last kicked with is still stored, so the
        offset comes off exactly rather than being estimated. Internal energy is
        staggered the same way, by the same kick structure (T-0009), and comes
        off the same way.
        """
        self._potential = self._full_potential()
        if self.integrator != "block":
            return Ledger.of(self.state, self._potential)
        state = self.state
        kept = (list(state.px), list(state.py), list(state.pz),
               list(state.internal_energy))
        try:
            self._kick(range(len(state)), -0.5)
            self._energy_kick(range(len(state)), -0.5)
            return Ledger.of(state, self._potential)
        finally:
            state.px, state.py, state.pz, state.internal_energy = kept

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

    #: The quantities a closed system actually conserves. The separate energy
    #: parts are **not** among them: kinetic energy rising as potential falls is
    #: the system doing what it does, and counting that as drift would report a
    #: collapsing cloud as a broken integrator. They stay in `drift()` as
    #: diagnostics and are kept out of the conservation test.
    CONSERVED = ("energy_total", "baryon_number", "charge", "lepton_number",
                 "momentum_x", "momentum_y", "momentum_z",
                 "angular_momentum_x", "angular_momentum_y", "angular_momentum_z")

    def worst_drift(self):
        """The largest drift among the quantities that are actually conserved."""
        drift = self.drift()
        part = max(self.CONSERVED, key=lambda k: abs(drift[k]))
        return part, drift[part]

    # -- checking an approximation against its own declared limit ---------

    def sample_error(self, sample_size=32, seed=0):
        """Check every approximating plugin against its own declared reference,
        on a random sample of parcels, at a cost the caller chooses rather than
        a full N^2 sweep.

        [D-0005](../decisions/D-0005.md) rule 1 requires every speed-up to name
        a parameter and a reference limit. This is how a run checks itself
        against that limit **while it runs**, rather than trusting a value
        chosen once, offline, on a differently-sized cloud -- which is what
        `analysis/tree_accuracy.py` necessarily does, since it has no run to
        measure. The reference is read from the plugin's own manifest
        (`approximation["reference"]`), so this works for any future
        approximating plugin and not only the tree.

        Cost: about `sample_size` times the number of parcels, for the direct
        summation that checks the sample, plus one ordinary call to the
        approximating plugin restricted to that sample (for the tree, one tree
        build and a walk for `sample_size` parcels, not for all of them). Both
        are charged to `self.work` and `self.visits`, because the cost of
        measuring belongs in the measurement.

        Returns a list of reports, one per plugin that declares an
        `approximation`, each a dict with `plugin`, `sample_size`, `rms` and
        `worst` (the largest single relative error) and `worst_parcel` (which
        parcel that was). Returns an empty list if no plugin approximates --
        there is then nothing this method can check.

        **This is what caught a real bug.** Built on 2026-12-06 to let a long
        run watch its own error, it disagreed with the engine's own full
        recompute on the first cloud it was tried against, which is what led to
        the fix recorded in T-0004: a group walk given part of a group was
        silently less accurate than the same group walk given all of it.
        """
        n = len(self.state)
        if n == 0 or sample_size <= 0:
            return []
        rng = random.Random(seed)
        sample = sorted(rng.sample(range(n), min(int(sample_size), n)))
        reports = []
        for plugin in self.plugins:
            approximation = plugin.manifest.get("approximation")
            if approximation is None or "acceleration" not in plugin.contributes:
                continue
            reference = contract.load(approximation["reference"])
            shared = set(reference.parameters) & set(plugin.parameters)
            reference.set_parameters({k: plugin.parameters[k] for k in shared})
            approx = plugin.contribute(self.state, sample)
            exact = reference.contribute(self.state, sample)
            self.work += approx.work + exact.work
            self.visits += approx.visits + exact.visits
            errors = []
            worst = 0.0
            worst_parcel = None
            for i in sample:
                ex = tuple(c[i] for c in exact.acceleration)
                ap = tuple(c[i] for c in approx.acceleration)
                size = math.sqrt(math.fsum(c * c for c in ex))
                diff = math.sqrt(math.fsum((a - b) ** 2 for a, b in zip(ap, ex)))
                relative = diff / size if size > 0.0 else diff
                errors.append(relative)
                if relative > worst:
                    worst, worst_parcel = relative, i
            rms = math.sqrt(math.fsum(e * e for e in errors) / len(errors))
            reports.append({"plugin": plugin.name, "sample_size": len(sample),
                            "rms": rms, "worst": worst, "worst_parcel": worst_parcel})
        return reports

    def tune_parameter(self, plugin_name, parameter, candidates, target_rms,
                       sample_size=32, seed=0):
        """Pick the cheapest candidate value of an approximation's own
        parameter that still holds a stated error, measured on this run's
        own state rather than read off a table built for a different cloud.

        This is what closes the loop `sample_error` opened: that method only
        *measures*; this one *acts* on the measurement. `candidates` is given
        by the caller in the order to try, cheapest first (for `gravity_tree`'s
        theta, that is widest first), because the engine does not know which
        direction of a plugin's own parameter is cheap -- only the plugin's
        manifest names the parameter, and the manifest does not order its
        values by cost.

        Every candidate is tried with `sample_error`, which is a sample and not
        a full sweep, so trying several candidates costs several samples, not
        several full evaluations. Only the chosen candidate gets a full
        recompute, once, at the end, so the engine's stored force reflects it
        before the next step uses it.

        Returns a dict with `parameter_value` (the one kept), `rms` (the
        sampled error it measured there), `met` (whether that is at or under
        `target_rms`), and `tried` (how many candidates were attempted). If no
        candidate meets the target, the last one tried -- the most accurate
        the caller offered -- is kept, and `met` is False: this is reported,
        never silently accepted as success.
        """
        if not candidates:
            raise ValueError("tune_parameter needs at least one candidate")
        plugin = next((p for p in self.plugins if p.name == plugin_name), None)
        if plugin is None:
            raise ValueError("no plugin named %r is loaded; loaded: %s"
                             % (plugin_name, ", ".join(p.name for p in self.plugins)))
        if plugin.manifest.get("approximation") is None:
            raise ValueError("plugin %r does not approximate, so it has no "
                             "parameter to tune against a reference" % plugin_name)
        if parameter not in plugin.parameters:
            raise ValueError("plugin %r has no parameter %r; it has %s"
                             % (plugin_name, parameter, ", ".join(plugin.parameters)))

        rms = None
        tried = 0
        for value in candidates:
            plugin.parameters[parameter] = value
            tried += 1
            reports = self.sample_error(sample_size, seed)
            report = next(r for r in reports if r["plugin"] == plugin_name)
            rms = report["rms"]
            if rms <= target_rms:
                break
        self._recompute()
        return {"parameter_value": plugin.parameters[parameter], "rms": rms,
                "met": rms <= target_rms, "tried": tried}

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
            "integrator              %s" % self.integrator,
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
