"""All-atom n-hexadecane (OPLS-AA) for the oil-repellency measurements.

Step 1 of PROTOCOL.md section 4 is a bulk check: hexadecane alone in a periodic
box, melted at 400 K, cooled and run in NPT at 300 K, 1 atm. Its density must be
within 3% of experiment (0.770 g/cm3 at 298 K) before any droplet result counts.
Standard OPLS-AA over-structures long alkanes: under PROTOCOL 0.2 it gave
0.886 g/cm3 (+15%). PROTOCOL 0.3 uses L-OPLS (Siu, Pluhackova & Boeckmann, JCTC
2012) for hexadecane and the coating chains alike (tools/forcefield.py).

  python -m tools.hexadecane bulk runs/hex_bulk            # build + input
  sbatch sims/slurm/aa_single.slurm runs/hex_bulk            # on CARC
  python -m tools.hexadecane density runs/hex_bulk          # after the run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from string import Template

import numpy as np

from tools import forcefield as ff
from tools.build_surface import System, _end_substituents, _mid_substituents, write_data

ROOT = Path(__file__).resolve().parents[1]
N_CARBON = 16
MASS_G_PER_MOL = 226.448
EXP_DENSITY_298K = 0.770  # g/cm3 (CRC Handbook)


def molecule_template():
    """All-trans hexadecane along +x, centred on the origin: (types, positions, bonds)."""
    _, r_cc = ff.BONDS[("CT", "CT")]
    _, th = ff.ANGLES[("CT", "CT", "CT")]
    _, r_ch = ff.BONDS[("CT", "HC")]
    half = math.radians(th / 2.0)
    dx, dz = r_cc * math.sin(half), r_cc * math.cos(half) / 2.0
    cpos = [np.array([k * dx, 0.0, dz if k % 2 else -dz]) for k in range(N_CARBON)]
    types = ["LC3"] + ["LC2"] * (N_CARBON - 2) + ["LC3"]
    pos, bonds = list(cpos), [(k, k + 1) for k in range(N_CARBON - 1)]
    for k in range(N_CARBON):
        if k in (0, N_CARBON - 1):
            nb = cpos[1] if k == 0 else cpos[k - 1]
            subs = _end_substituents(cpos[k], nb, r_ch, 110.7)
        else:
            subs = _mid_substituents(cpos[k], cpos[k - 1], cpos[k + 1], r_ch, 107.8)
        for h in subs:
            bonds.append((k, len(pos)))
            pos.append(h)
            types.append("LH3" if k in (0, N_CARBON - 1) else "LH2")
    pos = np.array(pos)
    pos -= pos.mean(axis=0)
    return types, pos, bonds


def add_block(sysm: System, origin, nx, ny, nz, ax, ay, az, mol0, rng, n_max=None):
    """Lattice of all-trans molecules along x, each spun randomly about its own axis.

    Filled bottom layer first; stops after n_max molecules (same droplet size on every surface).
    """
    types, pos, bonds = molecule_template()
    mol = mol0
    for k in range(nz):
        for j in range(ny):
            for i in range(nx):
                if n_max is not None and mol - mol0 >= n_max:
                    return mol
                phi = rng.uniform(0, 2 * np.pi)
                R = np.array([[1, 0, 0], [0, math.cos(phi), -math.sin(phi)], [0, math.sin(phi), math.cos(phi)]])
                c = np.asarray(origin) + np.array([(i + 0.5) * ax, (j + 0.5) * ay, (k + 0.5) * az])
                base = len(sysm.types)
                for t, p in zip(types, pos @ R.T + c):
                    sysm.add(t, p, mol)
                sysm.bonds += [(base + a, base + b) for a, b in bonds]
                mol += 1
    return mol


def build_bulk(run_dir: Path, nx=2, ny=8, nz=8, seed=1):
    ax, ay, az = 22.0, 4.8, 4.8
    sysm = System()
    add_block(sysm, (0, 0, 0), nx, ny, nz, ax, ay, az, 1, np.random.default_rng(seed))
    sysm.box = (0.0, nx * ax, 0.0, ny * ay, 0.0, nz * az)
    run_dir.mkdir(parents=True, exist_ok=True)
    tmap = write_data(sysm, run_dir / "system.data")
    n_mol = nx * ny * nz
    meta = {"n_molecules": n_mol, "n_atoms": len(sysm.types), "box": sysm.box, "lammps": tmap,
            "initial_density_g_cm3": n_mol * MASS_G_PER_MOL / 0.602214 / (nx * ax * ny * ay * nz * az)}
    fields = dict(seed=10_000 + seed, shake_bonds=" ".join(map(str, tmap["shake_bond_types"])))
    text = Template((ROOT / "sims" / "templates" / "hexadecane_bulk.in").read_text()).substitute(fields)
    (run_dir / "in.lammps").write_text(text)
    meta["input_hash"] = hashlib.sha256(text.encode() + (run_dir / "system.data").read_bytes()).hexdigest()[:16]
    (run_dir / "system.json").write_text(json.dumps(meta, indent=2))
    return meta


def density_result(run_dir: Path) -> dict:
    rows = [l.split() for l in (run_dir / "density.dat").read_text().splitlines() if l and not l.startswith("#")]
    rho = np.array([float(r[1]) for r in rows])
    blocks = np.array_split(rho, 5)
    means = np.array([b.mean() for b in blocks])
    res = {"density_g_cm3": float(rho.mean()), "err_g_cm3": float(means.std(ddof=1) / math.sqrt(len(means))),
           "experiment_g_cm3": EXP_DENSITY_298K,
           "relative_error": float(rho.mean() / EXP_DENSITY_298K - 1)}
    res["pass_within_3pct"] = abs(res["relative_error"]) <= 0.03
    (run_dir / "density.json").write_text(json.dumps(res, indent=2))
    return res


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bulk")
    b.add_argument("run_dir", type=Path)
    d = sub.add_parser("density")
    d.add_argument("run_dir", type=Path)
    a = p.parse_args(argv)
    out = build_bulk(a.run_dir) if a.cmd == "bulk" else density_result(a.run_dir)
    print(json.dumps({k: v for k, v in out.items() if k != "lammps"}, indent=2))


if __name__ == "__main__":
    main()
