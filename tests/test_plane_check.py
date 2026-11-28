"""PROTOCOL 0.4.7: the half-density plane sits where the water actually starts."""
import numpy as np

from tools.density_profile import crossing
from tools.plane_check import BULK, CORE_A, EDGES, core_profile


def test_gap_found_at_water_edge():
    rng = np.random.default_rng(1)
    lx, ly, z0, start = 100.0, 40.0, 10.0, 2.0
    n = int(BULK * lx * ly * 30)            # bulk-density slab 30 A thick, beginning 2 A above the plane
    frames = [np.column_stack([rng.uniform(0, lx, n), z0 + start + rng.uniform(0, 30, n)]) for _ in range(20)]
    box = np.array([[0, lx], [0, ly], [0, 100]])
    w = core_profile(frames, box, z0)
    z = 0.5 * (EDGES[1:] + EDGES[:-1])
    assert abs(crossing(z, w) - start) < 0.3
    assert 0.8 < w[(z > 10) & (z < 20)].mean() < 1.2
