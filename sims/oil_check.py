"""PROTOCOL 0.4 oil check: does the published H-F cross-term correction fix the oil ordering?

The 0.3 pilots put hexadecane LOWER on F8H2 (54 deg) than on CH3 (67 deg); experiment has
F8 about 80 and CH3 48-50 deg (results/hex_settling.json). The suspected cause is the
geometric-mean rule for hydrocarbon-fluorocarbon pairs, which Song, Rossky & Maroncelli
(J Chem Phys 2003) found too attractive by about 25% for H-F pairs, from mixture data.

One correction is tested, fixed before any run: H-F epsilon x 0.75. No other value is tried.
CH3 has no fluorine, so the correction cannot change it; its pilot is simply continued.

  HX_ch3_s1c  CH3 pilot, continued from its 4 ns state for 2 ns           (no H-F pairs)
  HX_f8h_s1c  F8H2 pilot, continued from its 4 ns state (54 deg) for 3 ns with the correction:
              approaches the answer from BELOW (the drop must retract)
  HX_f8h_s2   F8H2, fresh droplet from a lattice block, seed 2, 3 + 2 ns with the correction:
              approaches the answer from ABOVE (the drop spreads)

Verdict (PROTOCOL 0.4, section 4b), each angle = mean of 0.25 ns blocks over the last 1 ns:
  bracketing  |HX_f8h_s1c - HX_f8h_s2| <= 5 deg     (both directions agree, so it has settled)
  ordering    mean(F8H2 runs) - HX_ch3_s1c >= +5 deg
Both hold -> "recovered"; otherwise "not recovered" and oil is reported as a limitation.

  python -m sims.oil_check build        # then: sbatch --time=16:00:00 --array=0-2 sims/slurm/aa_array.slurm runs/HX_list.txt
  python -m sims.oil_check verdict      # results/oil_check.json
"""
from __future__ import annotations

import argparse
import dataclasses
import json
from pathlib import Path

import numpy as np

from sims.extend import BLOCK_NS, _frames, build as continue_run

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
TOL_BRACKET_DEG = 5.0
MIN_ORDER_DEG = 5.0


def build_all() -> list[str]:
    from sims.stage_a import SURFACES, replica_spec
    from tools import forcefield as ff
    from tools.build_surface import build, write_data
    from tools.lammps_io import write_input
    from tools.precheck import run_checks

    scale = ff.HF_SCALE_SONG2003
    continue_run(RUNS / "H_ch3_s1", 2.0, src=RUNS / "H_ch3_s1" / "ext", out=RUNS / "HX_ch3_s1c")
    continue_run(RUNS / "H_f8h_s1", 3.0, src=RUNS / "H_f8h_s1" / "ext", out=RUNS / "HX_f8h_s1c", hf_scale=scale)

    d = RUNS / "HX_f8h_s2"
    d.mkdir(parents=True, exist_ok=True)
    spec = dataclasses.replace(replica_spec(SURFACES["f8h"], d.name, 2), liquid="hexadecane", target_lx=160.0)
    sysm, meta = build(spec)
    meta["lammps"] = write_data(sysm, d / "system.data")
    meta.update(surface="f8h", parameter_set=ff.PARAMETER_SET, hf_scale=scale)
    (d / "system.json").write_text(json.dumps(meta, indent=2))
    write_input(d, protocol="production_hex_long", seed=10_002, hf_scale=scale)
    pc = run_checks(d)
    (d / "precheck.json").write_text(json.dumps(pc, indent=2))
    if not pc["passed"]:
        raise SystemExit(f"precheck failed for {d.name}")
    names = ["runs/HX_ch3_s1c", "runs/HX_f8h_s1c", "runs/HX_f8h_s2"]
    (RUNS / "HX_list.txt").write_text("\n".join(names) + "\n")
    return names


def last_ns_angle(dump: Path, surface_dump: Path, dt_ns: float, keep_types=None) -> dict:
    """Angles in 0.25 ns blocks over one trajectory, and the mean of the last 1 ns."""
    from tools.contact_angle import measure, surface_height
    z0 = surface_height(surface_dump)
    xs, zs, steps, box = _frames(dump, keep_types)
    lx, ly = box[0, 1] - box[0, 0], box[1, 1] - box[1, 0]
    t = (steps - steps[0]) * dt_ns
    blocks = []
    for a in np.arange(0.0, t[-1] - BLOCK_NS + 1e-9, BLOCK_NS):
        idx = np.where((t >= a) & (t < a + BLOCK_NS + 1e-9))[0]
        if len(idx) >= 5:
            blocks.append(float(measure([xs[i] for i in idx], [zs[i] for i in idx], lx, ly, z0).angle_deg))
    n_last = int(round(1.0 / BLOCK_NS))
    return {"blocks_deg": blocks, "last_1ns_deg": float(np.mean(blocks[-n_last:])) if len(blocks) >= n_last else None}


def verdict() -> dict:
    dt = 2.0e-6  # ns per step (2 fs)
    res = {}
    for name in ("HX_ch3_s1c", "HX_f8h_s1c", "HX_f8h_s2"):
        d = RUNS / name
        if "FOREVERFREE_RUN_COMPLETE" not in (d / "log.lammps").read_text():
            raise SystemExit(f"{name} not complete")
        res[name] = last_ns_angle(d / "dump_liquid.lammpstrj", d / "dump_surface.lammpstrj", dt)
    a1, a2 = res["HX_f8h_s1c"]["last_1ns_deg"], res["HX_f8h_s2"]["last_1ns_deg"]
    ch3 = res["HX_ch3_s1c"]["last_1ns_deg"]
    f8h = (a1 + a2) / 2.0
    out = {"hf_scale": 0.75, "runs": res, "f8h_mean_deg": f8h, "ch3_deg": ch3,
           "bracket_gap_deg": abs(a1 - a2), "bracketing_pass": abs(a1 - a2) <= TOL_BRACKET_DEG,
           "f8h_minus_ch3_deg": f8h - ch3, "ordering_pass": f8h - ch3 >= MIN_ORDER_DEG,
           "experiment": {"ch3_deg": "48-50", "f8_deg": "about 80"}}
    out["recovered"] = bool(out["bracketing_pass"] and out["ordering_pass"])
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "oil_check.json").write_text(json.dumps(out, indent=2))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["build", "verdict"])
    a = ap.parse_args(argv)
    if a.cmd == "build":
        names = build_all()
        print(f"{len(names)} runs; sbatch --time=16:00:00 --array=0-{len(names) - 1} "
              "sims/slurm/aa_array.slurm runs/HX_list.txt")
    else:
        out = verdict()
        print(json.dumps({k: v for k, v in out.items() if k != "runs"}, indent=2))
        for k, v in out["runs"].items():
            print(k, " ".join(f"{x:.0f}" for x in v["blocks_deg"]))


if __name__ == "__main__":
    main()
