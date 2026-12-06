#!/usr/bin/env python3
"""Can the remnant of one first-generation star be the seed of the earliest
observed black holes?  The calculation Q-0004 asks for, and the evidence for
C-0017 and against C-0009.

It works backwards.  Rather than guess a seed and ask what it reaches, it takes
the observed mass and the observed age and asks: **what seed would have been
needed?**  That number is then compared with the masses first stars are found to
have.  Working backwards avoids the usual trap, which is to pick a seed that
gives the wanted answer.

Every assumption is set to the value most generous to C-0009, so that the result
is a floor on the seed and not an estimate of it:

- accretion at the full Eddington rate, with no interruption, from the moment the
  seed exists until the moment the object is observed;
- the seed forms as early as first stars could form, and the earliest time is
  scanned rather than assumed;
- the lowest radiative efficiency in use, which gives the fastest growth.

Nothing here is a simulation.  It is arithmetic on constants and on four
measurements, and it can be checked by hand.

Standard library only: `build.py --test` installs nothing.

    python analysis/eddington_growth.py
    python analysis/eddington_growth.py --self-test
"""

import argparse
import math
import sys

# ---------------------------------------------------------------------------
# Constants.  SI, and the 2018 CODATA values, which is more precision than this
# calculation needs; they are written out so that the result does not depend on
# a library being installed.
# ---------------------------------------------------------------------------
SIGMA_T = 6.652_458_732_1e-29   # Thomson cross-section, m^2
C_LIGHT = 2.997_924_58e8        # speed of light, m/s
G_NEWTON = 6.674_30e-11         # gravitational constant, m^3 kg^-1 s^-2
M_PROTON = 1.672_621_923_69e-27  # proton mass, kg
MYR = 3.155_693_76e13           # seconds in a megayear, Julian

# ---------------------------------------------------------------------------
# The measurements.  Each names its source record and where in the source it is.
# No figure here was estimated, remembered or rounded by hand.
# ---------------------------------------------------------------------------
OBJECTS = [
    {
        "name": "J0313-1806",
        "redshift": 7.642,
        "mass": 1.6e9,
        "mass_low": 1.2e9,          # the quoted uncertainty, 1.6 +/- 0.4
        "mass_high": 2.0e9,
        "age_myr": 670.0,           # "about 670 million years after the Big Bang"
        "eddington_ratio": None,    # the abstract gives none
        "source": "S-0001",
    },
    {
        "name": "J1504+6252",
        "redshift": 8.129,
        "mass": 10 ** 8.56,         # log10(M/Msun) = 8.56 +/- 0.43
        "mass_low": 10 ** (8.56 - 0.43),
        "mass_high": 10 ** (8.56 + 0.43),
        "age_myr": 630.0,           # "about 630 Myr after the Big Bang"
        "eddington_ratio": (0.12, 0.44),   # measured, and sub-Eddington
        "source": "S-0002",
    },
]

# The mass of a first-generation star, from a simulation and not an observation:
# no first-generation star has been observed.  S-0003 gives a characteristic mass
# of 1-10 and a simulated range of 0.1-37 solar masses.
POPIII_CHARACTERISTIC = (1.0, 10.0)
POPIII_SIMULATED_MAX = 37.0
# A black hole left by a star of mass M is lighter than M, not heavier: the rest
# is ejected.  Taking the remnant to be the whole star is therefore generous to
# C-0009 again, and it is what the comparison below does.

# Radiative efficiencies.  0.1 is the value conventionally assumed; 0.16 is
# measured by the Soltan argument (S-0004).  A lower efficiency grows a black
# hole faster, so 0.1 is the generous choice and 0.16 the measured one.
EFFICIENCIES = (0.1, 0.16)

# When the seed could first exist.  This is the one input with no measurement
# behind it, so it is scanned instead of chosen, and the result is reported as a
# function of it.  An earlier seed is more generous to C-0009.
SEED_TIMES_MYR = (100.0, 200.0, 300.0)


def salpeter_time_myr(efficiency):
    """The e-folding time of a black hole accreting at the Eddington rate, in Myr.

    From the Eddington luminosity L = 4 pi G M m_p c / sigma_T, the rate that
    luminosity implies, Mdot = L / (eta c^2), and the mass actually retained,
    (1 - eta) Mdot:

        t = eta sigma_T c / (4 pi G m_p (1 - eta))

    No source is cited because none is needed: this is four constants and the
    definition of the Eddington limit.  At eta = 0.1 it gives 50 Myr, the figure
    quoted everywhere, and the self-test checks that.
    """
    if not 0.0 < efficiency < 1.0:
        raise ValueError("radiative efficiency must lie strictly between 0 and 1")
    seconds = (efficiency * SIGMA_T * C_LIGHT) / (
        4.0 * math.pi * G_NEWTON * M_PROTON * (1.0 - efficiency)
    )
    return seconds / MYR


