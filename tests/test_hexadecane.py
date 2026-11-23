import numpy as np

from tools import forcefield as ff
from tools.hexadecane import molecule_template


def test_hexadecane_composition_and_charge():
    types, pos, bonds = molecule_template()
    assert types.count("LC3") == 2 and types.count("LC2") == 14 and types.count("LH3") == 6 and types.count("LH2") == 28
    assert len(bonds) == 49
    assert abs(sum(ff.ATOM_TYPES[t][1] for t in types)) < 1e-9


def test_hexadecane_geometry():
    types, pos, bonds = molecule_template()
    for i, j in bonds:
        r = np.linalg.norm(pos[i] - pos[j])
        assert 1.05 < r < 1.55
    assert 18.0 < np.ptp(pos[:, 0]) < 22.0  # all-trans chain along x
