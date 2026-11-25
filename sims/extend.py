"""Hexadecane pilot extension: how long does an oil droplet take to settle?

The three protocol 0.3.1 pilots (runs/H_<surface>_s1) failed the halves check: the angle
was still falling after 1 ns equilibration + 1 ns production. This continues each one for
2 ns more from its final state (runs/H_<surface>_s1/ext/), then measures the angle in
0.25 ns blocks over the whole 4 ns, so the full 5-seed runs can be given the right length.
Diagnostic only: extension runs are not results and are not entered in data/runs.csv.

  python -m sims.extend build runs/H_ch3_s1 runs/H_cf3_s1 runs/H_f8h_s1 --ns 2
  sbatch --time=07:00:00 --array=0-2 sims/slurm/aa_array.slurm runs/Hext_list.txt
  python -m sims.extend settling runs/H_ch3_s1 runs/H_cf3_s1 runs/H_f8h_s1
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from string import Template

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = {"Pair Coeffs": "pair_coeff {i} {i} {rest}", "Bond Coeffs": "bond_coeff {i} {rest}",
            "Angle Coeffs": "angle_coeff {i} {rest}", "Dihedral Coeffs": "dihedral_coeff {i} {rest}"}
BLOCK_NS = 0.25


def coeff_commands(data_file: Path) -> str:
    """The coefficient sections of a LAMMPS data file, rewritten as input commands."""
    out, section = [], None
    for line in data_file.read_text().splitlines():
        s = line.split("#")[0].strip()
        head = next((k for k in SECTIONS if line.startswith(k)), None)
        if head:
            section = head
            out.append(f"# {head} from {data_file.name}")
            continue
        if not s:
            continue
        if s[0].isalpha():           # next section header (Atoms, Masses, ...)
            section = None
            continue
        if section:
            i, rest = s.split(maxsplit=1)
            out.append(SECTIONS[section].format(i=i, rest=rest))
    return "\n".join(out) + "\n"


def build(run_dir: Path, ns: float, src: Path | None = None, out: Path | None = None,
          hf_scale: float | None = None) -> Path:
    """Continue run_dir (or src, a later continuation of it) for ns more nanoseconds.

    run_dir supplies system.data (coefficients) and system.json (settings); the start state
    is <src or run_dir>/final.data; the new run goes to <out or run_dir/ext>. hf_scale applies
    the PROTOCOL 0.4 H-F cross-term correction (tools/forcefield.py).
    """
    log = run_dir / "log.lammps"
    if not log.exists() or "FOREVERFREE_RUN_COMPLETE" not in log.read_text():
        raise SystemExit(f"{run_dir}: original run not complete")
    src = src or run_dir
    if not (src / "final.data").exists():
        raise SystemExit(f"{src}: no final.data")
    meta = json.loads((run_dir / "system.json").read_text())
    p = meta["protocol"]
    ext = out or run_dir / "ext"
    ext.mkdir(parents=True, exist_ok=True)
    coeffs = coeff_commands(run_dir / "system.data")
    n_types = {k: sum(l.startswith(c) for l in coeffs.splitlines())
               for k, c in (("pair", "pair_coeff"), ("dihedral", "dihedral_coeff"))}
    if not n_types["pair"] or not n_types["dihedral"]:
        raise SystemExit(f"{run_dir}: coefficient extraction failed {n_types}")
    (ext / "coeffs.in").write_text(coeffs)
    fields = {k: p[k] for k in ("kspace_style", "kspace_accuracy", "frozen_types", "probe_types",
                                "liquid_types", "top_types", "thermo_every", "shake_bonds",
                                "timestep", "dump_every", "render_every")}
    fields["n_steps"] = int(round(ns * 1e6 / p["timestep"]))
    import os
    from tools.forcefield import cross_commands
    fields["start_data"] = os.path.relpath((src / "final.data").resolve(), ext.resolve())
    fields["cross_coeffs"] = cross_commands(meta["lammps"]["atom_types"], hf_scale)
    text = Template((ROOT / "sims" / "templates" / "allatom_hexadecane_continue.in").read_text()).substitute(fields)
    (ext / "in.lammps").write_text(text)
    from tools.provenance import stamp
    info = {"continues": run_dir.name, "start_state": str(src / "final.data"), "hf_scale": hf_scale or 1.0,
            "extra_ns": ns, "fields": fields,
            "start_offset_ns": (p["n_equil"] + p["n_prod"]) * p["timestep"] / 1e6,
            "input_hash": hashlib.sha256(text.encode() + coeffs.encode()
                                         + (src / "final.data").read_bytes()).hexdigest()[:16],
            "provenance": stamp()}
    (ext / "extension.json").write_text(json.dumps(info, indent=2))
    return ext


def _frames(path: Path, keep_types=None):
    from tools.contact_angle import read_dump
    xs, zs, steps, box = [], [], [], None
    for step, b, data, cols in read_dump(path):
        if keep_types is not None:
            data = data[np.isin(data[:, cols.index("type")].astype(int), keep_types)]
        xs.append(data[:, cols.index("x")])
        zs.append(data[:, cols.index("z")])
        steps.append(step)
        box = b
    return xs, zs, np.array(steps), box


def settling(run_dir: Path) -> dict:
    """Angle in 0.25 ns blocks: equilibration (settle dump), production, extension."""
    from tools.contact_angle import measure, surface_height
    meta = json.loads((run_dir / "system.json").read_text())
    p = meta["protocol"]
    dt = p["timestep"] * 1e-6  # ns per step
    probe = [int(t) for t in str(p["probe_types"]).split()]
    z0 = surface_height(run_dir / "dump_surface.lammpstrj")
    segments = [(run_dir / "dump_settle.lammpstrj", probe, 0.0),
                (run_dir / "dump_liquid.lammpstrj", None, p["n_equil"] * dt),
                (run_dir / "ext" / "dump_liquid.lammpstrj", None, (p["n_equil"] + p["n_prod"]) * dt)]
    rows = []
    for path, types, t0 in segments:
        if not path.exists():
            continue
        xs, zs, steps, box = _frames(path, types)
        lx, ly = box[0, 1] - box[0, 0], box[1, 1] - box[1, 0]
        t = t0 + steps * dt
        edges = np.arange(t0, t[-1] + 1e-9, BLOCK_NS)
        for a, b in zip(edges[:-1], edges[1:]):
            idx = np.where((t >= a) & (t < b + 1e-9))[0]
            if len(idx) < 5:
                continue
            try:
                ang = measure([xs[i] for i in idx], [zs[i] for i in idx], lx, ly, z0).angle_deg
            except ValueError:
                ang = float("nan")
            rows.append({"t_start_ns": round(float(a), 3), "t_end_ns": round(float(b), 3),
                         "segment": path.parent.name if path.parent != run_dir else path.stem.split("_")[1],
                         "n_frames": int(len(idx)), "angle_deg": float(ang)})
    angles = np.array([r["angle_deg"] for r in rows])
    out = {"run": run_dir.name, "blocks": rows}
    if len(angles) >= 8:  # settled from the first block after which every later 1 ns window is flat
        last = angles[-4:]
        out["final_1ns_mean_deg"] = float(np.nanmean(last))
        settled = None
        for k in range(len(angles) - 4 + 1):
            win = angles[k:]
            if np.all(np.abs(win - out["final_1ns_mean_deg"]) <= 3.0):
                settled = rows[k]["t_start_ns"]
                break
        out["settled_from_ns"] = settled
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("run_dirs", nargs="+", type=Path)
    b.add_argument("--ns", type=float, default=2.0)
    s = sub.add_parser("settling")
    s.add_argument("run_dirs", nargs="+", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        names = [str(build(d, a.ns).relative_to(ROOT) if d.is_absolute() else build(d, a.ns)) for d in a.run_dirs]
        (ROOT / "runs" / "Hext_list.txt").write_text("\n".join(names) + "\n")
        print(f"{len(names)} extensions; sbatch --time=07:00:00 --array=0-{len(names) - 1} "
              "sims/slurm/aa_array.slurm runs/Hext_list.txt")
    else:
        res = [settling(d) for d in a.run_dirs]
        (ROOT / "results").mkdir(exist_ok=True)
        (ROOT / "results" / "hex_settling.json").write_text(json.dumps(res, indent=2))
        for r in res:
            print(r["run"], "settled from", r.get("settled_from_ns"), "ns; final 1 ns mean",
                  f"{r.get('final_1ns_mean_deg', float('nan')):.1f}")
            print("   ", "  ".join(f"{x['t_start_ns']:.2f}:{x['angle_deg']:.0f}" for x in r["blocks"]))


if __name__ == "__main__":
    main()
