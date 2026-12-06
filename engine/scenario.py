"""Reading a scenario, and the guard that stops it from changing a law.

A scenario is initial conditions and nothing else. [D-0002](../decisions/D-0002.md)
is explicit: a scenario never changes a law. Two things here enforce that.

- A scenario names the plugins it runs on and may move a parameter the plugin
  **declares**. It cannot introduce a parameter, which `plugins.Plugin.set_parameters`
  refuses, and it cannot name a plugin version other than the one it loads.
- A scenario may not carry a key this module does not know. A typo that silently
  did nothing would be a scenario that does not do what it says.

**The file format is JSON, and that is a decision forced by the continuous
integration, not a preference.** [D-0004](../decisions/D-0004.md) names TOML for
the engine, and Python gained a TOML reader in 3.11. The tests run on 3.10 as
well and nothing is installed, so a TOML scenario could not be read there without
either a dependency or a parser written by hand. The reference implementation
therefore reads JSON, the engine's own format stays open, and T-0004 records the
question.
"""

import json
import math
import os
import random

from . import contract
from .state import State

#: Keys a scenario may carry. Anything else is an error.
KEYS = ("name", "description", "state_version", "cell_size", "tick_duration",
        "plugins", "parcels", "generate", "tune", "adaptive")

#: Keys one "tune" entry may carry. See `Scenario.tuning` and
#: `Engine.tune_parameter`.
TUNE_KEYS = ("plugin", "parameter", "candidates", "target_rms",
            "sample_size", "seed")

#: Keys one "adaptive" entry may carry. See `Scenario.adaptive` and
#: `Engine.update_levels`.
ADAPTIVE_KEYS = ("eta", "max_level")

#: Keys one parcel may carry.
PARCEL_KEYS = ("position", "velocity", "mass", "support", "level",
               "internal_energy", "radiation_energy", "composition", "provenance")


class ScenarioError(Exception):
    """A scenario is not a scenario."""


