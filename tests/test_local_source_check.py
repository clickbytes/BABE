"""The comparison that refuted C-0015 and C-0016, checked on every run of the
suite. A claim refuted by a script needs that script to keep saying so.

Standard library only, like the rest of the suite.
"""

import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "analysis", "local_source_check.py")

sys.path.insert(0, os.path.join(ROOT, "analysis"))
import local_source_check as lsc  # noqa: E402


class SelfTest(unittest.TestCase):
    def test_script_self_test_passes_in_a_subprocess(self):
        done = subprocess.run([sys.executable, SCRIPT, "--self-test"],
                              capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("every check passed", done.stdout)

    def test_the_report_runs(self):
        done = subprocess.run([sys.executable, SCRIPT],
                              capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("ends it: True", done.stdout)


class TheComparisonCanFail(unittest.TestCase):
    """A comparison that cannot fail is not a test. Break each input and see."""

    def test_c0015_no_longer_ends_if_neither_measurement_is_isotropic(self):
        kept_recession = lsc.RECESSION_LAW_ISOTROPIC
        kept_cmb = lsc.CMB_ANISOTROPY
        try:
            lsc.RECESSION_LAW_ISOTROPIC = False
            lsc.CMB_ANISOTROPY = 0.5  # far above the claim's own threshold
            self.assertFalse(lsc.ends_c0015())
        finally:
            lsc.RECESSION_LAW_ISOTROPIC = kept_recession
            lsc.CMB_ANISOTROPY = kept_cmb
        self.assertTrue(lsc.ends_c0015())

    def test_c0016_no_longer_ends_if_neither_measurement_fires(self):
        kept_dilation = lsc.SUPERNOVA_TIME_DILATION_DETECTED
        kept_spectrum = lsc.CMB_SPECTRUM_DEVIATION_PPM
        try:
            lsc.SUPERNOVA_TIME_DILATION_DETECTED = False
            lsc.CMB_SPECTRUM_DEVIATION_PPM = 1e6  # far above threshold
            self.assertFalse(lsc.ends_c0016())
        finally:
            lsc.SUPERNOVA_TIME_DILATION_DETECTED = kept_dilation
            lsc.CMB_SPECTRUM_DEVIATION_PPM = kept_spectrum
        self.assertTrue(lsc.ends_c0016())

    def test_cmb_anisotropy_derived_from_s0007_matches_the_known_figure(self):
        self.assertAlmostEqual(lsc.CMB_ANISOTROPY, 1.1e-5, delta=0.3e-5)


if __name__ == "__main__":
    unittest.main()
