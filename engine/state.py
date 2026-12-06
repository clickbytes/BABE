"""Version 2 of the state description, and the parcels that hold it.

The layout follows [D-0005](../decisions/D-0005.md) rules 4, 5 and 6, and the
reason each rule exists is a measurement, not a preference:

- **Fields are grouped by how often they are touched.** The spike measured one
  parcel of version 1 at 240 bytes, of which 176 was the array of 44 species. A
  gravity kernel needs a position and a mass, which is 28 bytes. Grouping the
  hot fields apart means it reads 52 rather than 240.
- **Mass is a field.** In version 1 it was implied by the composition, so finding
  it meant reading the 176 bytes the split exists to avoid.
- **A position is an integer cell and an offset inside it.** This is what lets a
  32-bit offset carry full precision while the region spans any size: the
  precision is local to a cell, and the cell index is exact.
- **Composition is sparse.** Early matter is hydrogen, helium and electrons, so a
  parcel carries three entries, not 44.

Arrays are kept one per component (`cx`, `cy`, `cz` rather than a list of
triples) because that is how they will sit on the card, and the reference
implementation is the authority for parity: if it is laid out differently from
the thing it checks, it checks the wrong thing.

Arithmetic here is Python's float, which is 64-bit. The reference is the
authority on the answer; the 32-bit widths in the table below are the widths the
engine will use, and this module records them so that the memory figure is a sum
of named parts rather than an estimate.
"""

import math

VERSION = 2

#: Touched by nearly every step: the fields a gravity or a hydrodynamic kernel
#: reads or writes. Name, what it holds, bytes on the card.
HOT_FIELDS = (
    ("ident", "u32", 4),
    ("cell", "3 x i32", 12),
    ("offset", "3 x f32", 12),
    ("momentum", "3 x f32", 12),
    ("mass", "f32", 4),
    ("support", "f32", 4),
    ("level", "u32", 4),
)

#: Touched by thermodynamics and radiation, which run less often than gravity.
WARM_FIELDS = (
    ("internal_energy", "f32", 4),
    ("radiation_energy", "f32", 4),
)

#: Touched only by the nuclear and chemical plugins, which do not exist yet.
COLD_FIELDS = (
    ("composition", "sparse, see below", None),
    ("provenance", "2 x f32", 8),
)

#: How many species the full array holds, when a parcel needs the full array.
SPECIES_COUNT = 44

#: A sparse entry is one index and one fraction.
SPARSE_ENTRY_BYTES = 1 + 4
#: and the count in front of them.
SPARSE_HEADER_BYTES = 1

#: Below this fraction of a parcel's mass, a species is not carried.
SPECIES_THRESHOLD = 1e-12


def hot_bytes():
    """Bytes of the fields a step touches every time."""
    return sum(n for _, _, n in HOT_FIELDS)


def warm_bytes():
    return sum(n for _, _, n in WARM_FIELDS)


def composition_bytes(species):
    """Bytes of one parcel's composition, sparse or full, whichever is smaller."""
    full = SPECIES_COUNT * 4
    sparse = SPARSE_HEADER_BYTES + len(species) * SPARSE_ENTRY_BYTES
    return min(full, sparse)


def parcel_bytes(species_held):
    """Bytes of one parcel carrying `species_held` species above the threshold.

    The figure quoted in D-0005, about 99 bytes, is this function at six species.
    """
    provenance = next(n for name, _, n in COLD_FIELDS if name == "provenance")
    return hot_bytes() + warm_bytes() + composition_bytes([0] * species_held) + provenance


