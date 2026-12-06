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

**Softening is per-parcel here too, the same combination `gravity_newton` uses**
(`e_ij^2 = softening^2 + support_i^2 + support_j^2`), extended to a summarised
node: a node holds a group, not one parcel, so it carries the *largest* support
among its own members, built up alongside its mass and centre of mass at tree
build time. A node opened as one point mass is then softened by at least as
much as its most spread-out member -- never less -- which keeps a group's
summarised force no sharper than a per-parcel walk could have made it, in the
same spirit as `_extent`'s conservative radius for a group walk's opening
criterion. At `support = 0` everywhere this is exactly the single scenario-wide
`softening` the plugin always had.
"""

import math

from ..contract import Contribution

MANIFEST = {
    "name": "gravity_tree",
    "version": "1",
    "regime": "gravitational",
    "state_version": 2,
    "reads": ("cell", "offset", "mass", "support"),
    "contributes": ("acceleration", "potential_energy"),
    "parameters": {
        "G": 1.0,
        "softening": 0.0,
        # The opening angle. A node is summarised when its side divided by the
        # distance to it is below this. Smaller is more accurate and slower.
        "theta": 0.5,
        # 1 keeps the monopole alone; 2 adds the quadrupole. The quadrupole
        # costs more arithmetic per summarised node and far less error, so at a
        # fixed error it allows a wider angle and fewer nodes. Which of those
        # wins is measured in analysis/tree_accuracy.py, not assumed.
        "order": 2,
        # 0 walks the tree once per parcel. A positive value walks it once for a
        # group of up to that many nearby parcels, which examines far fewer nodes
        # at the price of opening a few more of them. See _groups below.
        "group_size": 0,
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
                 "qxx", "qxy", "qxz", "qyy", "qyz", "qzz",
                 "support2", "children", "bodies")

    def __init__(self, cx, cy, cz, half):
        self.cx, self.cy, self.cz = cx, cy, cz
        self.half = half
        self.mass = 0.0
        self.mx = self.my = self.mz = 0.0   # centre of mass
        # The quadrupole tensor about this node's own centre of mass, symmetric
        # and traceless: Q_ij = sum_k m_k (3 x_i x_j - |x|^2 delta_ij). Six
        # numbers, because Q_ij = Q_ji.
        self.qxx = self.qxy = self.qxz = 0.0
        self.qyy = self.qyz = self.qzz = 0.0
        # The largest support^2 among this node's own members. Not summed or
        # averaged: a group opened as one point must be softened by at least as
        # much as its most spread-out member, never less.
        self.support2 = 0.0
        self.children = None
        self.bodies = None


def build(positions, mass, support2, leaf_size):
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
    _fill(root, list(range(n)), positions, mass, support2, leaf_size)
    return root


def _fill(node, indices, positions, mass, support2, leaf_size):
    """Split a node until its parts are small enough, then sum masses upward."""
    if len(indices) <= leaf_size or node.half <= 0.0:
        node.bodies = indices
        _sum_leaf(node, indices, positions, mass, support2)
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
        _sum_leaf(node, indices, positions, mass, support2)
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
        _fill(child, part, positions, mass, support2, leaf_size)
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
    node.support2 = max(child.support2 for child in node.children)
    _shift_quadrupoles(node)


def _shift_quadrupoles(node):
    """Combine the children's quadrupoles into the parent's, about the parent's
    centre of mass.

    A child's own tensor is about the child's centre of mass, so moving it to the
    parent's adds the child treated as a point mass at its offset. The cross
    terms vanish exactly because a child's mass is centred on its own centre of
    mass, which is what makes this a sum and not a re-derivation from the
    parcels.
    """
    qxx = qxy = qxz = qyy = qyz = qzz = 0.0
    for child in node.children:
        dx = child.mx - node.mx
        dy = child.my - node.my
        dz = child.mz - node.mz
        d2 = dx * dx + dy * dy + dz * dz
        m = child.mass
        qxx += child.qxx + m * (3.0 * dx * dx - d2)
        qyy += child.qyy + m * (3.0 * dy * dy - d2)
        qzz += child.qzz + m * (3.0 * dz * dz - d2)
        qxy += child.qxy + m * 3.0 * dx * dy
        qxz += child.qxz + m * 3.0 * dx * dz
        qyz += child.qyz + m * 3.0 * dy * dz
    node.qxx, node.qyy, node.qzz = qxx, qyy, qzz
    node.qxy, node.qxz, node.qyz = qxy, qxz, qyz


def _sum_leaf(node, indices, positions, mass, support2):
    node.mass = math.fsum(mass[i] for i in indices)
    node.support2 = max(support2[i] for i in indices)
    if node.mass > 0.0:
        node.mx = math.fsum(mass[i] * positions[i][0] for i in indices) / node.mass
        node.my = math.fsum(mass[i] * positions[i][1] for i in indices) / node.mass
        node.mz = math.fsum(mass[i] * positions[i][2] for i in indices) / node.mass
    terms = {k: [] for k in ("xx", "xy", "xz", "yy", "yz", "zz")}
    for i in indices:
        dx = positions[i][0] - node.mx
        dy = positions[i][1] - node.my
        dz = positions[i][2] - node.mz
        d2 = dx * dx + dy * dy + dz * dz
        m = mass[i]
        terms["xx"].append(m * (3.0 * dx * dx - d2))
        terms["yy"].append(m * (3.0 * dy * dy - d2))
        terms["zz"].append(m * (3.0 * dz * dz - d2))
        terms["xy"].append(m * 3.0 * dx * dy)
        terms["xz"].append(m * 3.0 * dx * dz)
        terms["yz"].append(m * 3.0 * dy * dz)
    node.qxx = math.fsum(terms["xx"])
    node.qyy = math.fsum(terms["yy"])
    node.qzz = math.fsum(terms["zz"])
    node.qxy = math.fsum(terms["xy"])
    node.qxz = math.fsum(terms["xz"])
    node.qyz = math.fsum(terms["yz"])


def _groups(root, size):
    """Cut the tree where a node holds no more than `size` parcels.

    Each piece becomes a group that the tree is walked once for. Cutting the tree
    rather than chunking an array means a group is a compact region of space,
    which is the whole point: a group whose members are scattered would have to
    open every node and save nothing.
    """
    out = []
    stack = [root] if root is not None else []
    while stack:
        node = stack.pop()
        if node.children is None:
            out.append(node.bodies)
        elif _count(node) <= size:
            out.append(_bodies_under(node))
        else:
            stack.extend(node.children)
    return out


def _count(node):
    if node.children is None:
        return len(node.bodies)
    return sum(_count(c) for c in node.children)


def _bodies_under(node):
    if node.children is None:
        return list(node.bodies)
    out = []
    for child in node.children:
        out.extend(_bodies_under(child))
    return out


def _extent(members, positions):
    """A group's centre and the radius that covers every member.

    The radius is what makes a group walk safe. A node is summarised for the
    whole group only if it is far enough from the *nearest* member, and the
    nearest member is at least (distance to centre - radius) away. So the
    criterion is applied conservatively and the group's answer is never less
    accurate than a per-parcel walk would have been. It can be more accurate,
    because a node one member needed opened is opened for all of them.
    """
    xs = [positions[i][0] for i in members]
    ys = [positions[i][1] for i in members]
    zs = [positions[i][2] for i in members]
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    cz = 0.5 * (min(zs) + max(zs))
    radius = max(math.sqrt((positions[i][0] - cx) ** 2
                           + (positions[i][1] - cy) ** 2
                           + (positions[i][2] - cz) ** 2) for i in members)
    return cx, cy, cz, radius


def contribute(view, parameters, active=None):
    n = len(view)
    g = float(parameters["G"])
    floor2 = float(parameters["softening"]) ** 2
    theta = float(parameters["theta"])
    if theta < 0.0:
        raise ValueError("the opening angle cannot be negative")
    leaf_size = max(1, int(parameters["leaf_size"]))
    order = parameters["order"]
    # Not int(order): truncating would turn a scenario that asked for 2.5 into one
    # that silently ran at 2, and a scenario is meant to say what it means.
    if order not in (1, 2) or isinstance(order, bool) or order != int(order):
        raise ValueError("order is 1 for the monopole alone or 2 with the quadrupole, "
                         "not %r" % (parameters["order"],))
    order = int(order)
    group_size = int(parameters["group_size"])
    if group_size < 0:
        raise ValueError("group_size is 0 for a walk per parcel, or a positive "
                         "number of parcels, not %r" % (parameters["group_size"],))

    positions = [view.position(i) for i in range(n)]
    mass = view.mass
    support2 = [s * s for s in view.support]
    root = build(positions, mass, support2, leaf_size)

    ax = [0.0] * n
    ay = [0.0] * n
    az = [0.0] * n
    phi = [0.0] * n
    work = visits = 0

    wanted = range(n) if active is None else active
    if group_size > 0:
        work, visits = _group_walks(root, wanted, positions, mass, support2, g,
                                    floor2, theta, order, group_size, ax, ay, az, phi)
    else:
        for i in wanted:
            sx, sy, sz, sphi, did, saw = _walk(root, i, positions, mass, support2,
                                               g, floor2, theta, order)
            ax[i], ay[i], az[i], phi[i] = sx, sy, sz, sphi
            work += did
            visits += saw

    # The potential of the whole state, from the same walk, so that the figure in
    # the ledger and the force the parcels felt come from one approximation and
    # not from two. Parcels that were not active still need their potential.
    if active is None:
        potential = 0.5 * math.fsum(mass[i] * phi[i] for i in range(n))
    else:
        # Not computed, and said so: see gravity_newton for why. Walking the tree
        # for the parcels that were not asked about would cost the whole saving of
        # asking about only some of them.
        potential = None

    return Contribution(acceleration=(ax, ay, az), potential_energy=potential,
                        work=work, visits=visits)


def _group_walks(root, wanted, positions, mass, support2, g, floor2, theta,
                 order, group_size, ax, ay, az, phi):
    """Walk the tree once for each group, then apply the list to every member
    of the group that was actually asked about.

    The traversal is paid once for the group instead of once for each parcel,
    which is the saving. The list is a little longer, because a node is opened
    when the nearest member of the group needs it opened rather than when the
    one parcel being worked on does. Both effects are counted and returned.

    **The extent is taken from the group's full membership, never from the
    filtered subset that happens to be active this call.** A region a group
    occupies does not shrink because fewer of its members want an answer right
    now, and using the smaller extent of a filtered subset would let a node
    through that is only safe for the members present, not for the group as a
    whole -- silently breaking the conservative guarantee `_extent` exists to
    give. This was found on 2026-12-06 by a self-measurement that disagreed
    with the engine's own full pass by about twice the rms error it should
    have had, which is what caught it: see T-0004.
    """
    asked = set(wanted)
    work = visits = 0
    for members in _groups(root, group_size):
        active_members = [i for i in members if i in asked]
        if not active_members:
            continue
        cx, cy, cz, radius = _extent(members, positions)
        nodes, bodies, saw = _interaction_list(root, cx, cy, cz, radius, theta)
        visits += saw
        for i in active_members:
            xi, yi, zi = positions[i]
            e2_i = floor2 + support2[i]
            sx = sy = sz = sphi = 0.0
            for node in nodes:
                dx = node.mx - xi
                dy = node.my - yi
                dz = node.mz - zi
                fx, fy, fz, p = _multipole(node, dx, dy, dz, g,
                                           e2_i + node.support2, order)
                sx += fx
                sy += fy
                sz += fz
                sphi += p
            for j in bodies:
                if j == i:
                    continue
                xj, yj, zj = positions[j]
                ddx, ddy, ddz = xj - xi, yj - yi, zj - zi
                rr = ddx * ddx + ddy * ddy + ddz * ddz + e2_i + support2[j]
                if rr == 0.0:
                    raise ZeroDivisionError(
                        "parcels %d and %d are at the same point and their "
                        "combined softening is zero; the law has no value there"
                        % (i, j))
                inv = 1.0 / math.sqrt(rr)
                f = g * mass[j] * inv * inv * inv
                sx += f * ddx
                sy += f * ddy
                sz += f * ddz
                sphi -= g * mass[j] * inv
            work += len(nodes) + len(bodies) - 1
            ax[i], ay[i], az[i], phi[i] = sx, sy, sz, sphi
    return work, visits


def _interaction_list(root, cx, cy, cz, radius, theta):
    """The nodes to summarise and the bodies to sum directly, for one group.

    The distance used in the opening criterion is to the nearest possible member
    of the group, not to its centre. That is what makes the list valid for every
    member at once.
    """
    nodes, bodies = [], []
    visits = 0
    stack = [root] if root is not None else []
    while stack:
        node = stack.pop()
        visits += 1
        if node.mass == 0.0:
            continue
        dx = node.mx - cx
        dy = node.my - cy
        dz = node.mz - cz
        d = math.sqrt(dx * dx + dy * dy + dz * dz)
        nearest = d - radius
        side = 2.0 * node.half
        if (node.children is not None and theta > 0.0 and nearest > 0.0
                and side < theta * nearest):
            nodes.append(node)
        elif node.children is None:
            bodies.extend(node.bodies)
        else:
            stack.extend(node.children)
    return nodes, bodies, visits


def _multipole(node, dx, dy, dz, g, e2, order):
    """A summarised node's contribution to one parcel. Shared by both walks."""
    r2 = dx * dx + dy * dy + dz * dz
    rr = r2 + e2
    inv = 1.0 / math.sqrt(rr)
    inv3 = inv * inv * inv
    f = g * node.mass * inv3
    fx, fy, fz = f * dx, f * dy, f * dz
    p = -g * node.mass * inv
    if order >= 2:
        qdx = node.qxx * dx + node.qxy * dy + node.qxz * dz
        qdy = node.qxy * dx + node.qyy * dy + node.qyz * dz
        qdz = node.qxz * dx + node.qyz * dy + node.qzz * dz
        s = qdx * dx + qdy * dy + qdz * dz
        inv5 = inv3 * inv * inv
        inv7 = inv5 * inv * inv
        fx += g * (-qdx * inv5 + 2.5 * s * dx * inv7)
        fy += g * (-qdy * inv5 + 2.5 * s * dy * inv7)
        fz += g * (-qdz * inv5 + 2.5 * s * dz * inv7)
        p -= 0.5 * g * s * inv5
    return fx, fy, fz, p


def _walk(root, i, positions, mass, support2, g, floor2, theta, order=2):
    """The force and potential on parcel i, what it cost in interactions, and
    how many nodes had to be examined to decide them."""
    xi, yi, zi = positions[i]
    e2_i = floor2 + support2[i]
    sx = sy = sz = sphi = 0.0
    work = visits = 0
    stack = [root] if root is not None else []
    while stack:
        node = stack.pop()
        visits += 1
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
                rr = ddx * ddx + ddy * ddy + ddz * ddz + e2_i + support2[j]
                if rr == 0.0:
                    raise ZeroDivisionError(
                        "parcels %d and %d are at the same point and their "
                        "combined softening is zero; the law has no value there"
                        % (i, j))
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
            # The sign convention of the quadrupole was checked against the exact
            # expansion for two masses on an axis, where the correction must make
            # the force stronger by 3 a^2 / R^2.
            fx, fy, fz, p = _multipole(node, dx, dy, dz, g, e2_i + node.support2, order)
            sx += fx
            sy += fy
            sz += fz
            sphi += p
            work += 1
        else:
            stack.extend(node.children)
    return sx, sy, sz, sphi, work, visits
