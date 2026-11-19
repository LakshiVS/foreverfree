"""V4: calibrate the screening tier (mW water) against the all-atom gate angles.

The one free parameter of the mW tier is how strongly water is attracted to the
coating: every coating-mW LJ well depth is multiplied by `eps_scale`. With the
placeholder value (1.0) mW gave 141.7 deg on CH3 against 128.5 deg all-atom, so
the attraction is too weak.

Method (Young-Dupre: cos(theta) = -1 + W_adhesion / gamma, and W_adhesion grows
roughly linearly with the well depth, so cos(theta) is close to linear in eps_scale):
  1. run each gate surface at several eps_scale values (a Slurm array);
  2. fit cos(theta) = a + b * eps_scale per surface;
  3. pick ONE eps_scale for all surfaces that best matches the all-atom angles of
     the fitted surfaces (CH3 and F8H2), least squares in degrees;
  4. check: the CF3-cap surface is NOT used in the fit, so its predicted angle is
     a held-out test, and the F8H2 - CH3 difference shows whether mW keeps the ranking.

  python -m sims.calibrate build      # writes runs/v4_*/ and runs/v4_list.txt
  sbatch --array=0-11 sims/slurm/mw_array.slurm runs/v4_list.txt
  python -m sims.calibrate fit        # after the runs: results/v4_calibration.json

Held-out test (PROTOCOL.md section 2), at the fitted eps_scale, 3 seeds per surface:
  python -m sims.calibrate heldout-build   # runs/v4h_<surface>_s<seed>/, runs/v4h_list.txt
  sbatch --array=0-17 sims/slurm/mw_array.slurm runs/v4h_list.txt
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCALES = [1.25, 1.5, 1.75, 2.0]
SURFACES = ["gate_ch3", "gate_f8h", "gate_cf3"]
FIT_ON = ["gate_ch3", "gate_f8h"]  # gate_cf3 is held out as a test


def run_name(surface: str, scale: float) -> str:
    return f"v4_{surface.removeprefix('gate_')}_s{scale:.2f}".replace(".", "p")


def cmd_build(n_water: int):
    from tools.screening import main as screening_main
    names = []
    for surf in SURFACES:
        for s in SCALES:
            name = run_name(surf, s)
            screening_main([str(ROOT / "runs" / name), "--like", surf,
                            "--n-water", str(n_water), "--eps-scale", str(s)])
            names.append(f"runs/{name}")
    (ROOT / "runs" / "v4_list.txt").write_text("\n".join(names) + "\n")
    print(f"{len(names)} runs; submit with: sbatch --array=0-{len(names) - 1} "
          "sims/slurm/mw_array.slurm runs/v4_list.txt")


def measure(run_dir: Path) -> dict | None:
    from tools.contact_angle import analyse, load_xz, surface_height
    if not (run_dir / "dump_water.lammpstrj").exists():
        return None
    frames, box, _ = load_xz(run_dir / "dump_water.lammpstrj")
    lx, ly = box[0, 1] - box[0, 0], box[1, 1] - box[1, 0]
    z0 = surface_height(run_dir / "dump_surface.lammpstrj")
    res = analyse([f[:, 0] for f in frames], [f[:, 1] for f in frames], lx, ly, z0)
    (run_dir / "contact_angle.json").write_text(json.dumps(res, indent=2))
    t = run_dir / "temperature.dat"
    if t.exists():
        temps = [float(l.split()[1]) for l in t.read_text().splitlines() if l and not l.startswith("#")]
        res["mean_T"] = float(np.mean(temps))
    return res


def predict(fit: dict, scale: float) -> float:
    c = max(-1.0, min(1.0, fit["a"] + fit["b"] * scale))
    return math.degrees(math.acos(c))


def cmd_fit():
    target = json.loads((ROOT / "results" / "physics_gate.json").read_text())["runs"]
    points, fits = {}, {}
    for surf in SURFACES:
        rows = []
        for s in SCALES:
            r = measure(ROOT / "runs" / run_name(surf, s))
            if r is None or not math.isfinite(r["angle_deg"]):
                continue
            rows.append({"eps_scale": s, "angle_deg": r["angle_deg"], "angle_err_deg": r["angle_err_deg"],
                         "first_half": r["angle_first_half"], "second_half": r["angle_second_half"],
                         "mean_T": r.get("mean_T")})
        points[surf] = rows
        if len(rows) >= 2:
            x = np.array([p["eps_scale"] for p in rows])
            y = np.cos(np.radians([p["angle_deg"] for p in rows]))
            b, a = np.polyfit(x, y, 1)
            fits[surf] = {"a": float(a), "b": float(b),
                          "rms_deg": float(np.sqrt(np.mean([(predict({"a": a, "b": b}, p["eps_scale"])
                                                             - p["angle_deg"]) ** 2 for p in rows])))}
    # one global scale: least squares on the fitted surfaces, in degrees
    grid = np.linspace(min(SCALES) - 0.5, max(SCALES) + 0.5, 4001)
    use = [s for s in FIT_ON if s in fits]
    cost = sum((np.array([predict(fits[s], g) for g in grid]) - target[s]["angle_deg"]) ** 2 for s in use)
    best = float(grid[int(np.argmin(cost))])
    pred = {s: predict(fits[s], best) for s in fits}
    out = {
        "all_atom_deg": {s: target[s]["angle_deg"] for s in SURFACES},
        "points": points,
        "linear_fits_cos_theta": fits,
        "per_surface_best_scale": {s: (math.cos(math.radians(target[s]["angle_deg"])) - f["a"]) / f["b"]
                                   for s, f in fits.items()},
        "eps_scale": best,
        "fitted_on": use,
        "predicted_deg_at_eps_scale": pred,
        "error_vs_all_atom_deg": {s: pred[s] - target[s]["angle_deg"] for s in pred},
        "held_out": "gate_cf3",
        "f8h_minus_ch3": {"mW": pred.get("gate_f8h", float("nan")) - pred.get("gate_ch3", float("nan")),
                          "all_atom": target["gate_f8h"]["angle_deg"] - target["gate_ch3"]["angle_deg"]},
    }
    (ROOT / "results" / "v4_calibration.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


HELDOUT_SURFACES = ["ch3", "f8h", "cf3", "c8", "ch3lo", "f6h"]  # calibration + H1-H4
HELDOUT_SEEDS = [1, 2, 3]


def cmd_heldout_build():
    import dataclasses
    from sims.stage_a import SURFACES, replica_spec
    from tools.screening import write_mw_run
    eps = json.loads((ROOT / "results" / "v4_calibration.json").read_text())["eps_scale"]
    names = []
    for surf in HELDOUT_SURFACES:
        for seed in HELDOUT_SEEDS:
            name = f"v4h_{surf}_s{seed}"
            spec = dataclasses.replace(replica_spec(SURFACES[surf], name, seed), n_water=2000)
            write_mw_run(ROOT / "runs" / name, spec, eps, seed=10_000 + seed)
            names.append(f"runs/{name}")
    (ROOT / "runs" / "v4h_list.txt").write_text("\n".join(names) + "\n")
    print(f"eps_scale {eps:.4f}; {len(names)} runs; sbatch --array=0-{len(names) - 1} "
          "sims/slurm/mw_array.slurm runs/v4h_list.txt")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--n-water", type=int, default=2000)
    sub.add_parser("fit")
    sub.add_parser("heldout-build")
    a = p.parse_args(argv)
    {"build": lambda: cmd_build(a.n_water), "fit": cmd_fit, "heldout-build": cmd_heldout_build}[a.cmd]()


if __name__ == "__main__":
    main()