class State:
    """Parcels, in one array per field.

    A parcel is a population of matter, not a particle: that is assumption 4 of
    the formulation, and nothing here depends on it except the name.
    """

    version = VERSION

    def __init__(self, cell_size):
        if not cell_size > 0.0:
            raise ValueError("cell_size must be positive")
        #: The side of one cell, in the length unit of the scenario. A position
        #: is cell * cell_size + offset, and an offset lies in [0, cell_size).
        self.cell_size = float(cell_size)
        self.ident = []
        self.cx, self.cy, self.cz = [], [], []
        self.ox, self.oy, self.oz = [], [], []
        self.px, self.py, self.pz = [], [], []
        self.mass = []
        self.support = []
        self.level = []
        self.internal_energy = []
        self.radiation_energy = []
        #: One tuple of (species index, mass fraction) per parcel, sorted by
        #: index, holding only species above SPECIES_THRESHOLD.
        self.composition = []
        #: Two numbers a later version will define; C-0004 needs them and T-0004
        #: has not yet said what they are.
        self.provenance = []

    # -- building ---------------------------------------------------------

    def add(self, position, velocity, mass, support=0.0, level=0,
            internal_energy=0.0, radiation_energy=0.0, composition=(),
            provenance=(0.0, 0.0), ident=None):
        """Add one parcel. Velocity is given, momentum is stored."""
        if not mass > 0.0:
            raise ValueError("a parcel's mass must be positive")
        i = len(self.mass)
        self.ident.append(i if ident is None else int(ident))
        self.cx.append(0); self.cy.append(0); self.cz.append(0)
        self.ox.append(0.0); self.oy.append(0.0); self.oz.append(0.0)
        self.mass.append(float(mass))
        self.px.append(float(velocity[0]) * mass)
        self.py.append(float(velocity[1]) * mass)
        self.pz.append(float(velocity[2]) * mass)
        self.support.append(float(support))
        if int(level) < 0:
            raise ValueError("a step level is a power of two of the tick, so it is not negative")
        self.level.append(int(level))
        self.internal_energy.append(float(internal_energy))
        self.radiation_energy.append(float(radiation_energy))
        self.composition.append(self._pack(composition))
        self.provenance.append(tuple(float(v) for v in provenance))
        self.set_position(i, *position)
        return i

    def _pack(self, composition):
        """Keep the species above the threshold, sorted, as the layout requires."""
        kept = tuple(sorted((int(k), float(v)) for k, v in
                            (composition.items() if isinstance(composition, dict)
                             else composition)
                            if float(v) > SPECIES_THRESHOLD))
        for index, _ in kept:
            if not 0 <= index < SPECIES_COUNT:
                raise ValueError("species index %d is outside the %d the layout holds"
                                 % (index, SPECIES_COUNT))
        return kept

    def __len__(self):
        return len(self.mass)

    # -- positions --------------------------------------------------------

    def set_position(self, i, x, y, z):
        """Store an absolute position as a cell and an offset inside it."""
        s = self.cell_size
        for value, cells, offsets in ((x, self.cx, self.ox),
                                      (y, self.cy, self.oy),
                                      (z, self.cz, self.oz)):
            cell = math.floor(value / s)
            cells[i] = int(cell)
            offsets[i] = float(value) - cell * s

    def position(self, i):
        """The absolute position, assembled in 64-bit arithmetic."""
        s = self.cell_size
        return (self.cx[i] * s + self.ox[i],
                self.cy[i] * s + self.oy[i],
                self.cz[i] * s + self.oz[i])

    def velocity(self, i):
        m = self.mass[i]
        return (self.px[i] / m, self.py[i] / m, self.pz[i] / m)

    def set_velocity(self, i, vx, vy, vz):
        m = self.mass[i]
        self.px[i] = vx * m
        self.py[i] = vy * m
        self.pz[i] = vz * m

    # -- the figure D-0005 quotes -----------------------------------------

    def bytes_on_the_card(self):
        """What this state would occupy, as a sum over its parcels.

        Reported rather than estimated: the point of the layout is this number,
        so the engine prints it and a test checks it.
        """
        provenance = next(n for name, _, n in COLD_FIELDS if name == "provenance")
        fixed = hot_bytes() + warm_bytes() + provenance
        return sum(fixed + composition_bytes(c) for c in self.composition)

    def morton_order(self):
        """The order D-0005 rule 7 asks for: neighbours in space, neighbours in memory.

        Interleaves the bits of the three cell indices. Returned as a permutation
        rather than applied, so that a caller can measure what reordering costs
        before paying for it.
        """
        lo = min(min(self.cx, default=0), min(self.cy, default=0), min(self.cz, default=0))
        keys = []
        for i in range(len(self)):
            key = 0
            a, b, c = self.cx[i] - lo, self.cy[i] - lo, self.cz[i] - lo
            for bit in range(21):
                key |= ((a >> bit) & 1) << (3 * bit)
                key |= ((b >> bit) & 1) << (3 * bit + 1)
                key |= ((c >> bit) & 1) << (3 * bit + 2)
            keys.append((key, i))
        keys.sort()
        return [i for _, i in keys]

    def reorder(self, permutation):
        """Apply a permutation to every array, so the arrays stay in step."""
        if sorted(permutation) != list(range(len(self))):
            raise ValueError("not a permutation of this state's parcels")
        for name in ("ident", "cx", "cy", "cz", "ox", "oy", "oz",
                     "px", "py", "pz", "mass", "support", "level",
                     "internal_energy", "radiation_energy",
                     "composition", "provenance"):
            array = getattr(self, name)
            setattr(self, name, [array[i] for i in permutation])
