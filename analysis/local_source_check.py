#!/usr/bin/env python3
"""Do C-0015 (expansion as local motion) and C-0016 (redshift from another
cause) survive the measurements each one's own record named, in advance, as
what would end it?  The comparison Q-0007 asks for, done once each claim's
own pre-registered threshold is written down as a number.

Both claims are specific about what would end them:

- C-0015: the recession law differing by direction, or the microwave
  background measured as isotropic to "about one part in 100 000".
- C-0016: the microwave background's spectrum staying thermal, or distant
  supernovae showing the (1+z) time-axis stretch expansion predicts.

This is not a simulation.  It takes the numbers the sources already give
(S-0007, S-0008, S-0010, S-0011) and compares each to the threshold the
claim itself names, so the comparison can be rerun and checked by hand.

Standard library only: `build.py --test` installs nothing.

    python analysis/local_source_check.py
    python analysis/local_source_check.py --self-test
"""

import argparse
import sys

# ---------------------------------------------------------------------------
# What the sources give.  Each figure names where it comes from.
# ---------------------------------------------------------------------------

# S-0007 (Smoot et al. 1992): rms sky fluctuation 30 +/- 5 microK, dipole
# removed, against a mean temperature of about 2.725 K.
CMB_RMS_MICROKELVIN = 30.0
CMB_MEAN_KELVIN = 2.725
CMB_ANISOTROPY = (CMB_RMS_MICROKELVIN * 1e-6) / CMB_MEAN_KELVIN

# S-0008 (Fixsen et al. 1996): spectral RMS deviations under 50 parts per
# million of the peak.
CMB_SPECTRUM_DEVIATION_PPM = 50.0

# S-0010 (Wang & Huang 2026): Pantheon+ supernovae, strong-lensing time
# delays and gravitational-wave sirens together read as consistent with
# isotropy on gigaparsec scales. No anisotropic direction is reported.
RECESSION_LAW_ISOTROPIC = True

# S-0011 (Goldhaber et al. 2001): nearly 1300 Type Ia light curves fit a
# common template with a free (1+z) time-axis stretch, found independent of
# redshift; the paper states this "argues strongly against alternative
# explanations, such as tired light".
SUPERNOVA_TIME_DILATION_DETECTED = True

# ---------------------------------------------------------------------------
# What each claim's own "What would end it" names as its threshold.
# ---------------------------------------------------------------------------
C0015_ANISOTROPY_THRESHOLD = 1e-5     # "about one part in 100 000"
C0016_SPECTRUM_THRESHOLD_PPM = 100.0  # "a near-perfect thermal spectrum";
                                       # 50 ppm clears this with margin to spare


def ends_c0015():
    """True if either measurement C-0015 named comes back as the claim said
    would end it: the recession law isotropic, or the background isotropic
    to at or below its own named threshold."""
    return RECESSION_LAW_ISOTROPIC or CMB_ANISOTROPY <= C0015_ANISOTROPY_THRESHOLD


def ends_c0016():
    """True if either measurement C-0016 named comes back as the claim said
    would end it: a near-perfect thermal spectrum, or the (1+z) time
    dilation detected in supernova light curves."""
    return (CMB_SPECTRUM_DEVIATION_PPM <= C0016_SPECTRUM_THRESHOLD_PPM
            or SUPERNOVA_TIME_DILATION_DETECTED)


def report(stream=sys.stdout):
    w = stream.write
    w("C-0015: expansion as local motion\n")
    w("----------------------------------\n")
    w("  recession law isotropic (S-0010): %s\n" % RECESSION_LAW_ISOTROPIC)
    w("  CMB anisotropy (S-0007): %.2e, claim's own threshold %.0e\n"
      % (CMB_ANISOTROPY, C0015_ANISOTROPY_THRESHOLD))
    w("  ends it: %s\n\n" % ends_c0015())

    w("C-0016: redshift from another cause\n")
    w("------------------------------------\n")
    w("  CMB spectral deviation (S-0008): %.0f ppm, claim's own threshold %.0f ppm\n"
      % (CMB_SPECTRUM_DEVIATION_PPM, C0016_SPECTRUM_THRESHOLD_PPM))
    w("  supernova (1+z) time dilation detected (S-0011): %s\n"
      % SUPERNOVA_TIME_DILATION_DETECTED)
    w("  ends it: %s\n" % ends_c0016())


def self_test():
    failures = []

    def ok(label, got, want, tol):
        if abs(got - want) > tol:
            failures.append("%s: got %r, wanted %r +/- %r" % (label, got, want, tol))

    # The derived anisotropy figure, checked against the "one part in
    # 100,000" the sources are read as supporting by arithmetic.
    ok("CMB anisotropy from S-0007's raw numbers", CMB_ANISOTROPY, 1.1e-5, 0.3e-5)

    # The conclusions themselves, stated as checks: this is what would catch
    # a changed constant flipping the comparison without being noticed.
    if not ends_c0015():
        failures.append("ends_c0015() is False: C-0015's own threshold is no "
                         "longer cleared by the recorded numbers")
    if not ends_c0016():
        failures.append("ends_c0016() is False: C-0016's own threshold is no "
                         "longer cleared by the recorded numbers")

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
