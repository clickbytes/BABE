"""T-0012: does a cloud settle when heat can leave? [`cooling_relax`](../engine/plugins/cooling_relax.py).

I-0009 found that the adiabatic cloud oscillates in size and does not settle.
This runs the same cloud (N=300, M=10, M/M_J=5.299) with `cooling_relax`
added, and reports the RMS radius and the centre count at several stop times,
against the same run without cooling. A model cooling law, not a physical one:
the result says what happens when heat leaves at some rate.

Reading (seed 20261206, one seed, N=300, tick 0.005 t_ff, stops 4 and 8 t_ff).
The densest core (parcels within 0.15 of the most crowded parcel; energy =
kinetic in its own centre-of-mass frame + internal + its own softened
potential, E < 0 bound):

- without cooling: 25 and 10 parcels, E = +3.6 and +1.3, unbound, no clump
  counted at either time;
- with cooling (tau = 0.5 and 0.1 t_ff): 83 to 90 parcels, 2.8 to 3.0 of the
  10 units of mass, E = -21 to -30, bound, at both times, and the clump count
  is 1 to 3.

So heat leaving does give a bound core that persists to 8 t_ff, where the
adiabatic cloud has none. The RMS radius still grows (1.1 to 2.1), because
the rest of the cloud is ejected or expands; it is not a measure of the core.
Limits: one seed, a model cooling law with an arbitrary floor, a core defined
by a fixed radius of 0.15, and no check yet at other N or seeds.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from analysis import collapse_adiabatic_rebound as car          # noqa: E402
from analysis.collapse_centres import (                          # noqa: E402
    free_fall_time, count_centres, MIN_COUNT, MIN_FRACTION, DENSITY_FACTOR,
    LINK_FACTOR,
)
from engine import Engine                                         # noqa: E402
from engine.scenario import Scenario                              # noqa: E402

SEED = 20261206
MASS = 10.0
COUNT = 300
STOPS = (4.0, 8.0)
#: Cooling time as a fraction of the free-fall time, and the floor as a
#: fraction of the starting specific energy. The tick is 0.005 t_ff, so
#: tau >= tick holds for both.
TAU_FRACTIONS = (0.5, 0.1)
FLOOR_FRACTION = 0.05


CORE_RADIUS = 0.15


def densest_core(engine, g, softening, radius=CORE_RADIUS):
    """The parcels within `radius` of the parcel with the most neighbours there,
    and whether that group is bound: kinetic energy in its own centre-of-mass
    frame, plus its internal energy, plus its own softened potential energy.
    Returns (members, mass, energy); energy < 0 means bound."""
    st = engine.state
    n = len(st)
    pos = [st.position(i) for i in range(n)]
    best, best_group = -1, []
    for i in range(n):
        group = [j for j in range(n) if math.dist(pos[i], pos[j]) <= radius]
        if len(group) > best:
            best, best_group = len(group), group
    m = [st.mass[j] for j in best_group]
    mt = math.fsum(m)
    vel = [st.velocity(j) for j in best_group]
    vc = [math.fsum(m[k] * vel[k][c] for k in range(len(m))) / mt for c in range(3)]
    kin = math.fsum(0.5 * m[k] * sum((vel[k][c] - vc[c]) ** 2 for c in range(3))
                    for k in range(len(m)))
    therm = math.fsum(st.internal_energy[j] for j in best_group)
    pot = 0.0
    for a in range(len(best_group)):
        for b in range(a + 1, len(best_group)):
            d = math.dist(pos[best_group[a]], pos[best_group[b]])
            pot -= g * m[a] * m[b] / math.sqrt(d * d + softening * softening)
    return len(best_group), mt, kin + therm + pot


def run(stop_t_ff, tau_fraction=None, seed=SEED, count=COUNT, mass=MASS):
    radius, g, gamma = car.RADIUS, car.G, car.GAMMA
    t_ff = free_fall_time(radius, mass, g)
    tick = car.TICK_FRACTION_OF_T_FF * t_ff
    ticks = max(1, int(round(stop_t_ff / car.TICK_FRACTION_OF_T_FF)))
    u0 = car.specific_internal_energy0(car.SOUND_SPEED, gamma)
    plugins = [
        {"module": "engine.plugins.gravity_newton",
         "parameters": {"G": g, "softening": car.SOFTENING}},
        {"module": "engine.plugins.pressure_adiabatic", "parameters": {"gamma": gamma}},
    ]
    if tau_fraction is not None:
        plugins.append({"module": "engine.plugins.cooling_relax",
                        "parameters": {"tau": tau_fraction * t_ff,
                                       "u_floor": FLOOR_FRACTION * u0}})
    scenario = Scenario({
        "name": "cool_%d" % int(stop_t_ff * 1000), "cell_size": radius * 0.25,
        "tick_duration": tick, "plugins": plugins,
        "generate": {"kind": "cold_sphere", "count": count, "radius": radius,
                     "total_mass": mass, "seed": seed},
    })
    state = scenario.state()
    for i in range(len(state)):
        state.internal_energy[i] = state.mass[i] * u0
    engine = Engine(state, scenario.load_plugins(), scenario.tick_duration, scenario.name)
    engine.run(ticks)
    drift = engine.drift()
    positions = [engine.state.position(i) for i in range(count)]
    density0 = mass / ((4.0 / 3.0) * math.pi * radius ** 3)
    spacing = radius * (1.0 / count) ** (1.0 / 3.0)
    centres = count_centres(positions, list(engine.state.mass), density0,
                            LINK_FACTOR * spacing,
                            min_count=max(MIN_COUNT, int(count * MIN_FRACTION)),
                            density_factor=DENSITY_FACTOR)
    # The mass-weighted mean specific internal energy, as a fraction of the start.
    thermal = math.fsum(engine.state.internal_energy) / math.fsum(engine.state.mass) / u0
    core = densest_core(engine, car.G, car.SOFTENING)
    return {"core": core, "radius": car.cloud_radius(engine), "centres": centres, "thermal": thermal,
            "momentum_drift": max(abs(drift["momentum_x"]), abs(drift["momentum_y"]),
                                  abs(drift["momentum_z"]))}


def report(stream=sys.stdout):
    w = stream.write
    w("T-0012: cooled adiabatic collapse, N=%d, M=%.1f (M/M_J=5.299), seed %d\n"
      % (COUNT, MASS, SEED))
    w("floor = %.2f of the start specific energy; tau as a fraction of t_ff\n\n" % FLOOR_FRACTION)
    w("  %6s %10s %9s %8s %9s %6s %8s %10s\n" % ("t_ff", "tau/t_ff", "radius", "centres", "u/u0", "core", "mass", "E_core"))
    for stop in STOPS:
        for tau in (None,) + TAU_FRACTIONS:
            r = run(stop, tau)
            members, cmass, cenergy = r["core"]
            w("  %6.2f %10s %9.4f %8d %9.3f %6d %8.3f %10.3f\n"
              % (stop, "none" if tau is None else "%.2f" % tau, r["radius"],
                 r["centres"], r["thermal"], members, cmass, cenergy))
            stream.flush()


def self_test():
    r = run(0.2, 0.5, count=40, mass=1.0)
    assert r["radius"] > 0 and r["thermal"] < 1.0 + 1e-9, r
    assert r["momentum_drift"] <= 1e-7, r
    print("every check passed")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        report()
