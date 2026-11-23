"""Stage A: all-atom water replicas of the reference surfaces and the held-out set.

PROTOCOL.md v0.2 needs
  * reference surfaces CH3, CF3-capped, F8H2: 5 independent seeds each
    (seed 1 is the physics-gate run in runs/gate_*; this builds seeds 2-5);
  * held-out surfaces H2-H4: >= 3 seeds each (H1 is CF3-capped, covered above).

A seed changes three things: initial water orientations, where the droplet starts
along x (uniform within +/- a quarter of the box), and the initial velocities.

  python -m sims.stage_a build               # runs/A_<surface>_s<seed>/, runs/stageA_list.txt
  sbatch --array=0-N sims/slurm/aa_array.slurm runs/A_list.txt

Protocol 0.3 (L-OPLS, split thermostats) references, 5 fresh seeds each:
  python -m sims.stage_a build --prefix B --only ch3 cf3 f8h --seeds 1 2 3 4 5
Hexadecane droplets (PROTOCOL 0.3, 160 molecules, 160 A box, 1 ns + 1 ns):
  python -m sims.stage_a build --prefix H --liquid hexadecane --only ch3 cf3 f8h --seeds 1 2 3 4 5
"""
from __future__ import annotations

import argparse
import dataclasses
import json
from pathlib import Path

import numpy as np

from sims.gate import GATE
from tools.build_surface import SurfaceSpec, build, write_data
from tools.lammps_io import write_input
from tools.precheck import run_checks

ROOT = Path(__file__).resolve().parents[1]

SURFACES = {
    "ch3": GATE["gate_ch3"],
    "cf3": GATE["gate_cf3"],   # H1
    "f8h": GATE["gate_f8h"],
    "c8": SurfaceSpec("c8", n_ch2=6, n_fluoro=0, density_per_nm2=4.6),        # H2 chain length
    "ch3lo": SurfaceSpec("ch3lo", n_ch2=10, n_fluoro=0, density_per_nm2=3.5),  # H3 packing
    "f6h": SurfaceSpec("f6h", n_ch2=2, n_fluoro=6, density_per_nm2=3.5),      # H4 shorter telomer
}
SEEDS = {"ch3": [2, 3, 4, 5], "cf3": [2, 3, 4, 5], "f8h": [2, 3, 4, 5],
         "c8": [1, 2, 3], "ch3lo": [1, 2, 3], "f6h": [1, 2, 3]}


def replica_spec(base: SurfaceSpec, name: str, seed: int) -> SurfaceSpec:
    shift = 0.0
    if seed != 1:  # seed 1 keeps the centred start used by the gate runs
        shift = float(np.random.default_rng(1000 + seed).uniform(-0.25, 0.25) * base.target_lx)
    return dataclasses.replace(base, name=name, seed=seed, droplet_x_shift=shift)


def cmd_build(only: list[str] | None, prefix: str = "A", seeds: list[int] | None = None,
              liquid: str = "water"):
    names = []
    from tools import forcefield as ff
    for surf, default_seeds in SEEDS.items():
        if only and surf not in only:
            continue
        for seed in (seeds or default_seeds):
            name = f"{prefix}_{surf}_s{seed}"
            d = ROOT / "runs" / name
            d.mkdir(parents=True, exist_ok=True)
            spec = replica_spec(SURFACES[surf], name, seed)
            if liquid == "hexadecane":  # wider box: oil spreads far more than water
                spec = dataclasses.replace(spec, liquid="hexadecane", target_lx=160.0)
            sysm, meta = build(spec)
            meta["lammps"] = write_data(sysm, d / "system.data")
            meta["surface"] = surf
            meta["parameter_set"] = ff.PARAMETER_SET
            (d / "system.json").write_text(json.dumps(meta, indent=2))
            write_input(d, protocol="production_hex" if liquid == "hexadecane" else "production",
                        seed=10_000 + seed)
            pc = run_checks(d)
            (d / "precheck.json").write_text(json.dumps(pc, indent=2))
            print(f"{name}: {meta['n_atoms']} atoms, shift {spec.droplet_x_shift:+.1f} A, "
                  f"precheck {'PASS' if pc['passed'] else 'FAIL'}")
            if not pc["passed"]:
                raise SystemExit(f"precheck failed for {name}")
            names.append(f"runs/{name}")
    lst = f"runs/{prefix}_list.txt"
    (ROOT / lst).write_text("\n".join(names) + "\n")
    print(f"{len(names)} runs; sbatch --array=0-{len(names) - 1} sims/slurm/aa_array.slurm {lst}")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--only", nargs="*", choices=sorted(SURFACES))
    b.add_argument("--prefix", default="A", help="run-name prefix (B = protocol 0.3 references)")
    b.add_argument("--seeds", nargs="*", type=int)
    b.add_argument("--liquid", choices=["water", "hexadecane"], default="water")
    a = p.parse_args(argv)
    cmd_build(a.only, a.prefix, a.seeds, a.liquid)


if __name__ == "__main__":
    main()
