"""Unit conversions from GROMACS OPLS-AA files reproduce published OPLS-AA values."""
import pytest

from tools import forcefield as ff


def test_bond_conversion():
    K, r0 = ff.BONDS[("CT", "CT")]
    assert K == pytest.approx(268.0, abs=0.1) and r0 == pytest.approx(1.529)


def test_angle_conversion():
    K, t0 = ff.ANGLES[("CT", "CT", "CT")]
    assert K == pytest.approx(58.35, abs=0.01) and t0 == pytest.approx(112.7)


def test_dihedral_conversion():
    # HC-CT-CT-HC is V3 = 0.300 kcal/mol in OPLS-AA
    assert ff.DIHEDRALS[("HC", "CT", "CT", "HC")] == pytest.approx((0.0, 0.0, 0.3, 0.0), abs=1e-4)
    # F-CT-CT-F (Watkins & Jorgensen 2001): V1 = -2.5 kcal/mol
    assert ff.DIHEDRALS[("F", "CT", "CT", "F")][0] == pytest.approx(-2.5, abs=1e-3)


def test_groups_are_neutral():
    q = {k: v[1] for k, v in ff.ATOM_TYPES.items()}
    assert q["CT3"] + 3 * q["HC"] == pytest.approx(0)
    assert q["CT2"] + 2 * q["HC"] == pytest.approx(0)
    assert q["CF3"] + 3 * q["F"] == pytest.approx(0)
    assert q["CF2"] + 2 * q["F"] == pytest.approx(0)
    assert q["OW"] + 2 * q["HW"] == pytest.approx(0)


def test_lopls_matches_paper_table2():
    from tools import forcefield as ff
    # Fourier V1..V3 published next to the RB values (kJ/mol), converted to kcal/mol
    v1, v2, v3, v4 = ff.LOPLS_CCCC
    assert abs(v1 - 2.697394 * ff.KJ) < 1e-6
    assert abs(v2 - -0.896807 * ff.KJ) < 1e-6
    assert abs(v3 - 0.74567 * ff.KJ) < 1e-6
    assert v4 == 0.0


def test_lopls_groups_neutral_and_switchable():
    from tools import forcefield as ff
    ff.use("lopls")
    q = lambda t: ff.ATOM_TYPES[t][1]
    assert abs(q("CT3") + 3 * q("HT")) < 1e-9 and abs(q("CT2") + 2 * q("HC")) < 1e-9
    assert abs(q("LC3") + 3 * q("LH3")) < 1e-9 and abs(q("LC2") + 2 * q("LH2")) < 1e-9
    assert abs(ff.ATOM_TYPES["HC"][3] - 0.110 * ff.KJ) < 1e-9
    # fluorinated dihedrals keep OPLS-AA; pure hydrocarbon ones get L-OPLS
    assert ff.dihedral_params(("CT2", "CT2", "CT2", "CT3")) == ff.LOPLS_CCCC
    assert ff.dihedral_params(("CT2", "CT2", "CF2", "CF2")) == ff.DIHEDRALS[("CT", "CT", "CT", "CT")]
    ff.use("opls")
    assert ff.ATOM_TYPES["CT2"][1] == -0.120
    assert ff.dihedral_params(("CT2", "CT2", "CT2", "CT3")) == ff.DIHEDRALS[("CT", "CT", "CT", "CT")]
    ff.use("lopls")
