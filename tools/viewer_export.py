"""Export a droplet trajectory for the interactive 3D viewer (docs/viewer/).

Reads the real LAMMPS frames of one run: the equilibration dump (all atoms, the droplet
settling from its starting block) and the production render dump. Writes
  <out>/<name>.bin   int16 x, y, z per atom per frame (0.01 A steps from the box corner)
  <out>/<name>.json  atom kinds, frame times, box, and the fitted contact-angle circle
The droplet is centred once (on the last frame) so the surface stays still; x and y are
wrapped into the periodic box. Positions are never smoothed or altered otherwise.

  python -m tools.viewer_export runs/B_ch3_s1 runs/B_f8h_s1 --names water_ch3 water_f8h
"""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
KIND = {"OW": 0, "HW": 1, "CT2": 2, "CT3": 2, "CB": 2, "CF2": 2, "CF3": 2,
        "HC": 3, "HT": 3, "HB": 3, "F": 4, "FT": 4, "LC3": 5, "LC2": 5, "LH3": 6, "LH2": 6}
KIND_NAMES = ["water O", "water H", "coating C", "coating H", "F", "oil C", "oil H"]
SCALE = 100.0  # int16 units per angstrom


def frames(path: Path, every: int = 1):
    from tools.contact_angle import read_dump
    for k, (step, box, data, cols) in enumerate(read_dump(path)):
        if k % every == 0:
            yield step, box, data[:, cols.index("type")].astype(int), data[:, [cols.index(c) for c in "xyz"]]


def export(run: Path, name: str, out: Path, settle_every: int = 2, render_every: int = 1) -> dict:
    meta = json.loads((run / "system.json").read_text())
    p = meta["protocol"]
    names = {v: k for k, v in meta["lammps"]["atom_types"].items()}
    dt_ps = p["timestep"] / 1000.0
    seq = [(step * dt_ps, box, t, x) for step, box, t, x in frames(run / "dump_settle.lammpstrj", settle_every)]
    t_equil = p["n_equil"] * dt_ps
    seq += [(t_equil + step * dt_ps, box, t, x) for step, box, t, x in
            frames(run / "dump_render.lammpstrj", render_every) if step > 0]
    _, box, types, last = seq[-1]
    lx, ly = box[0, 1] - box[0, 0], box[1, 1] - box[1, 0]
    kinds = np.array([KIND[names[t]] for t in types], np.uint8)
    liquid = np.isin(kinds, [0, 5])
    ang = 2 * np.pi * (last[liquid, 0] - box[0, 0]) / lx
    cx = box[0, 0] + lx * (np.arctan2(np.sin(ang).mean(), np.cos(ang).mean()) % (2 * np.pi)) / (2 * np.pi)

    def place(x):
        x = x.copy()
        x[:, 0] = (x[:, 0] - cx + lx / 2) % lx - lx / 2
        x[:, 1] = (x[:, 1] - box[1, 0]) % ly - ly / 2
        return x

    zlo = min(float(x[:, 2].min()) for _, _, _, x in seq)
    out.mkdir(parents=True, exist_ok=True)
    buf = []
    for _, _, t, x in seq:
        if not np.array_equal(t, types):
            raise SystemExit(f"{run}: atom order changes between frames")
        q = np.round((place(x) - np.array([-lx / 2, -ly / 2, zlo])) * SCALE)
        if q.max() > 32767 or q.min() < 0:
            raise SystemExit(f"{run}: coordinates out of int16 range")
        buf.append(q.astype("<i2"))
    (out / f"{name}.bin").write_bytes(np.stack(buf).tobytes())

    # contact-angle circle from the analysis code, on the same (centred) frame of reference
    from tools.contact_angle import measure, surface_height
    probe = kinds == (0 if (kinds == 0).any() else 5)
    prod = [place(x) for tt, _, _, x in seq if tt >= t_equil]
    z0 = surface_height(run / "dump_surface.lammpstrj")
    res = measure([f[probe, 0] for f in prod], [f[probe, 2] for f in prod], lx, ly, z0)
    info = {"name": name, "run": run.name, "surface": meta.get("surface"), "liquid": meta.get("liquid", "water"),
            "n_atoms": int(len(kinds)), "n_frames": len(seq), "scale": SCALE,
            "origin": [-lx / 2, -ly / 2, zlo], "box": [lx, ly, float(box[2, 1] - box[2, 0])],
            "times_ps": [round(float(tt), 2) for tt, _, _, _ in seq], "t_equil_ps": t_equil,
            "kinds": base64.b64encode(kinds.tobytes()).decode(), "kind_names": KIND_NAMES,
            "angle": {"deg": res.angle_deg, "centre_x": res.circle_xc, "centre_z": res.circle_zc,
                      "radius": res.circle_r, "z_surface": z0, "fit_rms_A": res.fit_rms_A,
                      "note": "circle fitted to the production frames by tools/contact_angle.py"}}
    (out / f"{name}.json").write_text(json.dumps(info))
    return info


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--names", nargs="+", required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "viewer" / "data")
    ap.add_argument("--settle-every", type=int, default=2)
    a = ap.parse_args(argv)
    for run, name in zip(a.runs, a.names):
        i = export(run, name, a.out, a.settle_every)
        size = (a.out / f"{name}.bin").stat().st_size / 1e6
        print(f"{name}: {i['n_atoms']} atoms x {i['n_frames']} frames, {size:.1f} MB, angle {i['angle']['deg']:.1f}")


if __name__ == "__main__":
    main()
