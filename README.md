<p align="center">
  <img src="results/figures/banner.png" alt="ForeverFree: can a fluorine-free coating repel water as well as a fluorinated one?" width="100%">
</p>

<p align="center">
  <b><a href="https://lakshivs.github.io/foreverfree/">Interactive website</a></b> ·
  <a href="docs/agent-evaluation.md">Agent evaluation</a> ·
  <a href="PROTOCOL.md">Pre-registered protocol</a> ·
  <a href="data/runs.csv">Every simulation</a>
  <br>
  <sub>CSCI 596 Scientific Computing and Visualization · Final project · University of Southern California</sub>
</p>

<p align="center">
  <img src="results/figures/hero.gif" alt="Water droplets settling on a hydrocarbon coating and on a fluorinated coating" width="92%">
  <br>
  <sub><i>Water settling on a plain hydrocarbon coating (left) and on the fluorinated F8H2 coating (right). Every frame is a real saved simulation frame, and the gold circle is the fit used to measure the contact angle.</i></sub>
</p>

## Abstract

PFAS, known as forever chemicals, give rain jackets, food packaging and cookware their water and oil repellency, but they persist in the environment for decades and are now being restricted. This project asks whether a fluorine-free hydrocarbon coating can repel water as well as a fluorinated one when only its chain length and packing density are tuned. All-atom molecular dynamics simulations of water droplets were run on 22 model coatings using GPUs on the USC CARC cluster, 207 simulations and about 730 GPU-hours in total. A team of AI agents helped choose the simulations, diagnose failures, review every result and write the summaries, and each agent was tested on tasks with known answers. The best fluorine-free coatings come within about 3° of the fluorinated reference but stay below it in pre-registered tests on fresh simulations. Packing density matters more than chain length, and loosely packed chains do best. The AI reviewers caught every planted fault, while the AI scientist chose simulations worse than random picks. A live research round run by the agents worked, but it still needed a human to catch one false alarm.

## Key findings

| Question | Answer | Evidence |
| --- | --- | --- |
| Does a fluorine-free coating repel water as well as F8H2? | **No** | All three finalists fall 2.6° to 4.0° below F8H2 on fresh simulations |
| Does the model reproduce fluorine's advantage? | **Yes, in direction** | F8H2 beats CH3 by 4.5° in water and by 27° in oil, as in experiment |
| Can an AI reviewer catch faulty results? | **Yes** | 24 of 24 planted faults caught with no good runs rejected |
| Can an AI agent choose simulations better than chance? | **No** | Random picks found a top-3 coating more often |
| Can the agents run a research round on their own? | **With oversight** | 15 live simulations reviewed, one false alarm caught by a human |
| What is the best way to use the GPUs? | **One run per GPU** | One A40 is 2.2× faster than 32 CPU cores. Splitting one droplet over 2 GPUs gives only 1.32×, so runs went side by side instead |

## 1. Introduction

Per- and polyfluoroalkyl substances (PFAS) are the standard chemistry for repellent coatings. A densely fluorinated surface has very weak dispersion forces, so both water and oils bead up on it. The carbon–fluorine bond that makes these coatings work also makes them almost impossible to break down, and PFAS now appear in drinking water and in human blood worldwide. Regulators in Europe and the United States are restricting them, which leaves industry looking for fluorine-free replacements.

Hydrocarbon coatings are the obvious alternative, but in experiments they repel water less well than fluorinated ones and repel oil far less well. One open question is how much of that gap can be closed by design alone, by changing how long the chains are and how tightly they are packed. These two variables are hard to control independently in a laboratory. In a simulation they can be changed one at a time on an otherwise identical surface.

A second question concerns how the research itself is done. AI agents are increasingly proposed as autonomous scientists that plan experiments, run them and report results. Whether they can be trusted with real scientific work is still unclear, so this project uses agents throughout and measures how well each one performs.

## 2. Research questions

1. **Materials.** Can a fluorine-free hydrocarbon coating repel water as well as a fluorinated coating, when chain length and packing density are tuned?
2. **AI agents.** Can a team of AI agents carry out this research reliably, from choosing simulations to reporting results?

## 3. Methods

### 3.1 Simulation model

Each coating is a flat monolayer of chains anchored to a fixed base. A cylindrical water droplet is placed on top and allowed to spread or bead up until it settles. The angle the droplet makes with the surface is the contact angle. A higher angle means a more water-repellent coating.

