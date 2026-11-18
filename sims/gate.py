"""Physics gate: build, pre-check and (after the runs) judge V1 and the 1 GPU-hour budget.

  python -m sims.gate build            # writes runs/gate_{ch3,cf3,f8h}/ with production inputs
  python -m sims.gate judge            # after the CARC runs: angles, timing, pass/fail

Surfaces (same anchor, same water, same protocol):
  gate_ch3  CH3(CH2)10-   C12 alkyl, 4.6 chains/nm^2            PFAS-free reference
  gate_cf3  CF3(CH2)10-   only the end group fluorinated, 4.6/nm^2  (strict reading of V1)
  gate_f8h  CF3(CF2)7(CH2)2-  semi-fluorinated telomer, 3.5/nm^2  (the real PFAS chemistry)

Why both fluorinated surfaces: experiments on gold (Graupe et al., JACS 1999) found
that a single CF3 cap on a hydrocarbon chain can make water wet *slightly more*,
because of the oriented CH2-CF3 dipole, while perfluorinated tails are clearly more
water-repellent. The gate passes on the telomer surface; the CF3-cap result is
reported either way.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from tools.build_surface import SurfaceSpec, build, write_data
from tools.lammps_io import write_input
from tools.precheck import run_checks

ROOT = Path(__file__).resolve().parents[1]
GATE = {
    "gate_ch3": SurfaceSpec("gate_ch3", n_ch2=10, n_fluoro=0, density_per_nm2=4.6),
    "gate_cf3": SurfaceSpec("gate_cf3", n_ch2=10, n_fluoro=1, density_per_nm2=4.6),
    "gate_f8h": SurfaceSpec("gate_f8h", n_ch2=2, n_fluoro=8, density_per_nm2=3.5),
}
GPU_HOUR_LIMIT = 1.0


def cmd_build(protocol: str):
    for name, spec in GATE.items():
        d = ROOT / "runs" / name
        d.mkdir(parents=True, exist_ok=True)
        sysm, meta = build(spec)
        meta["lammps"] = write_data(sysm, d / "system.data")
        (d / "system.json").write_text(json.dumps(meta, indent=2))
        write_input(d, protocol=protocol)
        pc = run_checks(d)
        (d / "precheck.json").write_text(json.dumps(pc, indent=2))
        print(f"{name}: {meta['n_atoms']} atoms, {meta['n_chains']} chains, "
              f"precheck {'PASS' if pc['passed'] else 'FAIL'}")


def cmd_judge():
    from tools.contact_angle import analyse, load_xz, surface_height
    rows = {}
    for name in GATE:
        d = ROOT / "runs" / name
        frames, box, _ = load_xz(d / "dump_water.lammpstrj")
        lx, ly = box[0, 1] - box[0, 0], box[1, 1] - box[1, 0]
        z0 = surface_height(d / "dump_surface.lammpstrj")
        res = analyse([f[:, 0] for f in frames], [f[:, 1] for f in frames], lx, ly, z0)
        (d / "contact_angle.json").write_text(json.dumps(res, indent=2))
        t = json.loads((d / "timing.json").read_text()) if (d / "timing.json").exists() else {}
        rows[name] = {**{k: res[k] for k in ("angle_deg", "angle_err_deg",
                                             "angle_first_half", "angle_second_half")},
                      "gpu_hours": t.get("gpu_hours")}
    ch3 = rows["gate_ch3"]

    def beats(other):
        diff = other["angle_deg"] - ch3["angle_deg"]
        err = math.hypot(other["angle_err_deg"], ch3["angle_err_deg"])
        return diff, err, diff > 2 * err

    d_f8h, e_f8h, ok_f8h = beats(rows["gate_f8h"])
    d_cf3, e_cf3, ok_cf3 = beats(rows["gate_cf3"])
    hours = [r["gpu_hours"] for r in rows.values() if r["gpu_hours"] is not None]
    speed_ok = bool(hours) and max(hours) < GPU_HOUR_LIMIT
    verdict = {
        "runs": rows,
        "V1_telomer_minus_ch3_deg": [d_f8h, e_f8h],
        "V1_cf3cap_minus_ch3_deg": [d_cf3, e_cf3],
        "V1_pass": ok_f8h,
        "speed_pass": speed_ok,
        "max_gpu_hours_per_droplet": max(hours) if hours else None,
        "gate_pass": ok_f8h and speed_ok,
    }
    (ROOT / "results" / "physics_gate.json").write_text(json.dumps(verdict, indent=2))
    print(json.dumps(verdict, indent=2))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--protocol", default="production")
    sub.add_parser("judge")
    a = p.parse_args(argv)
    cmd_build(a.protocol) if a.cmd == "build" else cmd_judge()


if __name__ == "__main__":
    main()
