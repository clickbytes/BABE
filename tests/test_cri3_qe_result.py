import unittest
from decimal import Decimal
from pathlib import Path

from analysis.cri3_qe_result import QEParseError, parse_scf


def block(upper=(Decimal("-2.5"), Decimal("-2.4"))):
    moments = {1: Decimal("2.5"), 2: Decimal("2.4"), 9: upper[0], 10: upper[1]}
    rows = (f"     atom{i:4d} (R=0.413)  charge=  6.9936  magn={moments.get(i, Decimal(0)):8.4f}"
            for i in range(1, 17))
    return "\n     Magnetic moment per site  (integrated on atomic sphere of radius R)\n" + "\n".join(rows) + "\n"


def fake_log(upper=(Decimal("-2.5"), Decimal("-2.4"))):
    """Artificial numbers and atom block, in the observed 7.6 log order."""
    return (
        "     Program PWSCF v.7.6 starts\n"
        + block((Decimal("2.5"), Decimal("2.4")))
        + "\n     Self-consistent Calculation\n\n"
        + "     iteration #  1     ecut=    50.00 Ry     beta= 0.70\n"
        + "     estimated scf accuracy    <       0.00372601 Ry\n"
        + "     iteration #  2     ecut=    50.00 Ry     beta= 0.70\n"
        + block(upper)
        + "\n     End of self-consistent calculation\n"
        + "\n!    total energy              =    -1372.81905599 Ry\n"
        + "     estimated scf accuracy    <        3.0D-9 Ry\n"
        + "     internal energy E=F+TS    =    -1372.80360246 Ry\n"
        + "\n     convergence has been achieved in   2 iterations\n"
        + "\n=------------------------------------------------------------------------------=\n"
        + "   JOB DONE.\n"
        + "=------------------------------------------------------------------------------=\n"
    )


class QEParserTest(unittest.TestCase):
    def parse(self, text, exit_code=0):
        return parse_scf(text, exit_code=exit_code, cr_layers=((1, 2), (9, 10)),
                         min_abs_cr_moment=Decimal("1"))

    def test_picks_separate_energies_and_the_final_not_seed_order(self):
        result = self.parse(fake_log())
        self.assertEqual(result.final_order, "antiparallel")
        self.assertEqual(result.site_moments_bohr[1], Decimal("2.5"))
        self.assertEqual(result.site_moments_bohr[9], Decimal("-2.5"))
        self.assertEqual(result.tagged_total_energy_ry, Decimal("-1372.81905599"))
        self.assertEqual(result.internal_energy_ry, Decimal("-1372.80360246"))
        self.assertEqual(result.estimated_scf_accuracy_ry, Decimal("3.0e-9"))

    def test_reads_real_qe76_format_without_a_materials_score(self):
        fixture = Path(__file__).with_name("fixtures") / "qe76-h16-format.txt"
        result = parse_scf(fixture.read_text(encoding="utf-8"), exit_code=0,
                           cr_layers=((1, 2), (9, 10)), min_abs_cr_moment=Decimal("1"),
                           require_internal=True)
        self.assertEqual(len(result.site_moments_bohr), 16)
        self.assertIsNotNone(result.internal_energy_ry)
        self.assertTrue(result.internal_energy_ry.is_finite())
        self.assertEqual(result.final_order, "unresolved")

    def test_final_order_requires_both_sites_in_each_layer(self):
        for upper, label in [
            ((Decimal("2.5"), Decimal("2.4")), "parallel"),
            ((Decimal("1"), Decimal("2.5")), "unresolved"),
            ((Decimal("2.5"), Decimal("-2.4")), "unresolved"),
        ]:
            with self.subTest(upper=upper):
                result = self.parse(fake_log(upper))
                self.assertEqual(result.final_order, label)
                self.assertEqual(bool(result.reasons), label == "unresolved")

    def test_internal_energy_is_required_only_by_the_caller(self):
        line = "     internal energy E=F+TS    =    -1372.80360246 Ry\n"
        fixed_occupations = fake_log().replace(line, "")
        self.assertIsNone(self.parse(fixed_occupations).internal_energy_ry)
        with self.assertRaisesRegex(QEParseError, "requires the final internal"):
            parse_scf(fixed_occupations, exit_code=0, cr_layers=((1, 2), (9, 10)),
                      min_abs_cr_moment=Decimal("1"), require_internal=True)

    def test_unattributable_logs_do_not_parse(self):
        complete = fake_log()
        for label, log in {
            "dry run": "Program PWSCF v.7.6 starts\nWriting config-init\nJOB DONE.\n",
            "wrong version": complete.replace("v.7.6", "v.7.5"),
            "second banner": "Program PWSCF v.7.5 starts\n" + complete,
            "fatal error": complete.replace("JOB DONE.", "Error in routine scf\nJOB DONE."),
            "duplicate segment": complete + complete,
            "late untrusted content": complete + "unattributed job output",
            "negative error": complete.replace("3.0D-9", "-3.0D-9"),
            "truncated": complete.split("JOB DONE.")[0],
            "old site block only": complete.replace(block(), ""),
            "stale iteration": complete.replace("achieved in   2", "achieved in   3"),
            "missing site": complete.replace("atom  16", "atom  15"),
            "unconverged": complete.replace("has been achieved", "NOT achieved"),
            "wrong units": complete.replace("-1372.81905599 Ry", "-1372.81905599 eV"),
            "stale internal energy": complete.replace("JOB DONE.", "internal energy E=F+TS = -1 Ry\nJOB DONE."),
            "stale accuracy": complete.replace("JOB DONE.", "estimated scf accuracy < 1 Ry\nJOB DONE."),
        }.items():
            with self.subTest(label=label), self.assertRaises(QEParseError):
                self.parse(log)
        with self.assertRaises(QEParseError):
            self.parse(complete, exit_code=1)