| Setting | Value |
| --- | --- |
| Coatings | Alkyl chains CH3(CH2)n with 6 to 18 carbons, at 2.5, 3.5 or 4.6 chains/nm² |
| Fluorinated reference | F8H2, a fluorotelomer CF3(CF2)7(CH2)2 at 3.5 chains/nm² |
| Hydrocarbon reference | CH3, a C12 alkyl monolayer at 4.6 chains/nm², the packing of a real alkanethiol film |
| Force fields | OPLS-AA for the coating, SPC/E for water |
| Droplet | 3,000 water molecules, about 20,000 atoms in total |
| Dynamics | LAMMPS on GPUs, 300 K, 2 fs timestep, 0.5 ns settling and 1 ns measurement |

The contact angle is measured from a density map of the droplet. The edge of the droplet is placed where water reaches half its bulk density, a circle is fitted to that edge, and the angle follows from where the circle meets the surface. Each simulation is repeated with different random starting velocities, called seeds, so that the spread between seeds gives a confidence interval.

### 3.2 Study design

The study ran in two stages, and every decision was written down in [PROTOCOL.md](PROTOCOL.md) before the data it governs existed. The protocol is locked with SHA-256 checksums, so any later edit is visible.

1. **Screening.** A grid of 20 fluorine-free coatings was simulated with 3 seeds each. The three coatings with the highest angles became the finalists.
2. **Confirmation.** The finalists were simulated again with 8 to 9 new seeds that played no part in choosing them. Each finalist was compared with F8H2 and with CH3. A difference within ±2° counts as the same, and the confidence intervals are corrected for making three comparisons.

### 3.3 AI agent workflow

Five agents, each a call to Claude (claude-opus-5-5), handle the decisions. Plain Python code carries out every action and enforces rules that the agents cannot override. No agent runs commands directly, and every agent call is logged.

<p align="center"><img src="results/figures/workflow.png" alt="How the AI agents, plain code, the GPU cluster and the human reviewer work together" width="100%"></p>

| Agent | Job | Rule enforced by code |
| --- | --- | --- |
| Scientist | Chooses which coatings to simulate next | Only valid chain lengths and densities can be built |
| Engineer | Diagnoses crashed simulations and picks a fix | Every diagnosis must quote a real line from the log |
| Prosecutor | Argues against each result, citing evidence | Every objection must point to a real field in the data |
| Judge | Accepts, rejects or reruns each result | A run that failed an automatic check can never be accepted |
| Reporter | Writes the round summary | Numbers must match the registry, and claims must match the statistics |

Each agent was also scored on tasks whose correct answers were fixed in advance. The full design and results are in [docs/agent-evaluation.md](docs/agent-evaluation.md), and the rules are in [docs/agents.md](docs/agents.md).

### 3.4 Parallel computing

Every simulation computes its forces on a GPU through the LAMMPS GPU package, at about 3 GPU-hours per droplet. Runs are submitted as Slurm job arrays, so up to 36 independent simulations ran at once on the CARC Discovery cluster. Analysis of all trajectories is spread over CPU cores.

Two levels of parallelism are available. Inside one simulation, LAMMPS splits the box into regions with MPI, one rank per GPU or CPU core. Across simulations, every seed and coating is independent, so each one can run on its own GPU. A separate scaling study ([sims/scaling.py](sims/scaling.py)) measured the first level to decide how to use the second. It timed the same droplet system on 1 and 2 A40 GPUs, on 1, 2 and 4 P100 GPUs, and on 1 to 32 CPU cores. It also timed a system 4 times larger and a weak-scaling series in which the system grows with the number of GPUs. Results are in section 4.6.

## 4. Results

### 4.1 Packing density matters more than chain length

<p align="center"><img src="results/figures/grid_heatmap.png" alt="Water contact angle across chain length and packing density" width="85%"></p>

All 20 fluorine-free coatings fall within about 6° of each other. Packing density has the clearest effect. Every coating at 4.6 chains/nm² sits near 129.5° to 130°, while looser coatings at 2.5 and 3.5 chains/nm² reach 131° to 133°. Each additional chain per nm² lowers the angle by about 1.3°. Chain length has almost no effect. C6 at 2.5 chains/nm² could not be simulated because every seed crashed during set-up. The full ranking with confidence intervals is in [results/figures/ranking.png](results/figures/ranking.png).

