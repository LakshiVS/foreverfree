"""3D snapshot of a droplet run from its saved trajectory (dump_render.lammpstrj).

Plots the real atom positions of the last saved frame: water oxygens (blue),
coating carbons (grey) and fluorines (green). Hydrogens are hidden for clarity.
The droplet is centred in x across the periodic boundary.

  python -m tools.render3d runs/gate_ch3 runs/gate_f8h -o results/droplets_3d.png
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

STYLE = {  # type name -> (colour, size, alpha)
    "OW": ("#1f5fbf", 14, 0.85), "MW": ("#1f5fbf", 14, 0.85),
    "CT2": ("#555555", 5, 0.9), "CT3": ("#555555", 5, 0.9), "CB": ("#555555", 5, 0.9),
    "CF2": ("#555555", 5, 0.9), "CF3": ("#555555", 5, 0.9),
    "F": ("#38a169", 7, 0.9), "FT": ("#38a169", 7, 0.9),
}


def last_frame(path: Path):
    lines = path.read_text().splitlines()
    starts = [i for i, l in enumerate(lines) if l.startswith("ITEM: TIMESTEP")]
    i = starts[-1]
    step = int(lines[i + 1])
    n = int(lines[i + 3])
    box = np.array([[float(v) for v in lines[i + 5 + k].split()[:2]] for k in range(3)])
    cols = lines[i + 8].split()[2:]
    data = np.array([[float(v) for v in l.split()] for l in lines[i + 9:i + 9 + n]])
    get = {c: data[:, j] for j, c in enumerate(cols)}
    return step, box, get["type"].astype(int), np.c_[get["x"], get["y"], get["z"]]


def draw(ax, run: Path, title: str):
    meta = json.loads((run / "system.json").read_text())
    names = {v: k for k, v in meta["lammps"]["atom_types"].items()}
    step, box, types, xyz = last_frame(run / "dump_render.lammpstrj")
    lx, ly = box[0, 1] - box[0, 0], box[1, 1] - box[1, 0]
    xyz[:, 0] = box[0, 0] + (xyz[:, 0] - box[0, 0]) % lx
    xyz[:, 1] = box[1, 0] + (xyz[:, 1] - box[1, 0]) % ly
    tname = np.array([names[t] for t in types])
    water = np.isin(tname, ["OW", "MW"])
    # centre the droplet in x (circular mean over the periodic box)
    ang = 2 * np.pi * (xyz[water, 0] - box[0, 0]) / lx
    cx = box[0, 0] + lx * (np.arctan2(np.sin(ang).mean(), np.cos(ang).mean()) % (2 * np.pi)) / (2 * np.pi)
    xyz[:, 0] = (xyz[:, 0] - cx + lx / 2) % lx - lx / 2
    ztop = xyz[np.isin(tname, ["CT3", "CF3"]), 2].max() if np.isin(tname, ["CT3", "CF3"]).any() else 0
    for name, (c, s, a) in STYLE.items():
        m = tname == name
        if name in ("OW", "MW"):
            m &= xyz[:, 2] < ztop + 70  # drop stray vapour molecules high above
        if m.any():
            ax.scatter(xyz[m, 0], xyz[m, 1], xyz[m, 2], c=c, s=s, alpha=a, linewidths=0, depthshade=True)
    zlo = xyz[~water, 2].min()
    ax.set_box_aspect((lx, ly, ztop + 60 - zlo))
    ax.set_xlim(-lx / 2, lx / 2); ax.set_ylim(box[1, 0], box[1, 1]); ax.set_zlim(zlo, ztop + 60)
    ax.view_init(elev=12, azim=-62)
    ax.set_xlabel("x (Å)"); ax.set_ylabel("y (Å)"); ax.set_zlabel("z (Å)")
    ang_file = run / "contact_angle.json"
    if ang_file.exists():
        r = json.loads(ang_file.read_text())
        title += f"\nθ = {r['angle_deg']:.1f} ± {r['angle_err_deg']:.1f}°"
    ax.set_title(title + f"  (frame at step {step:,})", fontsize=11)


def main(argv=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("runs", nargs="+", type=Path)
    p.add_argument("--titles", nargs="*")
    p.add_argument("-o", "--out", type=Path, default=Path("results/droplets_3d.png"))
    a = p.parse_args(argv)
    titles = a.titles or [r.name for r in a.runs]
    fig = plt.figure(figsize=(8 * len(a.runs), 7))
    for i, (run, t) in enumerate(zip(a.runs, titles)):
        draw(fig.add_subplot(1, len(a.runs), i + 1, projection="3d"), run, t)
    fig.text(0.5, 0.02, "Real atom positions from the LAMMPS trajectory (last saved frame). "
             "Blue: water O   Grey: chain C   Green: F   (H hidden)", ha="center", fontsize=10)
    plt.tight_layout()
    fig.savefig(a.out, dpi=130)
    print(a.out)


if __name__ == "__main__":
    main()
