# ForeverFree

LLM agents that plan, run and check GPU molecular-dynamics simulations of water
and oil droplets on PFAS-free coatings, and rank them against PFAS baselines.
CSCI 596 final project. Full requirements: [docs/requirements.md](docs/requirements.md).

> Status: **physics gate** (Nov 22). Building and analysis code are done and
> tested; the gate droplets are about to run on CARC Discovery.

## Physics gate

Three all-atom monolayers (OPLS-AA) under a cylindrical SPC/E water droplet:

| Run | Chain | Density | Role |
| --- | --- | --- | --- |
| `gate_ch3` | CH3(CH2)10– | 4.6 /nm² | PFAS-free reference |
| `gate_cf3` | CF3(CH2)10– | 4.6 /nm² | CF3 end group only |
| `gate_f8h` | CF3(CF2)7(CH2)2– | 3.5 /nm² | fluorotelomer (PFAS baseline) |

The gate passes if `gate_f8h` beats `gate_ch3` by more than twice the combined
standard error, and one droplet costs under 1 GPU-hour.

## Layout

```
tools/forcefield.py     OPLS-AA + SPC/E parameters (converted from GROMACS oplsaa.ff, unit-tested)
tools/build_surface.py  monolayer + droplet builder, writes LAMMPS data files
tools/precheck.py       A9 input validation (charge, box, overlaps)
tools/lammps_io.py      LAMMPS inputs from sims/templates/
tools/contact_angle.py  S1–S6 contact-angle analysis
sims/gate.py            build / judge the physics gate
sims/slurm/             CARC job scripts (smoke test, gate array)
tests/                  pytest suite (runs in CI on CPU)
```

## Run it

Local:

```bash
python3 -m venv .venv && .venv/bin/pip install -r env/requirements.txt
.venv/bin/pytest -q
.venv/bin/python -m sims.gate build
```

On CARC Discovery (from the repo root):

```bash
python -m tools.lammps_io runs/gate_ch3 --protocol smoke && sbatch sims/slurm/smoke_gpu.slurm runs/gate_ch3
python -m sims.gate build && sbatch sims/slurm/gate_array.slurm
python -m sims.gate judge
```

## License

Code: MIT. Generated dataset (`data/`, `results/`): CC BY 4.0.