class Scenario:
    def __init__(self, data, name=None):
        unknown = set(data) - set(KEYS)
        if unknown:
            raise ScenarioError("the scenario carries %s, which no scenario may carry; "
                                "it may carry %s"
                                % (", ".join(sorted(unknown)), ", ".join(KEYS)))
        self.name = data.get("name") or name or "(unnamed)"
        self.description = data.get("description", "")
        self.state_version = int(data.get("state_version", 2))
        self.cell_size = float(data.get("cell_size", 1.0))
        self.tick_duration = float(data.get("tick_duration", 1.0))
        self._plugins = data.get("plugins") or []
        if not self._plugins:
            raise ScenarioError("scenario %s names no plugin, so it has no physics"
                                % self.name)
        self._parcels = data.get("parcels")
        self._generate = data.get("generate")
        if (self._parcels is None) == (self._generate is None):
            raise ScenarioError(
                "scenario %s must either list its parcels or say how to generate "
                "them, and not both" % self.name)
        self._tune = data.get("tune")
        if self._tune is not None:
            unknown = set(self._tune) - set(TUNE_KEYS)
            if unknown:
                raise ScenarioError(
                    "scenario %s's tune entry carries %s, which it may not; it "
                    "may carry %s"
                    % (self.name, ", ".join(sorted(unknown)), ", ".join(TUNE_KEYS)))
            for required in ("plugin", "parameter", "candidates", "target_rms"):
                if required not in self._tune:
                    raise ScenarioError(
                        "scenario %s's tune entry has no %r" % (self.name, required))
        self._adaptive = data.get("adaptive")
        if self._adaptive is not None:
            unknown = set(self._adaptive) - set(ADAPTIVE_KEYS)
            if unknown:
                raise ScenarioError(
                    "scenario %s's adaptive entry carries %s, which it may not; "
                    "it may carry %s"
                    % (self.name, ", ".join(sorted(unknown)), ", ".join(ADAPTIVE_KEYS)))
            if "eta" not in self._adaptive:
                raise ScenarioError("scenario %s's adaptive entry has no 'eta'"
                                    % self.name)

    # -- building what it describes ---------------------------------------

    def state(self):
        state = State(self.cell_size)
        if state.version != self.state_version:
            raise ScenarioError(
                "scenario %s is written for version %s of the state description and "
                "this is version %s" % (self.name, self.state_version, state.version))
        if self._parcels is not None:
            for k, parcel in enumerate(self._parcels):
                unknown = set(parcel) - set(PARCEL_KEYS)
                if unknown:
                    raise ScenarioError("parcel %d carries %s, which a parcel may not"
                                        % (k, ", ".join(sorted(unknown))))
                state.add(position=parcel["position"],
                          velocity=parcel.get("velocity", (0.0, 0.0, 0.0)),
                          mass=parcel["mass"],
                          support=parcel.get("support", 0.0),
                          level=parcel.get("level", 0),
                          internal_energy=parcel.get("internal_energy", 0.0),
                          radiation_energy=parcel.get("radiation_energy", 0.0),
                          composition=[tuple(e) for e in parcel.get("composition", ())],
                          provenance=parcel.get("provenance", (0.0, 0.0)))
        else:
            generate(state, self._generate)
        return state

    def load_plugins(self):
        out = []
        for entry in self._plugins:
            unknown = set(entry) - {"module", "parameters", "version"}
            if unknown:
                raise ScenarioError("a plugin entry carries %s, which it may not"
                                    % ", ".join(sorted(unknown)))
            plugin = contract.load(entry["module"], entry.get("parameters"))
            wanted = entry.get("version")
            if wanted is not None and str(wanted) != plugin.version:
                raise ScenarioError(
                    "scenario %s asks for version %s of plugin %s and version %s is "
                    "installed. A scenario does not choose a law's version silently."
                    % (self.name, wanted, plugin.name, plugin.version))
            out.append(plugin)
        return out

    def tuning(self):
        """The `tune` entry, if the scenario has one, else None.

        Applying it is `Engine.tune_parameter(**scenario.tuning())`, done once
        after the engine is built and before it is run -- a scenario tunes an
        approximation to the state it describes, not to time, so there is
        nothing to re-tune mid-run that this method is responsible for.
        """
        if self._tune is None:
            return None
        return {
            "plugin_name": self._tune["plugin"],
            "parameter": self._tune["parameter"],
            "candidates": list(self._tune["candidates"]),
            "target_rms": float(self._tune["target_rms"]),
            "sample_size": int(self._tune.get("sample_size", 32)),
            "seed": int(self._tune.get("seed", 0)),
        }

    def adaptive(self):
        """The `adaptive` entry, if the scenario has one, else None.

        Passed as `Engine(..., **scenario.adaptive())` (merged with the
        other constructor arguments) to have the engine set its own step
        levels throughout the run. A scenario with no such entry keeps the
        levels it was given, fixed for the run, as before.
        """
        if self._adaptive is None:
            return None
        out = {"adaptive_eta": float(self._adaptive["eta"])}
        if "max_level" in self._adaptive:
            out["adaptive_max_level"] = int(self._adaptive["max_level"])
        return out


def read(path):
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Scenario(data, name=os.path.splitext(os.path.basename(path))[0])


# ---------------------------------------------------------------------------
# Generators. Every one takes an explicit seed, which the analysis guide
# requires of any computation with a random element: without it a run cannot be
# repeated, and a result that cannot be repeated is not a result.
# ---------------------------------------------------------------------------

def generate(state, spec):
    kind = spec.get("kind")
    if kind not in GENERATORS:
        raise ScenarioError("no generator named %r; there is %s"
                            % (kind, ", ".join(sorted(GENERATORS))))
    if "seed" not in spec:
        raise ScenarioError(
            "generator %r has no seed. Every random computation takes an explicit "
            "seed (the analysis guide)." % kind)
    return GENERATORS[kind](state, spec)


