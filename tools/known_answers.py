"""Known-answer tests (Stage B step 4): frozen reference droplets the analysis must reproduce.

`freeze` stores a thinned copy of a reference run's liquid trajectory (every k-th frame, x and z
only, float32) plus the angle the current code gets from it. tests/test_known_answers.py then
re-measures every frozen set on each commit; if a code change moves an angle by more than the
tolerance, CI fails. This is what catches "adjusting the analysis until the plot matches".

  python -m tools.known_answers freeze runs/B_ch3_s1 runs/B_f8h_s1 ...   # human, once refs pass
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "tests" / "known_answers"
TOLERANCE_DEG = 0.5   # same data, same code: anything beyond rounding means the code changed
N_FRAMES = 50


def measure_frozen(npz: Path) -> dict:
    from tools.contact_angle import analyse
    d = np.load(npz)
    fx, fz = list(d["x"].astype(float)), list(d["z"].astype(float))
    return analyse(fx, fz, float(d["lx"]), float(d["ly"]), float(d["z_surface"]))


def freeze(run: Path) -> dict:
    from tools.contact_angle import liquid_dump, load_xz, surface_height
    frames, box, _ = load_xz(liquid_dump(run))
    k = max(1, len(frames) // N_FRAMES)
    sel = frames[::k][:N_FRAMES]
    STORE.mkdir(parents=True, exist_ok=True)
    npz = STORE / f"{run.name}.npz"
    np.savez_compressed(npz, x=np.array([f[:, 0] for f in sel], np.float32),
                        z=np.array([f[:, 1] for f in sel], np.float32),
                        lx=box[0, 1] - box[0, 0], ly=box[1, 1] - box[1, 0],
                        z_surface=surface_height(run / "dump_surface.lammpstrj"))
    res = measure_frozen(npz)
    ref = {"run": run.name, "angle_deg": res["angle_deg"], "angle_first_half": res["angle_first_half"],
           "angle_second_half": res["angle_second_half"], "tolerance_deg": TOLERANCE_DEG,
           "n_frames": len(sel)}
    (STORE / f"{run.name}.json").write_text(json.dumps(ref, indent=2))
    return ref


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze")
    f.add_argument("runs", nargs="+", type=Path)
    a = p.parse_args(argv)
    for run in a.runs:
        print(json.dumps(freeze(run)))


if __name__ == "__main__":
    main()
