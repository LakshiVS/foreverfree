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
