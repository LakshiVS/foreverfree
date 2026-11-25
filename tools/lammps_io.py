"""Write LAMMPS input scripts from templates (A10: Python builds every input)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "sims" / "templates"

# Protocol from requirements section 5 (0.5 ns equilibration + 1 ns production, 2 fs, SHAKE).
PROTOCOLS = {
    "production": dict(timestep=2.0, n_equil=250_000, n_prod=500_000, dump_every=1000,
                       settle_every=2500, render_every=25_000, thermo_every=500,
                       min_steps=5000, kspace_style="pppm", kspace_accuracy="1.0e-4"),
    # A9 pre-check: same input, 1,000 MD steps in total. Costs minutes, not GPU-hours.
    "smoke": dict(timestep=2.0, n_equil=500, n_prod=500, dump_every=100,
                  settle_every=100, render_every=250, thermo_every=50,
                  min_steps=500, kspace_style="pppm", kspace_accuracy="1.0e-4"),
    # Local laptop smoke test. The Homebrew LAMMPS build segfaults when PPPM is
    # initialised a second time (FFTW3-threads bug), so use Ewald, same physics.
    # Hexadecane droplets (PROTOCOL 0.3): far more viscous than water, so 1 ns equilibration.
    "production_hex": dict(timestep=2.0, n_equil=500_000, n_prod=500_000, dump_every=1000,
                           settle_every=2500, render_every=25_000, thermo_every=500,
                           min_steps=5000, kspace_style="pppm", kspace_accuracy="1.0e-4"),
    # PROTOCOL 0.4 oil check: fresh hexadecane droplets need >3 ns to settle (results/hex_settling.json).
    "production_hex_long": dict(timestep=2.0, n_equil=1_500_000, n_prod=1_000_000, dump_every=1000,
                                settle_every=2500, render_every=25_000, thermo_every=500,
                                min_steps=5000, kspace_style="pppm", kspace_accuracy="1.0e-4"),
    "smoke_local": dict(timestep=2.0, n_equil=500, n_prod=500, dump_every=100,
                        settle_every=100, render_every=250, thermo_every=50,
                        min_steps=300, kspace_style="ewald", kspace_accuracy="1.0e-4"),
}


def write_input(run_dir: Path, protocol: str = "production", seed: int = 12345,
                template: str = "allatom_water.in", hf_scale: float | None = None) -> Path:
    meta = json.loads((run_dir / "system.json").read_text())
    t = meta["lammps"]["atom_types"]
    ids = lambda names: " ".join(str(t[n]) for n in names if n in t)
    fields = dict(PROTOCOLS[protocol])
    fields.update(
        seed=seed,
        frozen_types=ids(["CB", "HB"]),
        top_types=ids(["HT", "FT"]),
        shake_bonds=" ".join(map(str, meta["lammps"]["shake_bond_types"])),
    )
    if "OW" in t:
        fields.update(ow_type=t["OW"], water_types=ids(["OW", "HW"]),
                      shake_angles=" ".join(map(str, meta["lammps"]["shake_angle_types"])))
    else:  # hexadecane droplet: the carbons are the density probe
        template = "allatom_hexadecane.in"
        fields.update(probe_types=ids(["LC3", "LC2"]), liquid_types=ids(["LC3", "LC2", "LH3", "LH2"]))
        from tools.forcefield import cross_commands
        fields.update(cross_coeffs=cross_commands(t, hf_scale), hf_scale=hf_scale or 1.0)
    text = Template((TEMPLATES / template).read_text()).substitute(fields)
    out = run_dir / "in.lammps"
    out.write_text(text)
    digest = hashlib.sha256(text.encode() + (run_dir / "system.data").read_bytes()).hexdigest()[:16]
    (run_dir / "input_hash.txt").write_text(digest + "\n")
    meta["protocol"] = {"name": protocol, **fields}
    meta["input_hash"] = digest
    from tools.provenance import stamp
    meta["provenance"] = stamp()
    (run_dir / "system.json").write_text(json.dumps(meta, indent=2))
    return out


# Screening tier (mW on a frozen coating): same 0.5 ns + 1 ns protocol at 5 fs.
MW_PROTOCOLS = {
    "mw_production": dict(timestep=5.0, n_equil=100_000, n_prod=200_000, dump_every=400,
                          settle_every=1000, render_every=10_000, thermo_every=1000, min_steps=2000),
    "mw_smoke": dict(timestep=5.0, n_equil=500, n_prod=500, dump_every=100,
                     settle_every=100, render_every=250, thermo_every=100, min_steps=200),
}


def write_input_mw(run_dir: Path, protocol: str = "mw_production", seed: int = 12345) -> Path:
    from tools.screening import LJ_CUTOFF
    meta = json.loads((run_dir / "system.json").read_text())
    t = meta["lammps"]["atom_types"]
    fields = dict(MW_PROTOCOLS[protocol])
    fields.update(seed=seed, lj_cutoff=LJ_CUTOFF, pair_block=meta["lammps"]["pair_block"],
                  mw_type=t["MW"], top_types=" ".join(str(t[n]) for n in ("HT", "FT") if n in t))
    text = Template((TEMPLATES / "mw_water.in").read_text()).substitute(fields)
    out = run_dir / "in.lammps"
    out.write_text(text)
    digest = hashlib.sha256(text.encode() + (run_dir / "system.data").read_bytes()).hexdigest()[:16]
    (run_dir / "input_hash.txt").write_text(digest + "\n")
    meta["protocol"] = {"name": protocol, **{k: v for k, v in fields.items() if k != "pair_block"}}
    meta["input_hash"] = digest
    (run_dir / "system.json").write_text(json.dumps(meta, indent=2))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run_dir", type=Path)
    p.add_argument("--protocol", choices=PROTOCOLS, default="production")
    p.add_argument("--seed", type=int, default=12345)
    a = p.parse_args(argv)
    print(write_input(a.run_dir, a.protocol, a.seed))


if __name__ == "__main__":
    main()
