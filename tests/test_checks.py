"""Automatic checks catch injected faults (a first slice of the fault-injection benchmark)."""
import json

import numpy as np
import pytest

from tests.test_contact_angle import LX, LY, Z0, synthetic_frames
from tools.checks import run_checks


def write_dump(path, frames_x, frames_z, zbox=(0.0, 150.0)):
    with open(path, "w") as fh:
        for step, (x, z) in enumerate(zip(frames_x, frames_z)):
            fh.write(f"ITEM: TIMESTEP\n{step * 1000}\nITEM: NUMBER OF ATOMS\n{len(x)}\n")
            fh.write(f"ITEM: BOX BOUNDS pp pp ff\n0 {LX}\n0 {LY}\n{zbox[0]} {zbox[1]}\n")
            fh.write("ITEM: ATOMS id x y z\n")
            for i, (xi, zi) in enumerate(zip(x, z), 1):
                fh.write(f"{i} {xi:.3f} 1.0 {zi:.3f}\n")


def make_run(tmp_path, *, liquid_T=300.0, coating_T=300.0, complete=True, pe_drift=0.0,
             extra_vapour=0, surface_drop=0.0, theta=110, n_frames=40):
    run = tmp_path / "run"
    run.mkdir()
    fx, fz = synthetic_frames(theta, n_frames=n_frames, seed=3)
    if extra_vapour:  # molecules leaving the droplet
        rng = np.random.default_rng(1)
        fx = [np.concatenate([x, rng.uniform(0, LX, extra_vapour)]) for x in fx]
        fz = [np.concatenate([z, rng.uniform(Z0 + 60, Z0 + 75, extra_vapour)]) for z in fz]
    write_dump(run / "dump_water.lammpstrj", fx, fz)
    sx = [np.linspace(0, LX, 50)] * n_frames
    sz = [np.full(50, Z0) - surface_drop * k / (n_frames - 1) for k in range(n_frames)]
    write_dump(run / "dump_surface.lammpstrj", sx, sz)
    rows = "\n".join(f"{k * 500} {300.0} {coating_T} {liquid_T}" for k in range(100))
    (run / "temperature.dat").write_text("# step tmob tcoat tliq\n" + rows + "\n")
    thermo = "\n".join(f"{k * 500} {k} 300 300 300 {-20000.0 * (1 + pe_drift * k / 99):.3f} 9000 -11000"
                       for k in range(100))
    log = "LAMMPS (29 Aug 2024 - Update 1)\nStep Time Temp1 Temp2 Temp3 PotEng KinEng TotEng\n" + thermo + "\nLoop time of 1\n"
    if complete:
        log += "FOREVERFREE_RUN_COMPLETE\n"
    (run / "log.lammps").write_text(log)
    return run


def test_good_run_passes(tmp_path):
    out = run_checks(make_run(tmp_path))
    assert out["verdict"] == "pass", out
    assert abs(out["angle"]["angle_deg"] - 110) < 2


@pytest.mark.parametrize("fault,kwargs,check", [
    ("hot liquid", {"liquid_T": 308.0}, "temperature"),
    ("cold coating", {"coating_T": 290.0}, "temperature"),
    ("crashed", {"complete": False}, "completed"),
    ("energy drift", {"pe_drift": 0.06}, "energy"),
    ("evaporating droplet", {"extra_vapour": 400}, "droplet_intact"),
    ("peeling surface", {"surface_drop": 4.0}, "surface_intact"),
])
def test_injected_fault_is_rejected(tmp_path, fault, kwargs, check):
    out = run_checks(make_run(tmp_path, **kwargs))
    assert out["verdict"] == "reject", fault
    assert check in out["reasons"], (fault, out["reasons"])