### 4.2 The finalists fall short of the fluorinated coating

<p align="center"><img src="results/figures/finalists_stage2.png" alt="Stage 2 differences between each finalist and the two references" width="100%"></p>

On fresh simulations all three finalists are lower than F8H2, by 4.0°, 2.9° and 2.6°. Their screening lead mostly disappeared when they were simulated again, because the highest scores in a screen are partly luck. Compared with the plain CH3 coating, C14 at 3.5 chains/nm² is statistically the same, and the other two are inconclusive. Tuning chain length and packing alone therefore does not reach fluorinated water repellency in this model.

### 4.3 The model agrees with experiment in relative terms

<p align="center"><img src="results/figures/validation.png" alt="Gain of the fluorinated coating over the hydrocarbon coating, simulation and experiment" width="80%"></p>

In water the simulation ranks F8H2 above CH3, as experiments do, although the gap is smaller and all absolute angles are about 15° too high. For this reason only differences between coatings are interpreted. With hexadecane, an oil, the standard force field first placed F8H2 below CH3, which is the wrong order. A published correction that weakens the attraction between hydrogen and fluorine atoms by 25% restored the experimental result: 78.0° on F8H2 against 50.9° on CH3, close to the measured 80° and 48° to 50°. With that correction, oil droplets on the finalists averaged about 46° to 57°, at or below CH3 and far below F8H2. Oil droplets fluctuate too much to pass the pre-registered settling rule, so this oil comparison is descriptive only.

### 4.4 Water stays farther from fluorinated surfaces

<p align="center"><img src="results/figures/density_profiles.png" alt="Water density above each coating" width="70%"></p>

At the molecular level, water keeps a larger gap above the fluorinated coating. It reaches half its bulk density 2.29 Å above F8H2 and 1.98 Å above CH3, a difference of 0.31 Å. The first layer of water is also less dense on F8H2. This weaker contact is the molecular origin of the higher contact angle.

### 4.5 What the AI agents contributed

<p align="center"><img src="results/figures/agents_scorecard.png" alt="Agent performance on tests with known answers" width="100%"></p>

**Reviewing.** The Prosecutor and Judge caught all 24 faults planted in otherwise real results, across six categories, and rejected none of the 12 good runs. The automatic checks alone caught 1 of the 24. **Engineering.** The Engineer chose a safe fix for all 13 crashed runs in its test. **Reporting.** All 18 summaries written by the Reporter passed every integrity rule, and code rejected all 32 deliberately tampered summaries. **Choosing.** The Scientist did worse than random selection. It followed the textbook idea that denser packing is better, which this model contradicts.

**A real research round.** The agents then ran one round on the cluster by themselves. The Scientist proposed five new coatings between the grid points, and 15 simulations ran.

| Coating proposed by the Scientist | Mean water angle | Simulations accepted |
| --- | --- | --- |
| C8 at 3.0 chains/nm² | 133.0° | 3 |
| C11 at 3.0 chains/nm² | 133.0° | 3 |
| C7 at 3.5 chains/nm² | 132.2° | 3 |
| C12 at 4.0 chains/nm² | 130.9° | 1 |
| C10 at 2.0 chains/nm² | crashed during set-up | 0 |

None of the new coatings beat F8H2, which averaged 134.4° over 12 seeds. The reviewers accepted 10 runs and sent 5 back. Three of those had crashed, one had failed an automatic check, and one was a false alarm. The Judge flagged a clean run because its two halves agreed almost exactly, which looked suspicious but was a coincidence. A human reviewer found the error by reading the raw trajectory. The Engineer correctly passed the three crashes to a human instead of resubmitting them. The round worked end to end, but it needed human oversight to get every call right.

### 4.6 Parallel performance

<p align="center"><img src="results/figures/scaling.png" alt="Strong scaling on GPUs and CPU cores, and weak scaling on GPUs" width="100%"></p>

| Hardware | Atoms | Speed (ns/day) | Speed-up | Parallel efficiency |
| --- | --- | --- | --- | --- |
| 1 CPU core (AMD EPYC) | 20,856 | 1.03 | 1.0× | 100% |
| 8 CPU cores | 20,856 | 2.11 | 2.0× | 26% |
| 16 CPU cores | 20,856 | 3.40 | 3.3× | 21% |
| 32 CPU cores | 20,856 | 7.38 | 7.1× | 22% |
| 1 A40 GPU | 20,856 | 16.28 | 15.8× over 1 core | — |
| 2 A40 GPUs | 20,856 | 21.54 | 1.32× over 1 GPU | 66% |
| 1 A40 GPU | 83,424 | 3.65 | — | — |
| 2 A40 GPUs | 83,424 | 6.13 | 1.68× over 1 GPU | 84% |

