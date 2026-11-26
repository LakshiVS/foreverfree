# ForeverFree

**Can a PFAS-free coating repel water as well as a fluorinated one?** ForeverFree answers this with
all-atom molecular dynamics of water droplets on model monolayer coatings, run in parallel on GPUs,
with a team of AI agents choosing what to simulate and checking every result before it counts.
CSCI 596 (Scientific Computing and Visualization) final project.

![Water settling on a hydrocarbon (CH3) and a fluorinated (F8H2) monolayer, real saved frames](results/figures/hero.gif)

*Water droplets settling on a PFAS-free hydrocarbon monolayer (left) and a fluorinated monolayer
(right). Real LAMMPS frames; the fitted contact angle appears once the droplet has settled.
Full video: [`results/hero.mp4`](results/hero.mp4). Interactive 3D viewer: [`docs/viewer/`](docs/viewer/).*

## Results so far

**Water contact angle, all-atom, 5 independent seeds per surface (protocol 0.3):**

| Surface | Mean | 95% CI | Experiment |
| --- | --- | --- | --- |
| CH3 alkyl monolayer, C12, 4.6 chains/nm² (PFAS-free) | 130.1° | 128.7–131.6° | 114–115° |
| CF3-capped alkyl, 4.6 chains/nm² | 133.1° | 130.8–135.4° | 108–110° |
| F8H2 fluorotelomer, 3.5 chains/nm² (fluorinated reference) | 134.6° | 132.7–136.5° | about 126° |

- **F8H2 − CH3 = +4.5° (95% CI +2.5 to +6.5°, p = 0.001): resolved**, in the same direction as
  experiment. Absolute angles run about 15° high, so only differences between surfaces are used.
- The CF3 cap comes out above CH3, the opposite of experiment (a surface-dipole effect the force
  field does not capture), so CF3-capped results are reported but never used as a reference.
- **At the molecular level**, water stays further from the fluorinated surface: it reaches half its
  bulk density 2.27 Å above F8H2 and 1.98 Å above CH3 (difference +0.31 Å, 95% CI +0.22 to +0.39,
  5 seeds each), with a weaker first water layer (1.25 vs 1.39 × bulk)
  ([`results/figures/density_profiles.png`](results/figures/density_profiles.png)).
- **Oil (hexadecane) fails validation:** the model puts oil *lower* on F8H2 than on CH3 (54° vs 67°),
  the reverse of experiment. One correction from the literature (H–F cross attraction × 0.75,
  Song, Rossky & Maroncelli 2003) is being tested under a pre-registered pass rule
  ([PROTOCOL.md](PROTOCOL.md), section 4b). Until it passes, water is the primary measure.
- **Screening:** 20 PFAS-free alkyl monolayers (C6–C18 × 2.5/3.5/4.6 chains/nm², 3 seeds each) are
  running; the top 3 get 2 more seeds and are compared with F8H2 (Welch 95% CI, Holm correction).

**Verification (fault-injection studies, each set fixed before scoring).**

| Set-up | First set: 10 faults, 6 controls | Held-out set: 8 faults, 5 controls |
| --- | --- | --- |
| Automatic checks only | 4 / 10 caught, 0 / 6 wrongly rejected | 0 / 8 (by construction), 0 / 5 |
| Checks + Prosecutor agent | 10 / 10 (3 of 3 repeats), 0 / 6 | 8 / 8 (3 of 3 repeats), 0 / 5 |
| Checks + Prosecutor + Judge | 10 / 10 (3 of 3 repeats), 0 / 6 | 8 / 8 (3 of 3 repeats), 0 / 5 |

**Read the first set with care:** the Prosecutor prompt used for it named five of the six fault
types only an agent could catch, and stated the reference values, so it measures recall of disclosed
fault types. The held-out set uses fault types no prompt names, scored with a neutral prompt
(rescored on the first set: still 10 / 10, 0 / 6). It is small (8 / 8 is consistent with a true rate
as low as 63%), and every fault is an inconsistency inside one evidence packet, so this is not a
general detection rate. A widened threshold in a locked file is caught by the SHA-256 lock. On the
15 real reference runs the Prosecutor raised two minor objections and the Judge overruled both with
evidence. Details: [`docs/agents.md`](docs/agents.md), [`results/fault_study.json`](results/fault_study.json),
[`results/fault_study_heldout.json`](results/fault_study_heldout.json).

## How it works