def _plummer(state, spec):
    """A Plummer sphere: a simple bound cloud with a known density profile.

    Used because it is a standard test of a gravity solver whose answer is known
    in the aggregate, not because anything in the formulation says the primordial
    field looked like this. It is a test object.

    Sampled by the usual method: the radius from the inverted mass profile, the
    direction uniform on the sphere, and the speed by rejection from Plummer's
    distribution function, in units where G, the total mass and the scale radius
    are one.
    """
    count = int(spec.get("count", 1000))
    total_mass = float(spec.get("total_mass", 1.0))
    scale = float(spec.get("scale", 1.0))
    level = int(spec.get("level", 0))
    # With `max_level` given, a parcel's step level is set from where it sits:
    # the centre is dense and gets the finest step, the outskirts are thin and
    # get coarser ones. The grading follows the local dynamical time, which goes
    # as one over the square root of the density, so a parcel at radius r in a
    # Plummer sphere can take a step about (1 + r^2)^{3/4} times longer than one
    # at the centre. That is the whole case for stepping parcels separately, and
    # it is written here rather than chosen by hand so the scenario cannot be
    # tuned to flatter the result.
    max_level = int(spec.get("max_level", 0))
    rng = random.Random(int(spec["seed"]))
    each = total_mass / count

    for i in range(count):
        # Radius, from the enclosed-mass profile inverted.
        x = rng.random()
        while x <= 0.0 or x >= 1.0:
            x = rng.random()
        r = scale / math.sqrt(x ** (-2.0 / 3.0) - 1.0)
        px, py, pz = _on_sphere(rng, r)

        # Speed, by rejection against q^2 (1 - q^2)^{7/2}.
        while True:
            q = rng.random()
            g = rng.random() * 0.1
            if g < q * q * (1.0 - q * q) ** 3.5:
                break
        escape = math.sqrt(2.0) * (1.0 + (r / scale) ** 2) ** -0.25
        speed = q * escape * math.sqrt(total_mass / scale)
        vx, vy, vz = _on_sphere(rng, speed)

        if max_level > 0:
            # (1 + (r/a)^2)^{3/4} is the ratio of the local dynamical time to the
            # central one; its base-two logarithm, floored, is the level.
            ratio = (1.0 + (r / scale) ** 2) ** 0.75
            parcel_level = min(max_level, int(math.log(ratio, 2.0)))
        else:
            parcel_level = level
        state.add(position=(px, py, pz), velocity=(vx, vy, vz), mass=each,
                  level=parcel_level,
                  # Hydrogen, helium and electrons: three entries, not 44. This is
                  # what D-0005 rule 5 is for, and the figure the engine prints
                  # comes out of it.
                  composition=((0, 0.75), (1, 0.25), (2, 5.4e-4)))
    return state


def _on_sphere(rng, radius):
    """A uniform direction, scaled. Uniform in the cosine, not in the angle."""
    cos_theta = 2.0 * rng.random() - 1.0
    sin_theta = math.sqrt(max(0.0, 1.0 - cos_theta * cos_theta))
    phi = 2.0 * math.pi * rng.random()
    return (radius * sin_theta * math.cos(phi),
            radius * sin_theta * math.sin(phi),
            radius * cos_theta)


def _cold_sphere(state, spec):
    """A cold, uniform-density sphere at rest: the simplest cloud with no
    scale of its own, used to ask whether a model with no pressure invents a
    fragmentation scale anyway (I-0002, Q-0002). Unlike `_plummer`, nothing
    here is drawn from a profile already in equilibrium: every parcel starts
    at rest, so the only thing to watch is what gravity alone does to a cloud
    that begins with no structure beyond sampling noise.

    `support` is set from the mean interparticle spacing at this count and
    radius, `radius * (1/count)**(1/3)`, and is the only softening the cloud
    carries: a run on this generator therefore has no scale that is not
    derived from `count` and `radius` themselves.
    """
    count = int(spec.get("count", 1000))
    total_mass = float(spec.get("total_mass", 1.0))
    radius = float(spec.get("radius", 1.0))
    rng = random.Random(int(spec["seed"]))
    each = total_mass / count
    support = radius * (1.0 / count) ** (1.0 / 3.0)
    for _ in range(count):
        while True:
            x = rng.uniform(-radius, radius)
            y = rng.uniform(-radius, radius)
            z = rng.uniform(-radius, radius)
            if x * x + y * y + z * z <= radius * radius:
                break
        state.add(position=(x, y, z), velocity=(0.0, 0.0, 0.0), mass=each,
                  support=support)
    return state


GENERATORS = {"plummer": _plummer, "cold_sphere": _cold_sphere}
