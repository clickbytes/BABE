#!/usr/bin/env python3
"""I-0014 / Q-0009: how well does a liquid-drop formula reproduce the measured
nuclear binding energies of the AME2020 table, and where does it stop?

    B(Z, N) = aV A - aS A^(2/3) - aC Z(Z-1) A^(-1/3) - aA (N-Z)^2 / A
              + aP d A^(-1/2)

with A = Z + N, d = +1 for even Z and even N, -1 for odd Z and odd N, 0 for odd
A. Linear in the five coefficients, fitted by unweighted least squares on the
total binding energy in MeV. Only experimental values enter: a `#` in the
table's binding-energy field marks an estimated value and a `*` one that is not
calculable; both are left out of every fit and every residual.

The input is `external/ame2020/mass_1.mas20.txt` (S-0021; see data/inputs.tsv),
checked against its SHA-256 before it is read. Standard library only.

    python analysis/binding_energy.py            the fit and the comparison
    python analysis/binding_energy.py --self-test
"""

import argparse
import hashlib
import math
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PATH = os.path.join(ROOT, "external", "ame2020", "mass_1.mas20.txt")
SHA256 = "e8599c6d7f724fac91934e59f1b9de8fb8f63e820f4b39456b790665ed2a3307"

NEUTRON_MAGIC = (20, 28, 50, 82, 126)
PROTON_MAGIC = (20, 28, 50, 82)
NAMES = ("aV", "aS", "aC", "aA", "aP")


def parse_line(line):
    """One data row of the table: (Z, N, A, element, B/A in keV or None,
    uncertainty in keV or None, experimental). Returns None for a line that is
    not a data row. Fixed columns: a1,i3,i5,i5,i5,1x,a3,a4,1x,f14.6,f12.6,f13.5,
    1x,f10.5."""
    if len(line) < 78:
        return None
    try:
        n, z, a = int(line[4:9]), int(line[9:14]), int(line[14:19])
    except ValueError:
        return None
    if n + z != a:
        return None
    field = line[54:67].strip()
    unc = line[68:78].strip()
    element = line[20:23].strip()
    if "#" in field or "*" in field or not field:
        return (z, n, a, element, None, None, False)
    try:
        return (z, n, a, element, float(field), float(unc.replace("#", ".")), True)
    except ValueError:
        return (z, n, a, element, None, None, False)


