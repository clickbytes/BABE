"""A model cooling law: relaxation of each parcel's internal energy to a floor. [T-0012](../../tasks/T-0012.md).

[I-0009](../../iterations/I-0009.md) found that [`pressure_adiabatic`](pressure_adiabatic.py)
removes the isothermal law's runaway rebound but leaves a cloud that oscillates
for good, because nothing carries the heat away. This plugin is that something,
in the simplest form that is still testable: each parcel's specific internal
energy `u` relaxes toward a floor `u_floor` over a cooling time `tau`,

    du/dt = -(u - u_floor) / tau        (specific; the contribution is mass * du/dt)

so the analytic solution at fixed conditions is `u(t) = u_floor + (u0 - u_floor)
* exp(-t / tau)`, which the tests compare against.

**This is a model, not a physical cooling curve.** There is no sourced rate, no
dependence on density or composition, and the floor stands in for whatever
heat bath or equilibrium temperature a real law would have. A constant `tau`
means dense and dilute gas cool at the same rate, which is not how real gas
behaves. A result reached with this law says what happens when heat can leave
at *some* rate, not what happens in the early Universe; a real cooling law
needs a source record first.

**The cooling term alone never crosses the floor, if the step is short enough; the parcel's energy can still fall below it.** `pressure_adiabatic` removes energy from an expanding parcel, and this plugin does not put it back: in the cooled collapse run ([`analysis/collapse_cooled.py`](../../analysis/collapse_cooled.py)) the mean specific energy reaches 0.012 of its start against a floor of 0.05. The floor stops this plugin's cooling, not the pressure law's. For the plugin's own term: Explicit
integration of the rate above gives `u_new = u - (dt / tau) * (u - u_floor)`,
which stays at or above `u_floor` exactly when `dt <= tau`. That condition is
this plugin's `valid_when`; the plugin cannot enforce it, because it does not
see the step.

The plugin contributes no acceleration, so it composes with a pressure law
without changing the force it computes. Momentum is untouched.
"""

from ..contract import Contribution


MANIFEST = {
    "name": "cooling_relax",
    "version": "1",
    "regime": "thermal",
    "state_version": 2,
    "reads": ("mass", "internal_energy"),
    "contributes": ("internal_energy_rate",),
    "parameters": {
        # Cooling time, in model time units.
        "tau": 1.0,
        # Specific internal energy below which a parcel does not cool.
        "u_floor": 0.0,
    },
    "valid_when": (
        "tau > 0, u_floor >= 0, and the engine's step is at most tau: explicit "
        "integration of the relaxation overshoots the floor otherwise. A model "
        "law with a constant tau, not a physical cooling curve."
    ),
}


def contribute(view, parameters, active=None):
    tau = float(parameters["tau"])
    u_floor = float(parameters["u_floor"])
    if not tau > 0.0:
        raise ValueError("tau must be positive")
    if u_floor < 0.0:
        raise ValueError("u_floor must not be negative")

    n = len(view)
    mass = view.mass
    internal_energy = view.internal_energy
    rate = [0.0] * n
    for i in (range(n) if active is None else active):
        if mass[i] <= 0.0:
            continue
        excess = internal_energy[i] / mass[i] - u_floor
        if excess > 0.0:
            rate[i] = -mass[i] * excess / tau
    return Contribution(acceleration=None, potential_energy=None,
                        internal_energy_rate=rate, work=0, visits=0)
