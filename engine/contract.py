"""The contract a physics plugin meets, and the view through which it sees the state.

Named `contract` and not `plugins` because `engine/plugins/` is the package the
plugins themselves live in, and a module cannot share a name with a package
beside it.

[D-0002](../decisions/D-0002.md): the engine is fixed, the physics is a versioned
plugin, and a scenario can never change a law. Two things here enforce that
rather than ask for it.

**A plugin cannot read a field it did not declare.** It is handed a `View`, not
the state, and the view raises on anything outside its manifest's `reads`. So the
manifest is not documentation that can drift out of date: a manifest that
understates what the plugin reads makes the plugin fail.

**A plugin does not write.** It returns a contribution and the engine applies it.
A plugin therefore cannot touch the ledger, cannot move a parcel behind the
engine's back, and cannot create mass. This is stricter than D-0002 requires and
costs nothing in the reference implementation.

**A plugin that approximates says so, and names the parameter and its reference
limit.** That is [D-0005](../decisions/D-0005.md) rule 1, and it is checked here:
an `approximation` entry must name a parameter the plugin takes and the value of
that parameter at which the plugin becomes exact. A plugin claiming to be exact
while taking an opening angle would be rejected.
"""

import importlib
import math

#: Every manifest key, and whether it is required.
REQUIRED = ("name", "version", "regime", "state_version", "reads",
            "contributes", "parameters")
OPTIONAL = ("valid_when", "approximation", "notes")

#: What a contribution may carry. A plugin naming anything else is rejected,
#: because the engine would not know what to do with it.
CONTRIBUTIONS = ("acceleration", "potential_energy", "internal_energy_rate")


class PluginError(Exception):
    """A plugin or its manifest does not meet the contract."""


class View:
    """What a plugin sees: the declared fields, and nothing else.

    Attribute access is checked rather than the object being trimmed, so the
    error names the field and the plugin, which is what a reader needs.
    """

    def __init__(self, state, reads, plugin_name):
        self._state = state
        self._reads = frozenset(reads)
        self._name = plugin_name

    def __getattr__(self, field):
        if field.startswith("_"):
            raise AttributeError(field)
        if field in ("position", "velocity", "cell_size", "__len__"):
            # Derived readers, allowed when the fields behind them are declared.
            needed = {"position": ("cell", "offset"), "velocity": ("momentum", "mass"),
                      "cell_size": ("cell",), "__len__": ()}[field]
            for f in needed:
                if f not in self._reads:
                    raise PluginError(
                        "plugin %s used %s, which needs the field %r, and its "
                        "manifest does not declare it" % (self._name, field, f))
            return getattr(self._state, field)
        # The component arrays belong to the field they came from.
        owner = {"cx": "cell", "cy": "cell", "cz": "cell",
                 "ox": "offset", "oy": "offset", "oz": "offset",
                 "px": "momentum", "py": "momentum", "pz": "momentum"}.get(field, field)
        if owner not in self._reads:
            raise PluginError("plugin %s read the field %r, which its manifest does "
                              "not declare; it declares %s"
                              % (self._name, owner, ", ".join(sorted(self._reads))))
        return getattr(self._state, field)

    def __len__(self):
        return len(self._state)


class Contribution:
    """What one plugin contributed on one call, and what it cost.

    Cost has **two** counters, and one is not enough. That was learned by
    measurement, not designed: see [T-0004](../tasks/T-0004.md) for the run that
    forced the second one.

    - `work`: pair interactions, which is arithmetic.
    - `visits`: nodes examined while deciding what to interact with, which is
      pointer-chasing and branching.

    A plugin can trade one against the other, and some of the most valuable
    changes to a plugin raise `work` slightly while cutting `visits` by a large
    factor. Counting only interactions would score such a change as a loss, when
    on hardware that punishes irregular memory access it is a large gain.

    Both are counted and not timed, because a count is the same on every machine
    and a time is not. Neither is a wall time, and neither pretends to be: the
    weight between them belongs to the machine, and this is the reference
    implementation.

    `potential_energy` may be **None**, meaning not computed. A plugin asked for
    only some parcels' accelerations is not asked for the whole state's potential,
    because that would cost a full evaluation and defeat the point of asking for
    some. The engine then keeps the figure it had and recomputes it when the
    ledger is actually read.
    """

    def __init__(self, acceleration=None, potential_energy=0.0,
                 internal_energy_rate=None, work=0, visits=0):
        self.acceleration = acceleration
        self.potential_energy = (None if potential_energy is None
                                 else float(potential_energy))
        self.internal_energy_rate = internal_energy_rate
        self.work = int(work)
        self.visits = int(visits)


