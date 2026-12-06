"""Newtonian gravity through a tree. The same law, approximated, with a dial.

This is the speed-up [D-0005](../../decisions/D-0005.md) rule 3 says is worth
about three orders of magnitude, and rule 1 says must carry a parameter and a
reference limit. Both are in the manifest: the parameter is the opening angle
`theta`, and the plugin becomes exact as `theta` goes to zero, where every node
is opened and the walk degenerates into the direct sum of `gravity_newton`.

How it works, in one paragraph. The parcels are put in a cube, which is cut into
eight, and each part into eight again, until a part holds few enough parcels to
stop. Each node records the mass it contains and where that mass is centred. To
find the force on one parcel, the tree is walked from the top: a node far enough
away compared with its own size is treated as a single mass at its centre, and a
node too close is opened and its children considered instead. Far groups are
therefore summarised and near ones are not, which is why the cost grows as
N log N instead of N squared.

What it costs in precision: the error comes from treating a group as a point, and
it falls about as the **cube** of the opening angle. The cube and not the square,
because the expansion is taken about each node's centre of mass, which makes the
dipole term vanish and leaves the quadrupole as the leading error. That is
measured, not asserted: `analysis/tree_accuracy.py` finds the error falling by 7
to 9 times for each halving of the angle, against 4 for a square law and 8 for a
cube. The plugin is monopole only,
with no quadrupole correction, because the point here is the shape of the trade
and not the last factor of two: a reader who wants less error turns the dial, and
[`analysis/tree_accuracy.py`](../../analysis/tree_accuracy.py) says what each
setting costs and buys.

What it does **not** do, and the engine must not pretend otherwise: the potential
energy it reports is as approximate as the force. A ledger fed from this plugin
measures the drift of the approximated system. That is the right thing to
measure, and it is not a check of the law.
"""

import math

from ..contract import Contribution

MANIFEST = {
    "name": "gravity_tree",
    "version": "1",
    "regime": "gravitational",
    "state_version": 2,
    "reads": ("cell", "offset", "mass"),
    "contributes": ("acceleration", "potential_energy"),
    "parameters": {
        "G": 1.0,
        "softening": 0.0,
        # The opening angle. A node is summarised when its side divided by the
        # distance to it is below this. Smaller is more accurate and slower.
        "theta": 0.5,
        # How many parcels a leaf may hold before it is split. This trades the
        # depth of the tree against the length of the direct lists in the leaves,
        # and it does not affect the answer, only the cost.
        "leaf_size": 8,
    },
    "valid_when": (
        "The same range as gravity_newton, and in addition: the result is an "
        "approximation whose error is governed by theta, so it is valid only for "
        "an observable that has been shown to converge as theta falls (C-0002)."
    ),
    "approximation": {
        "parameter": "theta",
        "exact_when": "0",
        "reference": "engine.plugins.gravity_newton",
        "error_grows_as": "about theta cubed; the centre-of-mass expansion kills "
                          "the dipole, so the quadrupole leads",
    },
}


class _Node:
    """One cube of the tree. Written with slots because there are many of them."""

    __slots__ = ("cx", "cy", "cz", "half", "mass", "mx", "my", "mz",
                 "children", "bodies")

    def __init__(self, cx, cy, cz, half):
        self.cx, self.cy, self.cz = cx, cy, cz
        self.half = half
        self.mass = 0.0
        self.mx = self.my = self.mz = 0.0   # centre of mass
        self.children = None
        self.bodies = None


def build(positions, mass, leaf_size):
    """Put the parcels in a tree and return its root.

    The root cube is the smallest cube that holds every parcel, widened a little
    so that a parcel on the boundary does not fall outside it.
    """
    n = len(mass)
    if n == 0:
        return None
    xs = [p[0] for p in positions]
    ys = [p[1] for p in positions]
    zs = [p[2] for p in positions]
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    cz = 0.5 * (min(zs) + max(zs))
    half = 0.5 * max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
    half = half * 1.000001 if half > 0.0 else 1.0
    root = _Node(cx, cy, cz, half)
    _fill(root, list(range(n)), positions, mass, leaf_size)
    return root