```mermaid
flowchart LR
  S[Scientist agent<br/>chooses candidates] --> B[Python builds inputs<br/>tools/build_surface.py]
  B --> P[Pre-checks] --> Q[Slurm job arrays<br/>GPU LAMMPS on CARC]
  Q --> C[Automatic checks<br/>tools/checks.py]
  C --> R[Prosecutor agent<br/>objections with evidence]
  R --> J[Judge agent<br/>accept / reject / rerun]
  J --> D[(data/runs.csv<br/>every run, kept or not)]
  D --> A[Statistics and figures<br/>sims/analysis.py]
  D --> S
```

- **LLM decides, Python executes.** Each agent (Scientist, Engineer, Prosecutor, Judge, Reporter)
  is one Claude call that returns schema-checked JSON. Code enforces the rules a schema cannot:
  ids must exist, every objection must cite a real field of the evidence, and a run that failed an
  automatic check can never be accepted. No agent runs commands. Every call is logged and replayable
  ([`agents/`](agents/)).
- **Pre-registered.** Comparisons, thresholds, seeds, the candidate list and the fault set are fixed
  in [PROTOCOL.md](PROTOCOL.md) before the results they govern exist, and locked by checksum in CI.
- **Agent vs random.** On the completed grid, agent selection is replayed against 1,000 random
  selections with the same budget ([`agents/benchmark.py`](agents/benchmark.py)).

## Parallel computing

- **GPU:** every run computes forces on a GPU (LAMMPS GPU package): about 3 GPU-hours per water droplet.
- **Domain decomposition:** a scaling study times the same 20,000-atom system on 1, 2 and 4 GPUs
  and on 1–32 CPU cores (strong scaling), and 2× and 4× larger systems on 2 and 4 GPUs (weak
  scaling) ([`sims/scaling.py`](sims/scaling.py)).
- **Throughput:** up to 36 independent runs at once through Slurm job arrays
  ([`tools/slurm.py`](tools/slurm.py)); the analysis of all runs is spread over CPU cores
  ([`tools/parallel_analysis.py`](tools/parallel_analysis.py)).

## Visualization

- **Interactive 3D viewer** ([`docs/viewer/index.html`](docs/viewer/index.html), three.js): real
  atom positions, rotate and zoom, play the settling, a glass-like liquid surface from the atomic
  density (marching cubes), cutaway, periodic images, and the fitted contact-angle circle.
- **Hero video** rendered from the same viewer in record mode ([`tools/capture_server.py`](tools/capture_server.py)).
- **Figures generated by code:** ranking with confidence intervals, chain-length × density map,
  interfacial density profiles, scaling plots ([`results/figures/`](results/figures/)).

## Reproduce

```bash
python3 -m venv .venv && .venv/bin/pip install -r env/requirements.txt
.venv/bin/pytest -q                                   # 60 tests, including the file lock
```

On CARC Discovery, from the repo root (light commands only on the login node):

```bash
python -m sims.screen grid --seeds 1 2 3 --list runs/S_grid.txt     # build and pre-check
python -m tools.slurm submit runs/S_grid.txt --time 08:00:00        # job array, up to 33 GPUs
python -m tools.slurm collect runs/S_grid.txt                       # automatic checks, data/runs.csv
python -m sims.screen table && python -m sims.analysis all          # statistics and figures
```

Agents (needs an Anthropic API key in the environment or the macOS Keychain item `anthropic-api-key`):

```bash
python -m agents.benchmark --agent-replays 10        # agent vs random on the measured grid
python -m agents.faults score --repeats 3            # verification study
python -m agents.review runs/S_alk_c14_d46_s1 ...     # checks -> Prosecutor -> Judge
```

## Layout

```
PROTOCOL.md            pre-registered decisions, thresholds and changelog (locked)
agents/                Scientist, Engineer, Prosecutor, Judge, Reporter; benchmark; fault study
sims/                  builders for each stage, screening, analysis, scaling, oil check, templates, Slurm
tools/                 force field, surface builder, contact angle, checks, registry, lock, viewer export
data/                  candidates.csv (locked), runs.csv (every run), reviews.csv, faults.csv
results/               numbers and figures, each produced by a script in this repo
docs/                  research plan, requirements, literature table, 3D viewer
```

## Limitations

- Flat, nanoscale model monolayers only: no fabric, roughness, durability, toxicity or cost.
- Absolute contact angles are about 15° above experiment; only differences are interpreted.
- The CF3 cap and, so far, hexadecane are not reproduced in the right direction by the force field.
- PTFE, PDMS and wax surfaces from the original plan are not simulated.

## License

Code: MIT. Generated dataset (`data/`, `results/`): CC BY 4.0.