def e_foldings(available_myr, efficiency, eddington_ratio=1.0, duty_cycle=1.0):
    """How many times the mass can multiply by e in the time available."""
    if available_myr <= 0.0:
        return 0.0
    return (available_myr * eddington_ratio * duty_cycle) / salpeter_time_myr(efficiency)


def seed_required(final_mass, available_myr, efficiency, eddington_ratio=1.0,
                  duty_cycle=1.0):
    """The seed mass needed to reach `final_mass` in the time available."""
    return final_mass * math.exp(-e_foldings(available_myr, efficiency,
                                             eddington_ratio, duty_cycle))


def mass_reached(seed_mass, available_myr, efficiency, eddington_ratio=1.0,
                 duty_cycle=1.0):
    """The mass a seed reaches in the time available.  The inverse of the above."""
    return seed_mass * math.exp(e_foldings(available_myr, efficiency,
                                           eddington_ratio, duty_cycle))


def report(stream=sys.stdout):
    """Print the whole calculation, so that a reader can follow every step."""
    w = stream.write

    w("The e-folding time of Eddington-limited growth\n")
    w("---------------------------------------------\n")
    w("  t = eta sigma_T c / (4 pi G m_p (1 - eta)), from the constants above.\n\n")
    w("  %-24s %s\n" % ("radiative efficiency", "e-folding time"))
    for eta in EFFICIENCIES:
        w("  %-24.2f %.1f Myr\n" % (eta, salpeter_time_myr(eta)))
    w("\n  A lower efficiency grows a black hole faster, so eta = 0.1 is the\n")
    w("  assumption most generous to C-0009 and eta = 0.16 is the measured one.\n\n")

    floor = None
    for obj in OBJECTS:
        w("\n%s, z = %.3f, observed %.0f Myr after the start of the expansion\n"
          % (obj["name"], obj["redshift"], obj["age_myr"]))
        w("%s\n" % ("-" * 68))
        w("  measured mass %.2e solar masses (%.2e to %.2e), source %s\n\n"
          % (obj["mass"], obj["mass_low"], obj["mass_high"], obj["source"]))
        w("  Seed mass required, at the full Eddington rate without interruption:\n\n")
        w("  %-14s" % "seed forms at")
        for eta in EFFICIENCIES:
            w("  eta = %-18.2f" % eta)
        w("\n")
        for t0 in SEED_TIMES_MYR:
            available = obj["age_myr"] - t0
            w("  %-14s" % ("%.0f Myr" % t0))
            for eta in EFFICIENCIES:
                need = seed_required(obj["mass"], available, eta)
                w("  %-24s" % ("%.2e solar masses" % need))
                if eta == min(EFFICIENCIES) and t0 == min(SEED_TIMES_MYR):
                    if floor is None or need < floor[0]:
                        floor = (need, obj["name"], t0, eta)
            w("\n")

        lo, hi = obj["eddington_ratio"] or (None, None)
        if lo is not None:
            w("\n  The same object, at its measured Eddington ratio rather than at 1:\n")
            for ratio in (hi, lo):
                need = seed_required(obj["mass"], obj["age_myr"] - min(SEED_TIMES_MYR),
                                     min(EFFICIENCIES), eddington_ratio=ratio)
                w("    ratio %.2f, seed forms at %.0f Myr: %.2e solar masses\n"
                  % (ratio, min(SEED_TIMES_MYR), need))
            w("  Its accretion is measured as sub-Eddington, so the full rate above\n")
            w("  is an assumption about its past, not a description of its present.\n")

        w("\n  What an ordinary first star leaves, at the same generous settings:\n")
        available = obj["age_myr"] - min(SEED_TIMES_MYR)
        for label, seed in (("characteristic, %g" % POPIII_CHARACTERISTIC[0],
                             POPIII_CHARACTERISTIC[0]),
                            ("characteristic, %g" % POPIII_CHARACTERISTIC[1],
                             POPIII_CHARACTERISTIC[1]),
                            ("heaviest simulated, %g" % POPIII_SIMULATED_MAX,
                             POPIII_SIMULATED_MAX)):
            reached = mass_reached(seed, available, min(EFFICIENCIES))
            w("    %-26s reaches %.2e, short by a factor of %.0f\n"
              % (label + " solar masses", reached, obj["mass"] / reached))

    w("\n\nThe result\n")
    w("----------\n")
    need, name, t0, eta = floor
    w("  The smallest seed any of these objects can be built from is %.2e solar\n" % need)
    w("  masses (%s, seed at %.0f Myr, eta = %.2f, Eddington without pause).\n" % (name, t0, eta))
    w("  The heaviest first star in the simulated range is %g solar masses, and a\n"
      % POPIII_SIMULATED_MAX)
    w("  remnant is lighter than the star that left it.\n\n")
    w("  The required seed is larger by a factor of about %.0f.\n\n" % (need / POPIII_SIMULATED_MAX))
    w("  Every assumption above was set in favour of the ordinary remnant, so this\n")
    w("  factor is a floor.  C-0009, which says the central black hole of a galaxy\n")
    w("  grew from the remnant of one first-generation star, therefore cannot hold\n")
    w("  for these two objects.  It is not refuted for galaxies with modest central\n")
    w("  black holes and the age of the Universe to grow in: the Milky Way's own\n")
    w("  needs about %.1f e-foldings from 10 solar masses, and 13.6 Gyr allows %.0f.\n"
      % (math.log(4.3e6 / 10.0), e_foldings(13600.0, 0.1)))
    w("  What the calculation refutes is the claim as written, which is general.\n")