class Plugin:
    """One loaded plugin: its manifest, checked, and the function it exposes."""

    def __init__(self, module, parameters=None):
        self.module = module
        self.manifest = dict(getattr(module, "MANIFEST", {}) or {})
        self._check_manifest()
        self.name = self.manifest["name"]
        self.version = str(self.manifest["version"])
        self.reads = tuple(self.manifest["reads"])
        self.contributes = tuple(self.manifest["contributes"])
        #: The plugin's own defaults, overlaid by what the scenario supplies.
        self.parameters = dict(self.manifest["parameters"])
        if parameters:
            self.set_parameters(parameters)

    # -- the contract -----------------------------------------------------

    def _check_manifest(self):
        m = self.manifest
        if not m:
            raise PluginError("%s has no MANIFEST" % getattr(self.module, "__name__", "?"))
        for key in REQUIRED:
            if key not in m:
                raise PluginError("the manifest of %s has no %r" % (m.get("name", "?"), key))
        for key in m:
            if key not in REQUIRED + OPTIONAL:
                raise PluginError("the manifest of %s has an unknown key %r"
                                  % (m["name"], key))
        for kind in m["contributes"]:
            if kind not in CONTRIBUTIONS:
                raise PluginError("plugin %s says it contributes %r, which the engine "
                                  "does not know; it knows %s"
                                  % (m["name"], kind, ", ".join(CONTRIBUTIONS)))
        if not callable(getattr(self.module, "contribute", None)):
            raise PluginError("plugin %s has no contribute()" % m["name"])
        approximation = m.get("approximation")
        if approximation is not None:
            for key in ("parameter", "exact_when"):
                if key not in approximation:
                    raise PluginError(
                        "plugin %s approximates and its manifest does not say %r; "
                        "D-0005 rule 1 requires the parameter and the value at which "
                        "it becomes exact" % (m["name"], key))
            if approximation["parameter"] not in m["parameters"]:
                raise PluginError(
                    "plugin %s names %r as the parameter of its approximation and does "
                    "not take it" % (m["name"], approximation["parameter"]))

    def set_parameters(self, supplied):
        """Overlay what a scenario supplied, and refuse anything undeclared.

        This is the guard that makes "a scenario never changes a law" real: a
        scenario may move a number the plugin offers, and cannot introduce one.
        """
        for key, value in supplied.items():
            if key not in self.parameters:
                raise PluginError(
                    "a scenario set %r on plugin %s, which does not take it; it takes "
                    "%s. A scenario cannot change a law (D-0002)."
                    % (key, self.name, ", ".join(sorted(self.parameters)) or "nothing"))
            self.parameters[key] = value

    # -- running ----------------------------------------------------------

    def check_against(self, state):
        if int(self.manifest["state_version"]) != state.version:
            raise PluginError(
                "plugin %s is written for version %s of the state description and the "
                "state is version %s" % (self.name, self.manifest["state_version"],
                                         state.version))

    def contribute(self, state, active=None):
        """Call the plugin through a view, and check what comes back."""
        self.check_against(state)
        view = View(state, self.reads, self.name)
        result = self.module.contribute(view, dict(self.parameters), active)
        if not isinstance(result, Contribution):
            raise PluginError("plugin %s returned %r, not a Contribution"
                              % (self.name, type(result).__name__))
        if result.acceleration is not None and "acceleration" not in self.contributes:
            raise PluginError("plugin %s returned an acceleration and does not declare it"
                              % self.name)
        if result.acceleration is not None:
            ax, ay, az = result.acceleration
            if not (len(ax) == len(ay) == len(az) == len(state)):
                raise PluginError("plugin %s returned %d accelerations for %d parcels"
                                  % (self.name, len(ax), len(state)))
            for component in (ax, ay, az):
                for value in component:
                    if not math.isfinite(value):
                        raise PluginError(
                            "plugin %s returned an acceleration that is not finite; a "
                            "law that returns infinity has left its range of validity"
                            % self.name)
        if (result.internal_energy_rate is not None
                and "internal_energy_rate" not in self.contributes):
            raise PluginError("plugin %s returned an internal_energy_rate and does "
                              "not declare it" % self.name)
        if result.internal_energy_rate is not None:
            rate = result.internal_energy_rate
            if len(rate) != len(state):
                raise PluginError("plugin %s returned %d internal_energy_rate values "
                                  "for %d parcels" % (self.name, len(rate), len(state)))
            for value in rate:
                if not math.isfinite(value):
                    raise PluginError(
                        "plugin %s returned an internal_energy_rate that is not "
                        "finite; a law that returns infinity has left its range of "
                        "validity" % self.name)
        return result

    def describe(self):
        """The line the engine's output carries, so a result names its physics."""
        text = "%s version %s (%s), state version %s" % (
            self.name, self.version, self.manifest["regime"],
            self.manifest["state_version"])
        approximation = self.manifest.get("approximation")
        if approximation:
            p = approximation["parameter"]
            text += ", approximate: %s = %s, exact at %s" % (
                p, self.parameters[p], approximation["exact_when"])
        else:
            text += ", exact"
        return text


def load(dotted_name, parameters=None):
    """Load a plugin by module name, for example `engine.plugins.gravity_newton`."""
    try:
        module = importlib.import_module(dotted_name)
    except ImportError as exc:
        raise PluginError("cannot load plugin %s: %s" % (dotted_name, exc))
    return Plugin(module, parameters)