**One GPU outperforms a full CPU node.** A single A40 runs the droplet 15.8 times faster than one CPU core and 2.2 times faster than 32 cores. On CPUs the efficiency drops to about 25% beyond 8 cores, because a 20,000-atom box split 32 ways leaves each core too few atoms to hide communication.

**Bigger systems scale better.** Splitting one droplet across 2 GPUs gives only 1.32×, since each GPU then has about 10,000 atoms and spends much of each step exchanging boundary atoms. With 4 times as many atoms the same 2 GPUs reach 1.68× (84%), because the computation grows with volume while the communication grows only with the boundary. In the weak-scaling test, doubling both the system and the GPUs kept 77% of the single-GPU speed.

**This decided how the campaign ran.** Two GPUs on one droplet produce 1.32 droplets' worth of simulation per unit of time. The same two GPUs on two separate droplets produce 2. All 207 production runs therefore used one GPU each and ran side by side as job arrays, which is close to perfectly parallel because the runs never communicate. Splitting a single simulation across GPUs would only pay off for systems several times larger than ours.

**Up to 4 GPUs (P100 series).** The 4-GPU A40 cases never got two free nodes at once, so the whole GPU set was repeated on Tesla P100 GPUs, which were idle. Every point in this series uses the same GPU type; 4 GPUs means 2 nodes × 2 GPUs, so it includes communication between nodes.

<p align="center"><img src="results/figures/scaling_p100.png" alt="Strong and weak scaling on 1, 2 and 4 P100 GPUs" width="100%"></p>

| P100 GPUs | One droplet (20,856 atoms) | 4× system (83,424 atoms) | Weak scaling (system grows with GPUs) |
| --- | --- | --- | --- |
| 1 | 12.3 ns/day, 1.0× | 2.8 ns/day, 1.0× | 100% |
| 2 | 20.2 ns/day, 1.64× (82%) | 5.3 ns/day, 1.88× (94%) | 86% |
| 4 | 23.5 ns/day, 1.91× (48%) | 9.3 ns/day, 3.30× (83%) | 76% |

The P100 series confirms the A40 picture and extends it to 4 GPUs. One droplet gains almost nothing from the third and fourth GPU (1.64× to 1.91×), while the 4× system still runs at 83% efficiency on 4 GPUs. The weak-scaling efficiency stays at 76% with the system spread over two nodes. A repeat of the same series on V100 GPUs ([results/scaling_v100.json](results/scaling_v100.json)) gives the same shape: one droplet 1.87× on 4 GPUs (47%), the 4× system 3.43× (86%), weak scaling 73% at 4 GPUs. An L40S series reached only 1 and 2 GPUs before the deadline and showed speed-ups above 2× on 2 GPUs, which points to an unusually slow single-GPU run; it is kept in [results/scaling_l40s.json](results/scaling_l40s.json) but not used.

The 32-core run landed on a slightly different CPU model (EPYC 7313 instead of 7282). Raw timings are in [results/scaling.json](results/scaling.json) (A40, CPU) and [results/scaling_p100.json](results/scaling_p100.json) (P100).

## 5. Interactive website

<p align="center">
  <a href="https://lakshivs.github.io/foreverfree/"><img src="docs/media/website_tour.gif" alt="A walkthrough of the ForeverFree website" width="92%"></a>
  <br>
  <sub><i>A 37-second tour of the website: the home page, the coating gallery, one coating with its water and then its oil droplet settling, and the full results. Click the image to open the site.</i></sub>
</p>

The website shows every coating as a three-dimensional droplet built from the real atom positions. Each droplet can be rotated, cut away and replayed as it settles. The results pages hold the interactive versions of the figures above. Full-quality videos are in [docs/media/website_tour.mp4](docs/media/website_tour.mp4) and [results/hero.mp4](results/hero.mp4).

## 6. Discussion

