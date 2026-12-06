"""Adiabatic gas pressure, by smoothed-particle hydrodynamics. [T-0011](../../tasks/T-0011.md).

[`pressure_sph`](pressure_sph.py) is isothermal by construction: one sound speed,
held fixed by assumption, with no exchange between the mechanical energy the
ledger tracks and any internal-energy bookkeeping. [T-0010](../../tasks/T-0010.md)
found the concrete cost of that choice: a super-Jeans cloud collapsing under it
alone has nothing to radiate compressional work away as heat, so it overshoots
and rebounds past its own original size rather than settling. This plugin is
the other regime `pressure_sph`'s own docstring named as "now buildable" once
[T-0009](../../tasks/T-0009.md) gave the engine a second kick for
`internal_energy_rate`: an ideal gas with its own equation of state, where
pressure follows from each parcel's own `internal_energy`, not from a number
fixed in the scenario file.

**The equation of state is the standard ideal-gas polytrope**, `P = (gamma -
1) * rho * u`, with `u` the specific (per unit mass) internal energy and
`gamma` the adiabatic index, taken as a parameter rather than derived (a
monatomic gas is 5/3, a diatomic one 7/5; this plugin does not choose one for
the model, a scenario does). `gamma = 1` is excluded: at `gamma = 1` the
energy-dependent term vanishes from the equation of state entirely and the gas
is no longer adiabatic in any sense this plugin's own force law can express --
that is what `pressure_sph` is for, and this plugin's own `valid_when` says so.

**Both contributions come from the one, standard SPH pair sum** (Monaghan
1992; Price 2012's review, section 2.4, gives the same two equations). The
acceleration is exactly `pressure_sph`'s own form, `a_i = -sum_j m_j (P_i /
rho_i^2 + P_j / rho_j^2) grad_i W_ij`, with the only change being that `P_i`
now comes from this parcel's own, possibly time-varying, internal energy
rather than one fixed global number. The energy equation is its standard,
energy-conserving partner, `du_i/dt = (P_i / rho_i^2) * sum_j m_j (v_i - v_j)
. grad_i W_ij` (a specific rate; the contribution returned is the total rate,
`mass_i * du_i/dt`, because `state.internal_energy` holds each parcel's total
internal energy, the same convention `state.px` already holds for momentum
rather than velocity). The two equations share the same `grad_i W_ij` and the
same `P_i/rho_i^2` + `P_j/rho_j^2` structure precisely so that the mechanical
work the acceleration does on the kinetic energy and the heating the energy
equation gives to the internal energy are exact opposites: this is what makes
the pair conservative, not an extra correction term.

**Density, the kernel and the smoothing length are exactly `pressure_sph`'s
own**: the standard cubic spline (M4), `support` as the smoothing length, a
pair's shared length `0.5 * (support_i + support_j)`, direct O(N^2) pairs. No
`approximation` key, for the same reason neither sibling plugin has one.
"""

import math

from ..contract import Contribution
from .pressure_sph import kernel, kernel_dwdr  # noqa: F401 (kernel re-exported for tests)


MANIFEST = {
    "name": "pressure_adiabatic",
    "version": "1",
    "regime": "thermal",
    "state_version": 2,
    "reads": ("cell", "offset", "momentum", "mass", "support", "internal_energy"),
    "contributes": ("acceleration", "internal_energy_rate"),
    "parameters": {
        # The adiabatic index. 5/3 (monatomic) is the usual default; a
        # scenario sets it, this plugin does not choose one for the model.
        "gamma": 5.0 / 3.0,
    },
    "valid_when": (
        "gamma > 1. At gamma = 1 the equation of state's energy-dependent term "
        "vanishes and this plugin's force law no longer expresses an adiabatic "
        "gas at all -- use pressure_sph for an isothermal one instead. Internal "
        "energy must already be seeded (by the scenario's generator) with "
        "whatever initial thermal state the problem calls for; this plugin "
        "evolves it and does not set it."
    ),
}


def _density_and_pressure(positions, mass, support, internal_energy, gamma, n):
    density = [0.0] * n
    for i in range(n):
        xi, yi, zi = positions[i]
        hi = support[i]
        terms = []
        for j in range(n):
            xj, yj, zj = positions[j]
            r = math.sqrt((xj - xi) ** 2 + (yj - yi) ** 2 + (zj - zi) ** 2)
            hij = 0.5 * (hi + support[j])
            terms.append(mass[j] * kernel(r, hij))
        density[i] = math.fsum(terms)

    pressure = [0.0] * n
    for i in range(n):
        if density[i] > 0.0 and mass[i] > 0.0:
            specific_u = internal_energy[i] / mass[i]
            pressure[i] = (gamma - 1.0) * density[i] * specific_u
    return density, pressure


def contribute(view, parameters, active=None):
    n = len(view)
    gamma = float(parameters["gamma"])
    if not gamma > 1.0:
        raise ValueError("gamma must be greater than 1 for this plugin's equation "
                         "of state; pressure_sph is the isothermal (gamma = 1) case")

    positions = [view.position(i) for i in range(n)]
    velocities = [view.velocity(i) for i in range(n)]
    mass = view.mass
    support = view.support
    internal_energy = view.internal_energy

    # Density and pressure are needed for every parcel, active or not: an
    # active parcel's force and heating depend on its neighbours' values too.
    density, pressure = _density_and_pressure(positions, mass, support,
                                              internal_energy, gamma, n)
    # P_i / rho_i^2, the one term both equations below share.
    term = [pressure[i] / density[i] ** 2 if density[i] > 0.0 else 0.0
           for i in range(n)]

    ax = [0.0] * n
    ay = [0.0] * n
    az = [0.0] * n
    energy_rate = [0.0] * n
    work = 0
    wanted = range(n) if active is None else active
    for i in wanted:
        xi, yi, zi = positions[i]
        vxi, vyi, vzi = velocities[i]
        hi = support[i]
        sx = sy = sz = 0.0
        du = 0.0
        for j in range(n):
            if j == i:
                continue
            xj, yj, zj = positions[j]
            dx, dy, dz = xi - xj, yi - yj, zi - zj
            r = math.sqrt(dx * dx + dy * dy + dz * dz)
            if r == 0.0:
                continue
            hij = 0.5 * (hi + support[j])
            dwdr = kernel_dwdr(r, hij)
            if dwdr == 0.0:
                continue
            # Acceleration: identical in form to pressure_sph's own.
            coef = -mass[j] * (term[i] + term[j]) * dwdr / r
            sx += coef * dx
            sy += coef * dy
            sz += coef * dz
            # Heating: du_i/dt (specific) = (P_i/rho_i^2) * sum_j m_j (v_i -
            # v_j) . grad_i W_ij, grad_i W_ij = dwdr * (r_i - r_j) / r, so the
            # dot product is dwdr/r times (v_i - v_j) . (r_i - r_j).
            vxj, vyj, vzj = velocities[j]
            dot = (vxi - vxj) * dx + (vyi - vyj) * dy + (vzi - vzj) * dz
            du += mass[j] * dwdr / r * dot
            work += 1
        ax[i], ay[i], az[i] = sx, sy, sz
        # The contribution is the total rate (mass_i * specific rate), to
        # match state.internal_energy's own total-per-parcel convention.
        energy_rate[i] = mass[i] * term[i] * du

    # No potential energy, for the same reason pressure_sph has none: this is
    # not a term that trades against kinetic the way gravity's does: it trades
    # against internal energy instead, which is what internal_energy_rate is.
    return Contribution(acceleration=(ax, ay, az), potential_energy=None,
                        internal_energy_rate=energy_rate, work=work, visits=0)
