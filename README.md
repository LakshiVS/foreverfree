# ForeverFree

**Can a PFAS-free coating repel water as well as a fluorinated one?** ForeverFree answers this with
all-atom molecular dynamics of water droplets on model monolayer coatings, run in parallel on GPUs,
with a team of AI agents choosing what to simulate and checking every result before it counts.
CSCI 596 (Scientific Computing and Visualization) final project.

![Water settling on a hydrocarbon (CH3) and a fluorinated (F8H2) monolayer, real saved frames](results/figures/hero.gif)

*Water droplets settling on a PFAS-free hydrocarbon monolayer (left) and a fluorinated monolayer
(right). Real LAMMPS frames; the fitted contact angle appears once the droplet has settled.
Full video: [`results/hero.mp4`](results/hero.mp4). Interactive 3D viewer: [`docs/viewer/`](docs/viewer/).*

## Results

**Answer (pre-registered test, [PROTOCOL.md](PROTOCOL.md) section 7): no.** The best PFAS-free alkyl
monolayers come out about 2° below the fluorinated F8H2 coating, and the data do not resolve them from it,
or from the plain CH3 reference. In this model, tuning chain length and packing alone does not clearly
reach fluorinated water repellency.

| Surface (water, all-atom, 5 seeds each) | Mean angle | − F8H2, 95% CI (Holm over 3) | − CH3, 95% CI |
| --- | --- | --- | --- |
| F8H2 fluorotelomer, 3.5 chains/nm² (fluorinated reference) | 134.6° | | +4.5° [+2.5, +6.5], resolved |
| Finalist: C14 alkyl, 3.5 chains/nm² | 132.7° | −1.9° [−5.1, +1.2], not resolved | +2.5° [−0.6, +5.6], not resolved |
| Finalist: C12 alkyl, 3.5 chains/nm² | 132.3° | −2.3° [−5.3, +0.6], not resolved | +2.1° [−0.8, +5.0], not resolved |
| Finalist: C14 alkyl, 2.5 chains/nm² | 132.2° | −2.4° [−4.7, −0.1], not resolved | +2.1° [−0.1, +4.2], not resolved |
| CH3 reference: C12 alkyl, 4.6 chains/nm² (PFAS-free) | 130.1° | −4.5° | |

- **Screening:** a 21-point grid of PFAS-free alkyl monolayers (C6–C18 × 2.5/3.5/4.6 chains/nm²; 20
  candidates plus the CH3 reference), 3 seeds each, one replacement seed per failed run. 19 of 20 candidates measured: C6 at 2.5/nm² is a set-up failure
  (every seed crashed; [`docs/human-decisions.md`](docs/human-decisions.md)). The whole grid spans about
  6° ([`results/figures/ranking.png`](results/figures/ranking.png),
  [`results/figures/grid_heatmap.png`](results/figures/grid_heatmap.png)). Denser packing gives slightly
  *lower* angles (−1.3° per chain/nm², 95% CI −1.9 to −0.7); chain length barely matters (exploratory fit).
- **Winner's curse:** the finalists' two fresh seeds (4 and 5), which played no part in choosing them,
  average about 130.5°, within 0.5° of CH3 (exploratory,
  [`results/confirmatory_fresh_seeds.json`](results/confirmatory_fresh_seeds.json)). Most of their
  screening lead was selection noise, which is why the protocol adds fresh seeds before testing.
- **Model validation:** F8H2 − CH3 = +4.5° in water, the same direction as experiment. Absolute angles
  run about 15° high, so only differences between surfaces are interpreted. The CF3-capped surface comes
  out above CH3 (133.1°), the opposite of experiment, so it is reported but never used as a reference.
- **At the molecular level**, water stays further from the fluorinated surface: it reaches half its
  bulk density 2.27 Å above F8H2 and 1.98 Å above CH3 (difference +0.31 Å, 95% CI +0.22 to +0.39,
  5 seeds each), with a weaker first water layer (1.25 vs 1.39 × bulk)
  ([`results/figures/density_profiles.png`](results/figures/density_profiles.png)).
- **Oil (hexadecane), secondary measure:** uncorrected, the model put oil lower on F8H2 than on CH3,
  the reverse of experiment. With the pre-registered correction (H–F cross attraction × 0.75, Song,
  Rossky & Maroncelli 2003) the oil check recovers: F8H2 78.0° vs CH3 50.9° (experiment about 80° vs
  48–50°). The follow-up (3 fresh oil droplets each on CH3, F8H2 and the finalists) is **inconclusive
  under its own rule**: a run counts only if its last four 0.25 ns blocks lie within 8°, and oil droplets
  fluctuate more than that (5–15° within a run, with no drift), so no CH3 or F8H2 run qualifies and the
  planned comparison cannot be made ([`results/oil_followup.json`](results/oil_followup.json)).
  A pre-declared 2 ns extension of every run, judged on a 3 ns average (PROTOCOL 0.4.4), settled 7 of 13
  runs but left no usable F8H2 run (one extension crashed, the other still drifted), so the comparison
  stays inconclusive.
  Described without the rule (all runs averaged, exploratory), the finalists sit at about 46–57°, at or
  below CH3 (about 60°) and well below F8H2 (about 77°): nothing suggests the PFAS-free monolayers repel
  oil the way the fluorinated one does.
- **Agents (evaluation package, PROTOCOL section 9, [`docs/agent-evaluation.md`](docs/agent-evaluation.md)).**
  Each study was fixed and its set frozen before scoring; all metrics are computed by code.
  An LLM reviewer catches 24/24 planted faults across six categories with 0/12 false alarms, against
  1/24 for the recorded checks alone, but the Judge alone, the Prosecutor alone and both together
  score the same, so this set cannot show value from the second agent. The Engineer chooses an
  acceptable action for 13/13 failed runs with no unsafe action. The Reporter passes all integrity rules
  on 18/18 summaries, and code rejects 32/32 tampered summaries. **The Scientist does worse than random
  selection** at budgets of 3 and 5 (it follows the textbook "denser is better" prior, which this model
  contradicts). The live round (5 off-grid coatings it proposed) is pending on the cluster.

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
.venv/bin/pytest -q                                   # tests, including the file lock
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
- The CF3 cap is not reproduced in the right direction by the force field; hexadecane needs the
  H–F correction (× 0.75) to come out right.
- 9 runs crashed with no error (exit 1, normal temperatures and energies), all on sparse 2.5/nm² alkyl
  coatings plus one F8H2 oil run; the cause is not diagnosed. They are recorded as rejected in `data/runs.csv`.
- PTFE, PDMS and wax surfaces from the original plan are not simulated.

## License

Code: MIT. Generated dataset (`data/`, `results/`): CC BY 4.0.