**The answer depends on how the surface is defined.** A contact angle needs a surface height, and there is more than one reasonable choice. The planned analysis places the surface at the tips of the coating chains. A second analysis, added afterwards and treated as exploratory, places it where the water density reaches half its bulk value. Under that second definition the advantage of F8H2 over CH3 shrinks from 4.1° to 3.0°, the density trend becomes steeper, and C14 at 2.5 chains/nm² comes out higher than F8H2. The "no" answer therefore holds for the planned analysis, but it is not robust to this choice. Both versions are shown on the website.

**Why loose packing helps.** Loosely packed chains tilt and leave a rougher, more mobile surface, which may raise the apparent angle in this model. Real hydrocarbon films behave differently, as densely packed films are usually the most repellent. The trend is reported but not used to make any design claim.

**What the agents showed.** The agents were strongest where the task has a clear answer that can be checked against evidence, such as reviewing a result or diagnosing a crash. They were weakest at scientific judgement, where the Scientist relied on general knowledge instead of the data in front of it. Code-enforced rules and human review remained necessary throughout.

**Limitations.**

- The coatings are flat and nanoscale. Fabric texture, roughness, durability, toxicity and cost are not modelled.
- Absolute angles are about 15° above experiment, so only differences between coatings are interpreted.
- The oil results depend on a published force-field correction, and the oil follow-up is descriptive only.
- Fourteen simulations crashed without an error message, 13 of them on loosely packed coatings at 2.0 or 2.5 chains/nm², and the cause was not found. They are recorded as rejected.
- The fault-detection tests used faults designed by the same team that wrote the agent prompts, so they are not fully blind.
- The 4-GPU scaling points come from P100 GPUs, since the matching A40 cases never got two free nodes. Each GPU series is internally consistent, but the A40 and P100 speeds are not directly comparable.

## 7. Conclusion

In this model, no fluorine-free hydrocarbon coating matched the water repellency of the fluorinated F8H2 coating. The best candidates came within about 3°, and loosely packed chains worked best. The model reproduces the direction of fluorine's advantage, and the molecular picture shows water keeping a wider gap above fluorinated surfaces. AI agents proved reliable at reviewing, diagnosing and reporting when their rules are enforced by code, but they were not good at choosing what to study and still needed human oversight in a live round.

## Repository

| Folder | Contents |
| --- | --- |
| [`sims/`](sims/) | Builders for each stage, screening, statistics and figures |
| [`tools/`](tools/) | Force field, surface builder, contact-angle fit, checks, Slurm, checksum lock |
| [`agents/`](agents/) | The five agents, their benchmarks and the fault study |
| [`data/`](data/) | Every simulation in [`runs.csv`](data/runs.csv), reviews and the fault set |
| [`results/`](results/) | Every number and figure, each produced by a script in this repository |
| [`docs/`](docs/) | The website, the agent evaluation, human decisions and the research plan |

Every human decision that departed from the protocol is recorded in [docs/human-decisions.md](docs/human-decisions.md).

## References

1. Graupe M. *et al.* Self-assembled monolayers of CF3-terminated alkanethiols on gold. *Colloids Surf. A* **154**, 239–244 (1999).
2. Colorado R. Jr. & Lee T. R. Wettabilities of self-assembled monolayers on gold generated from progressively fluorinated alkanethiols. *Langmuir* **19**, 3288–3296 (2003).
3. Jorgensen W. L., Maxwell D. S. & Tirado-Rives J. Development and testing of the OPLS all-atom force field. *J. Am. Chem. Soc.* **118**, 11225–11236 (1996).
4. Watkins E. K. & Jorgensen W. L. Perfluoroalkanes: conformational analysis and liquid-state properties. *J. Phys. Chem. A* **105**, 4118–4125 (2001).
5. Berendsen H. J. C., Grigera J. R. & Straatsma T. P. The missing term in effective pair potentials. *J. Phys. Chem.* **91**, 6269–6271 (1987).
6. Song W., Rossky P. J. & Maroncelli M. Modeling alkane + perfluoroalkane interactions using all-atom potentials. *J. Chem. Phys.* **119**, 9145–9162 (2003).
7. Thompson A. P. *et al.* LAMMPS, a flexible simulation tool for particle-based materials modeling. *Comput. Phys. Commun.* **271**, 108171 (2022).

## Acknowledgements

Simulations ran on the Discovery cluster of the USC Center for Advanced Research Computing. This project was completed for CSCI 596, taught by Prof. Aiichiro Nakano. The agents use Claude by Anthropic.

## License

Code is released under the MIT license. The generated data in `data/` and `results/` is released under CC BY 4.0.
