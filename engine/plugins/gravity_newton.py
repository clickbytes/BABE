"""Newtonian gravity, every parcel against every other. The reference.

This plugin is exact, within floating-point arithmetic, and its cost grows as the
square of the number of parcels. It exists for two reasons and speed is not one
of them:

1. **It is what the tree is measured against.** [D-0005](../../decisions/D-0005.md)
   rule 1 says every speed-up has a parameter and a reference limit. This is the
   limit. Without it, `gravity_tree`'s opening angle would be a number with
   nothing behind it.
2. **It sets the resolution that can be reached without any approximation at all.**
   The spike measured one step at 1 048 576 parcels at about 31 s. If the tree's
   error cannot be brought under what C-0002 requires, this is the fallback, and
   D-0005's reversal condition says so.

The law is Newtonian and acts at once at any distance, which is assumption 2 of
the formulation. Softening is Plummer's: the separation is replaced by
sqrt(r^2 + e^2). At e = 0 and no parcel carrying its own support, the law is
unsoftened and a two-body orbit is exact, which is how the engine is tested.

**Softening is per-parcel, not only a scenario-wide floor.** `support` is state
version 2's own field for this: "the size over which the parcel is spread; set
by density, not fixed" (docs/ENGINE.md). A parcel assumption C-0022 already
makes is that it is a population and not a point, and a population's own extent
is exactly what Plummer softening regularises against. The parameter
`softening` stays as a scenario-wide floor -- what every parcel is softened by
at minimum, including one with `support` of zero, which keeps the two-body test
exact at e = 0 -- and the two combine in quadrature with each pair's two
supports: `e_ij^2 = softening^2 + support_i^2 + support_j^2`. Quadrature, not a
sum or a maximum, because each of the three terms stands for an independent
spread and that is how independent spreads combine; at `support = 0`
everywhere this is exactly the scenario-wide law above, unchanged.
"""

import math

from ..contract import Contribution

MANIFEST = {
    "name": "gravity_newton",
    "version": "1",
    "regime": "gravitational",
    "state_version": 2,
    # Mass, and position through cell and offset. Not momentum: a force does not
    # depend on a velocity in this law, and declaring less is how the manifest
    # stays honest.
    "reads": ("cell", "offset", "mass", "support"),
    "contributes": ("acceleration", "potential_energy"),
    "parameters": {
        # The unit system is the scenario's. G = 1 is the usual choice for a test
        # with an analytic solution; a physical run sets it in its own units.
        "G": 1.0,
        "softening": 0.0,
    },
    "valid_when": (
        "Speeds are far below the speed of light and no parcel is near its own "
        "Schwarzschild radius. The law has no range limit in distance, which is "
        "itself an assumption of the formulation and not a property of nature."
    ),
    # No `approximation` key: this plugin is exact, and the contract would reject
    # it for taking an opening angle while claiming to be exact.
}


def contribute(view, parameters, active=None):
    """Accelerations for the active parcels, and the potential energy of all of them.

    The potential is always summed over every pair, even when only some parcels
    are being advanced, because the ledger is a reading of the whole state. A
    ledger taken over part of a state would show conservation that is not there.
    """
    n = len(view)
    g = float(parameters["G"])
    floor2 = float(parameters["softening"]) ** 2

    positions = [view.position(i) for i in range(n)]
    mass = view.mass
    support2 = [s * s for s in view.support]

    ax = [0.0] * n
    ay = [0.0] * n
    az = [0.0] * n
    # Per-parcel potential, so that the total is 0.5 * sum(m_i phi_i). The same
    # expression as in gravity_tree, so that the two are compared like for like.
    phi = [0.0] * n
    work = 0

    wanted = range(n) if active is None else active
    # The pair loop is written once and run for every parcel, so that the
    # symmetry of the law is visible: parcel i feels j exactly as j feels i.
    for i in wanted:
        xi, yi, zi = positions[i]
        e2_i = floor2 + support2[i]
        sx = sy = sz = 0.0
        sphi = 0.0
        for j in range(n):
            if j == i:
                continue
            xj, yj, zj = positions[j]
            dx = xj - xi
            dy = yj - yi
            dz = zj - zi
            r2 = dx * dx + dy * dy + dz * dz + e2_i + support2[j]
            if r2 == 0.0:
                # Two parcels at the same point with no softening. The law says
                # nothing here, and saying nothing is the right answer: a silent
                # zero would hide a scenario that cannot be integrated.
                raise ZeroDivisionError(
                    "parcels %d and %d are at the same point and their combined "
                    "softening is zero; the law has no value there" % (i, j))
            inv_r = 1.0 / math.sqrt(r2)
            f = g * mass[j] * inv_r * inv_r * inv_r
            sx += f * dx
            sy += f * dy
            sz += f * dz
            sphi -= g * mass[j] * inv_r
            work += 1
        ax[i] = sx
        ay[i] = sy
        az[i] = sz
        phi[i] = sphi

    if active is None:
        potential = 0.5 * math.fsum(mass[i] * phi[i] for i in range(n))
    else:
        # Not computed, and said so. The whole state's potential needs every pair,
        # which is the work that asking for a subset was meant to avoid. The engine
        # recomputes it when the ledger is read, and reading the ledger therefore
        # costs a full evaluation -- which is why a run does not read it every tick.
        potential = None

    # Direct summation examines no nodes: it has no tree to walk. Reporting zero
    # rather than leaving it out is the point, because it makes the two plugins
    # comparable on both counters, and the tree's whole case rests on the second.
    return Contribution(acceleration=(ax, ay, az), potential_energy=potential,
                        work=work, visits=0)


def _total_potential(positions, mass, g, e2):
    """Sum over unordered pairs, in 64-bit, exactly once each."""
    n = len(mass)
    terms = []
    for i in range(n):
        xi, yi, zi = positions[i]
        for j in range(i + 1, n):
            xj, yj, zj = positions[j]
            dx, dy, dz = xj - xi, yj - yi, zj - zi
            r2 = dx * dx + dy * dy + dz * dz + e2
            if r2 == 0.0:
                raise ZeroDivisionError(
                    "parcels %d and %d are at the same point and softening is zero"
                    % (i, j))
            terms.append(-g * mass[i] * mass[j] / math.sqrt(r2))
    return math.fsum(terms)
