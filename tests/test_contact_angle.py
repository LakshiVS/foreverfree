"""S5: the contact-angle script recovers the known angle of synthetic droplets."""
import math

import numpy as np
import pytest

from tools.contact_angle import analyse, angle_from_circle, centre_periodic, fit_circle

LX, LY, Z0, RHO = 130.0, 50.0, 20.0, 0.0334


def synthetic_frames(theta_deg, area=1800.0, n_frames=60, seed=0, interface_width=2.0,
                     x_centre=40.0, layering=True):
    """Random 'oxygens' filling a circular-segment cross-section with a soft (tanh) edge."""
    rng = np.random.default_rng(seed)
    th = math.radians(theta_deg)
    # segment area A = R^2 (th - sin th cos th)
    R = math.sqrt(area / (th - math.sin(th) * math.cos(th)))
    zc = Z0 - R * math.cos(th)
    zmin, zmax = Z0, zc + R + 3 * interface_width
    xs, zs = [], []
    n_box = int(RHO * LX * LY * (zmax - zmin) * 1.0)
    for _ in range(n_frames):
        x = rng.uniform(-LX / 2, LX / 2, n_box)
        z = rng.uniform(zmin, zmax, n_box)
        y_keep = rng.uniform(0, 1, n_box)
        d = np.hypot(x, z - zc) - R                       # signed distance to the circle
        p = 0.5 * (1 - np.tanh(2 * d / interface_width))   # liquid fraction
        if layering:                                       # dense first layer near the wall
            p = p * np.where(z < Z0 + 3.0, 1.8, 1.0)
        keep = y_keep < np.clip(p, 0, 1)
        xs.append((x[keep] + x_centre) % LX)
        zs.append(z[keep])
    return xs, zs


@pytest.mark.parametrize("theta", [60, 90, 110, 120, 150])
def test_recovers_known_angle(theta):
    fx, fz = synthetic_frames(theta, seed=theta)
    res = analyse(fx, fz, LX, LY, Z0, n_blocks=5)
    assert abs(res["angle_deg"] - theta) < 2.0, res["angle_deg"]
    assert abs(res["angle_first_half"] - theta) < 3.0
    assert abs(res["angle_second_half"] - theta) < 3.0
    assert res["angle_err_deg"] < 2.0


def test_droplet_across_periodic_boundary():
    fx, fz = synthetic_frames(110, x_centre=LX - 5.0, seed=7)
    res = analyse(fx, fz, LX, LY, Z0)
    assert abs(res["angle_deg"] - 110) < 2.0


def test_circle_fit_exact():
    t = np.linspace(0.3, 2.8, 50)
    xc, zc, r, rms = fit_circle(3 + 25 * np.cos(t), -4 + 25 * np.sin(t))
    assert (abs(xc - 3), abs(zc + 4), abs(r - 25)) < (1e-6, 1e-6, 1e-6) and rms < 1e-6


def test_angle_geometry():
    assert angle_from_circle(zc=0.0, r=10.0, z_surface=0.0) == pytest.approx(90.0)
    assert angle_from_circle(zc=5.0, r=10.0, z_surface=0.0) == pytest.approx(120.0)
    assert angle_from_circle(zc=-5.0, r=10.0, z_surface=0.0) == pytest.approx(60.0)
    assert math.isnan(angle_from_circle(zc=20.0, r=10.0, z_surface=0.0))


def test_centre_periodic():
    x = np.array([128.0, 129.0, 1.0, 2.0])
    c = centre_periodic(x, 130.0)
    # 128, 129, 131 (=1), 132 (=2) are centred on 130 (=0)
    assert np.allclose(sorted(c), [-2.0, -1.0, 1.0, 2.0])