def load(path=DEFAULT_PATH, check=True):
    if check:
        with open(path, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        if digest != SHA256:
            raise SystemExit("%s has SHA-256 %s, not the recorded %s: a different input" % (path, digest, SHA256))
    rows = []
    with open(path, encoding="ascii", errors="replace") as f:
        for line in f:
            r = parse_line(line.rstrip("\n"))
            if r is not None:
                rows.append(r)
    return rows


def experimental(rows):
    """Nuclides with a measured binding energy: dicts with total B in MeV."""
    out = []
    for z, n, a, el, ba, unc, ok in rows:
        if ok and a >= 2:
            out.append({"z": z, "n": n, "a": a, "el": el,
                        "b": a * ba / 1000.0, "ba": ba / 1000.0, "ub": a * unc / 1000.0})
    return out


def pairing(z, n):
    if z % 2 == 0 and n % 2 == 0:
        return 1.0
    if z % 2 == 1 and n % 2 == 1:
        return -1.0
    return 0.0


def design(z, n):
    a = z + n
    return [a, -a ** (2.0 / 3.0), -z * (z - 1) / a ** (1.0 / 3.0),
            -(n - z) ** 2 / a, pairing(z, n) / math.sqrt(a)]


def formula(coef, z, n):
    return sum(c * x for c, x in zip(coef, design(z, n)))


def solve(matrix, vector):
    """Gaussian elimination with partial pivoting."""
    m = len(vector)
    aug = [row[:] + [vector[i]] for i, row in enumerate(matrix)]
    for col in range(m):
        piv = max(range(col, m), key=lambda r: abs(aug[r][col]))
        aug[col], aug[piv] = aug[piv], aug[col]
        for r in range(col + 1, m):
            f = aug[r][col] / aug[col][col]
            for c in range(col, m + 1):
                aug[r][c] -= f * aug[col][c]
    x = [0.0] * m
    for r in range(m - 1, -1, -1):
        x[r] = (aug[r][m] - sum(aug[r][c] * x[c] for c in range(r + 1, m))) / aug[r][r]
    return x


def fit(nuclides):
    ata = [[0.0] * 5 for _ in range(5)]
    atb = [0.0] * 5
    for d in nuclides:
        x = design(d["z"], d["n"])
        for i in range(5):
            atb[i] += x[i] * d["b"]
            for j in range(5):
                ata[i][j] += x[i] * x[j]
    return solve(ata, atb)


def rms(values):
    return math.sqrt(sum(v * v for v in values) / len(values))


def residuals(coef, nuclides):
    return [d["b"] - formula(coef, d["z"], d["n"]) for d in nuclides]


def shell_contrast(coef, nuclides, key, magic):
    """For each magic number m: mean residual at key == m minus the mean over
    2 <= |key - m| <= 4, and the counts of both."""
    res = {}
    for m in magic:
        at = [d["b"] - formula(coef, d["z"], d["n"]) for d in nuclides if d[key] == m]
        near = [d["b"] - formula(coef, d["z"], d["n"]) for d in nuclides if 2 <= abs(d[key] - m) <= 4]
        if at and near:
            res[m] = (statistics.fmean(at) - statistics.fmean(near), len(at), len(near))
        else:
            res[m] = (float("nan"), len(at), len(near))
    return res


def report(path=DEFAULT_PATH):
    rows = load(path)
    nuc = experimental(rows)
    fit16 = [d for d in nuc if d["a"] >= 16]
    fit60 = [d for d in nuc if d["a"] >= 60]
    print("table rows: %d; experimental binding energies with A >= 2: %d; A >= 16: %d; A >= 60: %d" % (
        len(rows), len(nuc), len(fit16), len(fit60)))
    c16, c60 = fit(fit16), fit(fit60)
    r16 = residuals(c16, fit16)
    print("\nFit A >= 16 (MeV):  " + "  ".join("%s=%.3f" % (k, v) for k, v in zip(NAMES, c16)))
    print("Fit A >= 60 (MeV):  " + "  ".join("%s=%.3f" % (k, v) for k, v in zip(NAMES, c60)))
    print("\n1. RMS residual of total B, A >= 16 fit over A >= 16: %.3f MeV" % rms(r16))
    print("   mean uncertainty of the table's total B in that set: %.5f MeV" % statistics.fmean(d["ub"] for d in fit16))

    print("\n3. Shell contrast (table - formula at m, minus the same over 2 <= |x - m| <= 4), A >= 16 fit:")
    sn = shell_contrast(c16, fit16, "n", NEUTRON_MAGIC)
    sp = shell_contrast(c16, fit16, "z", PROTON_MAGIC)
    for m, (v, a, b) in sn.items():
        print("   N = %3d: %+7.3f MeV  (%d at, %d near)" % (m, v, a, b))
    for m, (v, a, b) in sp.items():
        print("   Z = %3d: %+7.3f MeV  (%d at, %d near)" % (m, v, a, b))
    nn = sum(1 for v, _, _ in sn.values() if v > 0.5)
    npz = sum(1 for v, _, _ in sp.values() if v > 0.5)
    print("   above 0.5 MeV: %d of %d neutron, %d of %d proton" % (nn, len(sn), npz, len(sp)))

    best = max(nuc, key=lambda d: d["ba"])
    fbest = max(nuc, key=lambda d: formula(c16, d["z"], d["n"]) / d["a"])
    print("\n4. Maximum B/A: table %s-%d (%.4f MeV); formula over the same nuclides %s-%d (A = %d)" % (
        best["el"], best["a"], best["ba"], fbest["el"], fbest["a"], fbest["a"]))

    lo = [r for d, r in zip(fit16, r16) if 16 <= d["a"] <= 40]
    hi = [r for d, r in zip(fit16, r16) if 100 <= d["a"] <= 250]
    r60 = residuals(c60, fit60)
    print("\n5. RMS 16 <= A <= 40: %.3f MeV; 100 <= A <= 250: %.3f MeV" % (rms(lo), rms(hi)))
    print("   A >= 60 fit over its own set: %.3f MeV; A >= 16 fit over A >= 16: %.3f MeV" % (rms(r60), rms(r16)))
    print("   A >= 16 fit over A >= 60: %.3f MeV" % rms([r for d, r in zip(fit16, r16) if d["a"] >= 60]))

    light = [d for d in nuc if 2 <= d["a"] <= 15]
    rel = [abs(formula(c16, d["z"], d["n"]) - d["b"]) / d["b"] for d in light]
    print("\n6. Light nuclei 2 <= A <= 15 (%d): median |B_formula - B_table| / B_table = %.3f" % (
        len(light), statistics.median(rel)))

    print("\nSelected nuclides (A >= 16 fit): table B, formula B, residual, residual in units of the table's uncertainty")
    for el, a in (("H", 2), ("He", 4), ("C", 12), ("O", 16), ("Ca", 40), ("Fe", 56), ("Ni", 62), ("Sn", 120), ("Pb", 208), ("U", 238)):
        d = next((x for x in nuc if x["el"] == el and x["a"] == a), None)
        if d:
            f = formula(c16, d["z"], d["n"])
            print("   %s-%d: %9.3f  %9.3f  %+8.3f MeV  %9.0f sigma" % (el, a, d["b"], f, d["b"] - f, abs(d["b"] - f) / d["ub"]))
    print("   median |residual| / table uncertainty over A >= 16: %.0f" % statistics.median(
        abs(r) / d["ub"] for d, r in zip(fit16, r16)))

    print("\nRange where the A >= 16 fit's relative residual |res| / B is below 1%%, by mass band:")
    for a0, a1 in ((16, 30), (31, 60), (61, 100), (101, 160), (161, 250)):
        band = [(abs(r) / d["b"]) for d, r in zip(fit16, r16) if a0 <= d["a"] <= a1]
        if band:
            print("   A %3d-%3d: median %.4f, share below 1%%: %.3f, n = %d" % (
                a0, a1, statistics.median(band), sum(1 for x in band if x < 0.01) / len(band), len(band)))


# A small embedded sample for the self-test: rows copied from the table.
SAMPLE = [
    "0  1    1    0    1  n         8071.31806     0.00044       0.0        0.0     B-    782.3470     0.0004    1 008664.91590     0.00047",
    "   0    2    2    4 He         2424.91587     0.00015    7073.9156     0.0002  B- -22898.2740   212.1320    4 002603.25413     0.00016",
    "  -3    0    3    3 Li  -pp   28667#       2000#        -2267#       667#      B-      *                    3 030775#       2147#",
    "   4   30   26   56 Fe       -60607.163       0.268      8790.3563     0.0048  B-  -4566.6455     0.4104   55 934935.537       0.287",
]


def self_test():
    rows = [parse_line(s) for s in SAMPLE]
    assert rows[0][:3] == (0, 1, 1) or rows[0][:3] == (0, 1, 1), rows[0]
    assert rows[1][:3] == (2, 2, 4) and rows[1][4] == 7073.9156 and rows[1][6]
    assert rows[2][6] is False and rows[2][4] is None            # estimated: excluded
    z, n, a, el, ba, unc, ok = rows[3]
    assert (z, n, a, el) == (26, 30, 56, "Fe") and abs(ba - 8790.3563) < 1e-9 and ok
    assert parse_line("not a data row") is None
    # Pairing sign and the design row.
    assert pairing(26, 30) == 1.0 and pairing(7, 7) == -1.0 and pairing(26, 31) == 0.0
    # The fit recovers coefficients it generated, exactly.
    true = [15.8, 18.3, 0.714, 23.2, 12.0]
    grid = [{"z": z, "n": n, "a": z + n, "b": formula(true, z, n)}
            for z in range(8, 90, 3) for n in range(8, 140, 4)]
    got = fit(grid)
    assert all(abs(g - t) < 1e-7 for g, t in zip(got, true)), got
    # Solve a known 2x2.
    assert all(abs(x - y) < 1e-12 for x, y in zip(solve([[2.0, 1.0], [1.0, 3.0]], [3.0, 5.0]), [0.8, 1.4]))
    # Fe-56 under the true-coefficient formula is a plausible binding energy.
    assert 450 < formula(true, 26, 30) < 540
    # A file with a different checksum is refused.
    import tempfile
    with tempfile.NamedTemporaryFile("w", delete=False, suffix=".txt") as f:
        f.write("x")
        name = f.name
    try:
        load(name)
        raise AssertionError("a wrong checksum was accepted")
    except SystemExit:
        pass
    finally:
        os.unlink(name)
    print("self-test ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--path", default=DEFAULT_PATH)
    args = ap.parse_args()
    if args.self_test:
        self_test()
    else:
        report(args.path)