def _fill(node, indices, positions, mass, leaf_size):
    """Split a node until its parts are small enough, then sum masses upward."""
    if len(indices) <= leaf_size or node.half <= 0.0:
        node.bodies = indices
        _sum_leaf(node, indices, positions, mass)
        return
    octants = [[] for _ in range(8)]
    for i in indices:
        x, y, z = positions[i]
        k = ((1 if x >= node.cx else 0)
             | (2 if y >= node.cy else 0)
             | (4 if z >= node.cz else 0))
        octants[k].append(i)
    # Every parcel landing in one octant means they are at the same point, or so
    # close that the cube cannot separate them. Splitting further would not end,
    # so the node becomes a leaf and the direct sum handles it.
    if max(len(o) for o in octants) == len(indices):
        node.bodies = indices
        _sum_leaf(node, indices, positions, mass)
        return
    quarter = 0.5 * node.half
    node.children = []
    terms_m, terms_x, terms_y, terms_z = [], [], [], []
    for k, part in enumerate(octants):
        if not part:
            continue
        child = _Node(node.cx + (quarter if k & 1 else -quarter),
                      node.cy + (quarter if k & 2 else -quarter),
                      node.cz + (quarter if k & 4 else -quarter),
                      quarter)
        _fill(child, part, positions, mass, leaf_size)
        node.children.append(child)
        terms_m.append(child.mass)
        terms_x.append(child.mass * child.mx)
        terms_y.append(child.mass * child.my)
        terms_z.append(child.mass * child.mz)
    node.mass = math.fsum(terms_m)
    if node.mass > 0.0:
        node.mx = math.fsum(terms_x) / node.mass
        node.my = math.fsum(terms_y) / node.mass
        node.mz = math.fsum(terms_z) / node.mass


def _sum_leaf(node, indices, positions, mass):
    node.mass = math.fsum(mass[i] for i in indices)
    if node.mass > 0.0:
        node.mx = math.fsum(mass[i] * positions[i][0] for i in indices) / node.mass
        node.my = math.fsum(mass[i] * positions[i][1] for i in indices) / node.mass
        node.mz = math.fsum(mass[i] * positions[i][2] for i in indices) / node.mass


def contribute(view, parameters, active=None):
    n = len(view)
    g = float(parameters["G"])
    e2 = float(parameters["softening"]) ** 2
    theta = float(parameters["theta"])
    if theta < 0.0:
        raise ValueError("the opening angle cannot be negative")
    leaf_size = max(1, int(parameters["leaf_size"]))

    positions = [view.position(i) for i in range(n)]
    mass = view.mass
    root = build(positions, mass, leaf_size)

    ax = [0.0] * n
    ay = [0.0] * n
    az = [0.0] * n
    phi = [0.0] * n
    work = 0

    wanted = range(n) if active is None else active
    for i in wanted:
        sx, sy, sz, sphi, did = _walk(root, i, positions, mass, g, e2, theta)
        ax[i], ay[i], az[i], phi[i] = sx, sy, sz, sphi
        work += did

    # The potential of the whole state, from the same walk, so that the figure in
    # the ledger and the force the parcels felt come from one approximation and
    # not from two. Parcels that were not active still need their potential.
    if active is None:
        potential = 0.5 * math.fsum(mass[i] * phi[i] for i in range(n))
    else:
        terms = []
        for i in range(n):
            if phi[i] == 0.0 and i not in set(wanted):
                _, _, _, p, did = _walk(root, i, positions, mass, g, e2, theta)
                work += did
                terms.append(mass[i] * p)
            else:
                terms.append(mass[i] * phi[i])
        potential = 0.5 * math.fsum(terms)

    return Contribution(acceleration=(ax, ay, az), potential_energy=potential,
                        work=work)


def _walk(root, i, positions, mass, g, e2, theta):
    """The force and potential on parcel i, and how many interactions it took."""
    xi, yi, zi = positions[i]
    sx = sy = sz = sphi = 0.0
    work = 0
    stack = [root] if root is not None else []
    while stack:
        node = stack.pop()
        if node.mass == 0.0:
            continue
        dx = node.mx - xi
        dy = node.my - yi
        dz = node.mz - zi
        r2 = dx * dx + dy * dy + dz * dz

        if node.children is None:
            # A leaf: every parcel in it, directly. This is where the exactness at
            # theta = 0 comes from, because at theta = 0 nothing is ever summarised.
            for j in node.bodies:
                if j == i:
                    continue
                xj, yj, zj = positions[j]
                ddx, ddy, ddz = xj - xi, yj - yi, zj - zi
                rr = ddx * ddx + ddy * ddy + ddz * ddz + e2
                if rr == 0.0:
                    raise ZeroDivisionError(
                        "parcels %d and %d are at the same point and softening is "
                        "zero; the law has no value there" % (i, j))
                inv = 1.0 / math.sqrt(rr)
                f = g * mass[j] * inv * inv * inv
                sx += f * ddx
                sy += f * ddy
                sz += f * ddz
                sphi -= g * mass[j] * inv
                work += 1
            continue

        # The opening criterion: the node's own side against the distance to its
        # centre of mass. theta = 0 opens everything, which is the reference limit.
        side = 2.0 * node.half
        if r2 > 0.0 and theta > 0.0 and (side * side) < theta * theta * r2:
            rr = r2 + e2
            inv = 1.0 / math.sqrt(rr)
            f = g * node.mass * inv * inv * inv
            sx += f * dx
            sy += f * dy
            sz += f * dz
            sphi -= g * node.mass * inv
            work += 1
        else:
            stack.extend(node.children)
    return sx, sy, sz, sphi, work