def self_test():
    """Checks that can fail.  Each names what it would catch."""
    failures = []

    def ok(label, got, want, tol):
        if abs(got - want) > tol:
            failures.append("%s: got %r, wanted %r +/- %r" % (label, got, want, tol))

    # The canonical figure.  Catches a wrong constant or a dropped (1 - eta).
    ok("Salpeter time at eta = 0.1", salpeter_time_myr(0.1), 50.0, 0.5)
    # Without the retention factor the same expression gives 45 Myr, which is the
    # other figure in circulation.  Catches confusion between the two.
    bare = salpeter_time_myr(0.1) * 0.9
    ok("the same without retention", bare, 45.0, 0.5)
    # Linearity in eta/(1 - eta).  Catches an algebra slip in the formula.
    ok("eta = 0.5 is nine times eta = 0.1",
       salpeter_time_myr(0.5) / salpeter_time_myr(0.1), 9.0, 0.01)
    # Growing and un-growing a seed must return it.  Catches a sign error.
    there = mass_reached(100.0, 500.0, 0.1)
    ok("round trip", seed_required(there, 500.0, 0.1), 100.0, 1e-9)
    # No time, no growth.
    ok("no time available", seed_required(1e9, 0.0, 0.1), 1e9, 1.0)
    ok("negative time available", seed_required(1e9, -50.0, 0.1), 1e9, 1.0)
    # The headline comparison, as an independent arithmetic check: 1.6e9 solar
    # masses in 570 Myr at 50.05 Myr per e-folding is 11.39 e-foldings, so the
    # seed is 1.6e9 / e^11.39.  Catches a changed input going unnoticed.
    ok("J0313-1806 needs about 1.8e4 solar masses",
       seed_required(1.6e9, 570.0, 0.1), 1.6e9 / math.exp(11.39), 2e2)
    # The conclusion itself, stated as a test: no ordinary remnant reaches either
    # object.  This is the check that would catch the conclusion being wrong.
    for obj in OBJECTS:
        reached = mass_reached(POPIII_SIMULATED_MAX,
                               obj["age_myr"] - min(SEED_TIMES_MYR), 0.1)
        if reached >= obj["mass_low"]:
            failures.append("%s: the heaviest simulated first star reaches %.2e, "
                            "which is not short of the measured %.2e; C-0017 would "
                            "no longer follow" % (obj["name"], reached, obj["mass_low"]))
    # An efficiency outside (0, 1) is an error, not a number.
    for bad in (0.0, 1.0, -0.1, 1.5):
        try:
            salpeter_time_myr(bad)
        except ValueError:
            pass
        else:
            failures.append("efficiency %r was accepted" % bad)

    for line in failures:
        print("FAIL " + line)
    if not failures:
        print("every check passed")
    return 1 if failures else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="run the checks instead of the report")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
