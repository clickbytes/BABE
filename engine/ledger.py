"""The ledger of conserved quantities, kept by the engine and not by a plugin.

That division is [D-0002](../decisions/D-0002.md): a plugin states a law, and the
engine is what checks that the law did not quietly create matter. A plugin that
kept its own ledger could not be caught by it.

Every sum is `math.fsum`, which is exact to the last bit of the result regardless
of the order of the terms. That is [D-0005](../decisions/D-0005.md) rule 6: the
state may be 32-bit, the sums never are. Ordinary addition over a million terms
loses enough precision to hide the drift the ledger exists to find.
"""

import math

#: The parts of the ledger. Each is summed separately, because a drift that
#: cancels between two parts is still a drift.
PARTS = (
    "baryon_number",
    "charge",
    "lepton_number",
    "momentum_x", "momentum_y", "momentum_z",
    "angular_momentum_x", "angular_momentum_y", "angular_momentum_z",
    "energy_kinetic",
    "energy_potential",
    "energy_internal",
    "energy_radiation",
)


class Ledger:
    """One reading of the conserved quantities of a state."""

    def __init__(self, values):
        missing = set(PARTS) - set(values)
        if missing:
            raise ValueError("the ledger is missing %s" % ", ".join(sorted(missing)))
        self.values = {k: float(values[k]) for k in PARTS}

    def __getitem__(self, part):
        return self.values[part]

    @property
    def energy_total(self):
        """Summed in 64-bit from the parts, never accumulated as a running total."""
        return math.fsum(self.values[k] for k in PARTS if k.startswith("energy_"))

    @classmethod
    def of(cls, state, potential_energy=0.0):
        """Read the ledger off a state.

        `potential_energy` comes from the plugin that produced the force, because
        only that plugin knows the law it belongs to. The engine asks for it and
        records it; it does not compute it.
        """
        n = len(state)
        kinetic = []
        for i in range(n):
            m = state.mass[i]
            kinetic.append((state.px[i] ** 2 + state.py[i] ** 2 + state.pz[i] ** 2)
                           / (2.0 * m))
        lx, ly, lz = [], [], []
        for i in range(n):
            x, y, z = state.position(i)
            lx.append(y * state.pz[i] - z * state.py[i])
            ly.append(z * state.px[i] - x * state.pz[i])
            lz.append(x * state.py[i] - y * state.px[i])
        # Baryon number, charge and lepton number are carried by the composition,
        # which has no species table yet (T-0004). Until it has one they are zero,
        # and that is recorded as zero rather than left out: a part that is not
        # yet computed must still be visible in the ledger, or its absence is
        # mistaken for conservation.
        return cls({
            "baryon_number": 0.0,
            "charge": 0.0,
            "lepton_number": 0.0,
            "momentum_x": math.fsum(state.px),
            "momentum_y": math.fsum(state.py),
            "momentum_z": math.fsum(state.pz),
            "angular_momentum_x": math.fsum(lx),
            "angular_momentum_y": math.fsum(ly),
            "angular_momentum_z": math.fsum(lz),
            "energy_kinetic": math.fsum(kinetic),
            "energy_potential": float(potential_energy),
            "energy_internal": math.fsum(state.internal_energy),
            "energy_radiation": math.fsum(state.radiation_energy),
        })

    def drift_from(self, first, scale=None):
        """How far each part has moved from an earlier reading.

        Returned relative to `scale` where a scale is given, otherwise relative to
        the earlier value, and absolutely where the earlier value is zero. A part
        that starts at zero has no relative drift to report, and reporting one
        would be a division by nothing.
        """
        out = {}
        for part in PARTS:
            moved = self.values[part] - first.values[part]
            divisor = scale if scale is not None else abs(first.values[part])
            out[part] = moved / divisor if divisor else moved
        return out

    def worst_drift_from(self, first, scale=None):
        """The largest absolute drift of any part, and which part it was."""
        drift = self.drift_from(first, scale)
        part = max(drift, key=lambda k: abs(drift[k]))
        return part, drift[part]

    def report(self):
        """One line per part, for the engine's output."""
        width = max(len(p) for p in PARTS)
        lines = ["%-*s  %+.17e" % (width, p, self.values[p]) for p in PARTS]
        lines.append("%-*s  %+.17e" % (width, "energy_total", self.energy_total))
        return "\n".join(lines)
