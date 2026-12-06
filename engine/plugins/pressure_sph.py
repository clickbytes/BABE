"""Isothermal gas pressure, by smoothed-particle hydrodynamics. The regime
Q-0002's own "What would close it" needed and the model did not yet have.

[T-0008](../../tasks/T-0008.md) raised this: without a pressure law there is no
Jeans scale, so a test of whether a cloud fragments into many centres is a test
of sampling noise, not of physics ([C-0025](../../claims/C-0025.md)). This is
the minimum that gives the model one: a single global sound speed, and the
standard symmetric SPH pressure force, which conserves momentum by
construction because the smoothing length used for a pair is shared between
the two directions of the force (`grad_i W_ij = -grad_j W_ji` follows from
using one `h` for both).

**Deliberately isothermal, not adiabatic, even though the engine can now
integrate `internal_energy_rate`.** [T-0009](../../tasks/T-0009.md) taught
`engine.py` the second kick that adds `internal_energy_rate * dt` to
`state.internal_energy`, the way `_kick` already added an acceleration to
momentum -- but this plugin still contributes none: it has no law for how a
compressing or expanding gas's temperature should change, only a fixed sound
speed held by assumption. An isothermal gas is a completely standard first SPH
test problem in its own right (Bate & Burkert 1997's isothermal collapse test
is the usual citation), and needed nothing from the engine beyond what
`gravity_newton` already used. This plugin's own `valid_when` still says so
("no internal-energy bookkeeping"), and [`pressure_adiabatic`](pressure_adiabatic.py)
([T-0011](../../tasks/T-0011.md)) does not replace it -- it is a different,
harder regime with its own manifest. [T-0010](../../tasks/T-0010.md) found the
concrete reason that regime matters: run past a clean collapse, this
isothermal law has nothing to radiate compressional work away as heat, and
the cloud rebounds rather than settling.

**Smoothing length is `support`**, state version 2's own field for "the size
over which the parcel is spread" (docs/ENGINE.md): exactly what an SPH
smoothing length is. A pair's shared length is `0.5 * (support_i + support_j)`,
used for both the density estimate and the force, which is what makes the
force exactly antisymmetric (and so momentum-conserving) without needing a
separate gather/scatter correction.

The kernel is the standard cubic spline (M4, Monaghan & Lattanzio 1985), in
3D, normalised so that its integral over all space is 1 -- checked in the
self-test by numerical integration, not asserted.

Density is summed by direct pairs, like `gravity_newton`: O(N^2), and exact
for what it is (there is no approximation here to measure against a reference,
so no `approximation` key in the manifest, the same reason `gravity_newton`
has none).
"""

import math

from ..contract import Contribution


def kernel(r, h):
    """The cubic spline W(r, h), normalised in 3D."""
    if not h > 0.0:
        raise ValueError("a smoothing length must be positive")
    q = r / h
    sigma = 1.0 / (math.pi * h ** 3)
    if q < 1.0:
        return sigma * (1.0 - 1.5 * q * q + 0.75 * q ** 3)
    if q < 2.0:
        return sigma * 0.25 * (2.0 - q) ** 3
    return 0.0


def kernel_dwdr(r, h):
    """dW/dr at separation r. Zero at r = 0 and beyond q = 2, by construction."""
    if not h > 0.0:
        raise ValueError("a smoothing length must be positive")
    q = r / h
    sigma = 1.0 / (math.pi * h ** 3)
    if q < 1e-12:
        return 0.0
    if q < 1.0:
        dwdq = sigma * (-3.0 * q + 2.25 * q * q)
    elif q < 2.0:
        dwdq = sigma * (-0.75 * (2.0 - q) ** 2)
    else:
        return 0.0
    return dwdq / h


def jeans_length(sound_speed, density, g=1.0):
    """The standard order-of-magnitude Jeans length, `c_s * sqrt(pi / (G rho))`.

    This is the usual SPH-test convention (Bate & Burkert 1997 and similar); a
    different text may differ by a factor of order one depending on how the
    stability boundary is defined. It is quoted here as a scale to compare
    against, not as a precise prediction.
    """
    if not sound_speed > 0.0 or not density > 0.0 or not g > 0.0:
        raise ValueError("sound_speed, density and g must all be positive")
    return sound_speed * math.sqrt(math.pi / (g * density))


def jeans_mass(sound_speed, density, g=1.0):
    """The mass within a sphere of diameter `jeans_length`."""
    length = jeans_length(sound_speed, density, g)
    return (math.pi / 6.0) * density * length ** 3


MANIFEST = {
    "name": "pressure_sph",
    "version": "1",
    "regime": "thermal",
    "state_version": 2,
    "reads": ("cell", "offset", "mass", "support"),
    "contributes": ("acceleration",),
    "parameters": {
        # One sound speed for the whole gas: the isothermal assumption.
        "sound_speed": 1.0,
    },
    "valid_when": (
        "The gas is isothermal at the given sound speed, with no internal-energy "
        "bookkeeping: this plugin does not model heating, cooling, or any "
        "exchange with the kinetic and potential energy the ledger tracks, so "
        "energy_total is not expected to be conserved while it is active. That "
        "is the price of isothermal, not an integration error."
    ),
    # No `approximation` key: the density sum is direct, exact for what it
    # computes, with no cheaper alternative measured against it yet.
}


def contribute(view, parameters, active=None):
    n = len(view)
    sound_speed = float(parameters["sound_speed"])
    if sound_speed < 0.0:
        raise ValueError("sound_speed must not be negative")
    cs2 = sound_speed ** 2

    positions = [view.position(i) for i in range(n)]
    mass = view.mass
    support = view.support

    # Density is needed for every parcel, active or not: an active parcel's
    # force depends on its neighbours' densities, not only its own.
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

    # P_i / rho_i^2 for the isothermal law P = cs2 * rho: cs2 / rho_i.
    term = [cs2 / density[i] if density[i] > 0.0 else 0.0 for i in range(n)]

    ax = [0.0] * n
    ay = [0.0] * n
    az = [0.0] * n
    work = 0
    wanted = range(n) if active is None else active
    for i in wanted:
        xi, yi, zi = positions[i]
        hi = support[i]
        sx = sy = sz = 0.0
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
            # a_i = -sum_j m_j (P_i/rho_i^2 + P_j/rho_j^2) grad_i W_ij,
            # grad_i W_ij = dW/dr * (r_i - r_j) / r.
            coef = -mass[j] * (term[i] + term[j]) * dwdr / r
            sx += coef * dx
            sy += coef * dy
            sz += coef * dz
            work += 1
        ax[i], ay[i], az[i] = sx, sy, sz

    # No potential energy: isothermal pressure has none in the sense the
    # ledger means it (a term that trades against kinetic as the law does
    # work), so None rather than a silently wrong zero.
    return Contribution(acceleration=(ax, ay, az), potential_energy=None,
                        work=work, visits=0)
