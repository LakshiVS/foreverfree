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
  <sub><i>Water settling on a plain hydrocarbon coating (left) and on the fluorinated F8H2 coating (right). Every frame is a saved simulation frame, and the gold circle is the fit used to measure the contact angle.</i></sub>
</p>

<p align="center">
  <b>22</b> coatings &nbsp;·&nbsp; <b>207</b> all-atom simulations &nbsp;·&nbsp; GPU job arrays on USC CARC &nbsp;·&nbsp; <b>5</b> AI agents
</p>

## 1. Introduction

PFAS, known as forever chemicals, make rain jackets, food packaging and cookware repel water and oil. The carbon–fluorine bond behind that repellency is also almost impossible to break down, so PFAS now persist in drinking water and in human blood, and regulators in Europe and the United States are restricting PFAS use. Hydrocarbon coatings are the obvious fluorine-free alternative, but in experiments hydrocarbon surfaces repel water less well.

**Objective.** Determine, with GPU-accelerated molecular simulation, whether a fluorine-free coating can be designed to repel water as well as a fluorinated one, and measure whether AI agents can carry out that research reliably.

**Research questions.**

1. **Materials.** Can a fluorine-free hydrocarbon coating match the water repellency of the fluorinated F8H2 coating when only its chain length and packing density are tuned?
2. **AI agents.** Can a team of AI agents choose the simulations, handle failures, review every result and report the findings without introducing errors?

## 2. Methods

**Simulation.** Each coating is a flat layer of hydrocarbon chains, 6 to 18 carbons long, packed at 2.5, 3.5 or 4.6 chains per nm². A droplet of 3,000 water molecules, about 20,000 atoms in all, settles on the coating in LAMMPS with the OPLS-AA and SPC/E force fields. The contact angle comes from a circle fitted to the droplet edge, and a higher angle means a more water-repellent coating. Each coating is simulated with several random seeds to give a confidence interval.

**Study design.** Twenty fluorine-free coatings were screened with 3 seeds each. The three best became finalists and were simulated again with 8 to 9 fresh seeds, then compared with the fluorinated F8H2 coating and a plain CH3 hydrocarbon coating. Every test and threshold was fixed in a [pre-registered protocol](PROTOCOL.md) before the data existed.

**GPU computing.** Every simulation runs on its own GPU through the LAMMPS GPU package, and Slurm job arrays launch dozens of simulations side by side on the USC CARC Discovery cluster. A separate scaling study measured whether splitting one simulation across several GPUs would be faster. The answer decided how the whole campaign ran (section 3.2).

**AI agents.** Five Claude agents make the decisions in each research round. Plain Python carries out every action and enforces rules that no agent can override, and a human signs off each round.

<p align="center"><img src="results/figures/agent_workflow.png" alt="AI agent workflow: plan, run, check, decide and report, with the rules enforced in code" width="100%"></p>

## 3. Results

### 3.1 No fluorine-free coating matched the fluorinated one

<p align="center"><img src="results/figures/finalists_stage2.png" alt="Difference in water contact angle between each finalist and the two reference coatings" width="100%"></p>

On fresh simulations all three finalists fall 2.6° to 4.0° below F8H2, and the top-ranked finalist is statistically the same as the plain CH3 coating. Packing density mattered more than chain length, and loosely packed chains did best, but tuning these two variables alone does not reach fluorinated water repellency in this model.

| Question | Answer | Evidence |
| --- | --- | --- |
| Does a fluorine-free coating repel water as well as F8H2? | **No** | All three finalists fall 2.6° to 4.0° below F8H2 |
| Does the model reproduce fluorine's advantage? | **Yes** | F8H2 beats CH3 in water and, after a published correction, in oil, as in experiment |
| Is one GPU per simulation the best use of the cluster? | **Yes** | One GPU beats 32 CPU cores, and two GPUs on one droplet give at most 1.7×, against 2× for two separate droplets |
| Can AI reviewers catch faulty results? | **Yes** | 24 of 24 planted faults caught, no good runs rejected |
| Can an AI agent choose simulations better than chance? | **No** | Random picks found a top-3 coating more often |
| Can the agents run a research round unassisted? | **With oversight** | 15 live simulations reviewed, one false alarm caught by the human reviewer |

### 3.2 GPU utilization and parallel performance

<p align="center"><img src="results/figures/gpu_timeline.png" alt="Number of GPUs running at once over the campaign, by GPU type" width="100%"></p>

Each stage of the campaign was launched as a Slurm job array, and during the busiest stages the number of GPUs in use came close to the per-user limit of the cluster, so the available hardware was used well. Running the 60 screening simulations side by side finished the stage 18 times faster than one GPU running the simulations one after another, and 68% of the simulation time produced accepted results.

<p align="center"><img src="results/figures/scaling_summary.png" alt="Scaling study: GPU against CPU, strong scaling, weak scaling, and throughput per strategy" width="100%"></p>

A single GPU simulates a droplet 12 to 16 times faster than one CPU core and 1.7 to 2.2 times faster than a full 32-core CPU node. Splitting one droplet across GPUs scales poorly: two GPUs give 1.3 to 1.7 times the speed of one. An Amdahl's-law fit to the P100 and V100 timings gives a serial fraction of 0.20 for one droplet, which caps the speed-up at 5 times however many GPUs are added. A system 4 times larger has a serial fraction of only 0.06 and reaches 3.3 to 3.4 times on 4 GPUs. Two GPUs running two separate droplets always give 2 times, so the campaign ran one simulation per GPU and scaled almost perfectly with the number of GPUs.

**Weak scaling.** When the system grows with the number of GPUs, from one droplet on 1 GPU to a system twice as large on 2 GPUs and four times as large on 4 GPUs, the time per step should stay constant in the ideal case. The measured weak-scaling efficiency is 86% on 2 P100 or V100 GPUs (77% on 2 A40 GPUs), and 76% on 4 P100 GPUs and 73% on 4 V100 GPUs, where the 4 GPUs sit on 2 nodes and communicate over the network. Larger problems therefore keep most of the per-GPU speed, which confirms that a multi-GPU domain decomposition becomes worthwhile only once each GPU holds substantially more atoms than one droplet provides.

<p align="center"><img src="results/figures/time_breakdown.png" alt="Time per simulation step split into short-range forces, bonded forces, long-range electrostatics, thermostat and communication" width="90%"></p>

The LAMMPS timing breakdown shows where each step goes. The GPU computes the short-range forces in only about 5% of the step. Most of the time, about 80%, goes to the bonded forces of the coating chains and the long-range electrostatics, which this LAMMPS build runs largely on the CPU core that drives each GPU. Adding a second GPU halves the bonded-force time, but the long-range electrostatics shrink only from 5.2 to 3.5 ms per step, because the fast Fourier transforms behind that term need communication between all GPUs. That part is the serial fraction in the Amdahl fit, and it explains why the GPUs themselves are underused. A build that keeps all force terms on the GPU, such as the LAMMPS KOKKOS package, is the clear next step.

**Same answer on any number of processors.** Every timing run starts from the same saved droplet, so the energy after the warm-up must match. On 1 and 2 GPUs of all three types it matches to every printed digit (−34,415.85 kcal/mol), and the 4× system agrees to 7 significant digits on 1, 2 and 4 GPUs. One case failed. With one droplet on 4 GPUs, LAMMPS split the thin droplet layer vertically into a 2 × 1 × 2 processor grid, and the energy jumped to +580,508 kcal/mol during warm-up. That run gave a misleading 1.9× speed-up and is excluded from every figure.

**Packing droplets onto one GPU.** One droplet keeps a P100 only 15% busy and uses 449 MiB of its 16 GB. Running 2 and 4 independent droplets on the same GPU at the same time ([results/gpu_utilisation.json](results/gpu_utilisation.json)) raised GPU use to 29% and 51%, and each droplet slowed only from 12.2 to about 11 ns/day. Together, the packed droplets produced 1.9 and 3.6 times the simulation of one droplet on the same GPU. For a screening campaign of many small, independent runs, packing several droplets per GPU would have cut the GPU time needed by roughly a factor of 3.5.

| Droplets on one P100 | ns/day each | Total ns/day | Throughput vs one | GPU use | GPU memory |
| --- | --- | --- | --- | --- | --- |
| 1 | 12.2 | 12.2 | 1.0× | 15% | 449 MiB |
| 2 | 11.5 | 23.1 | 1.9× | 29% | 895 MiB |
| 4 | 10.7 to 11.3 | 44.2 | 3.6× | 51% | 1,787 MiB |

**Parallel analysis.** Measuring contact angles from the raw trajectories is custom Python code ([tools/parallel_analysis.py](tools/parallel_analysis.py)), and every run is independent, so it spreads over CPU processes with Python multiprocessing. Re-measuring 39 screening runs took 51 s on 1 process and 3.9 s on 16, a 13.1× speed-up (82% efficiency), with near-perfect scaling up to 8 processes ([results/analysis_speedup.json](results/analysis_speedup.json)). The angles from every process count are identical to the serial ones.

| Processes | 1 | 2 | 4 | 8 | 16 |
| --- | --- | --- | --- | --- | --- |
| Time (s) | 51.0 | 24.0 | 12.5 | 6.4 | 3.9 |
| Speed-up | 1.0× | 2.1× | 4.1× | 8.0× | 13.1× |

### 3.3 Visualization

Visualization is used at three levels, each built from the saved atom positions rather than drawn by hand.

- **3D web viewer.** The [interactive website](https://lakshivs.github.io/foreverfree/) renders every coating and droplet in three.js from the simulation trajectories. The water surface is reconstructed from the atomic density with marching cubes, and the fitted contact-angle circle, cutaways and periodic images can be switched on.
- **Rendered animation.** The droplet animation at the top of this page was recorded frame by frame from the same viewer.
- **Data figures.** Every chart on this page is generated by a script from the result files, so each figure can be regenerated from the data.

<p align="center">
  <a href="https://lakshivs.github.io/foreverfree/media/website_tour.mp4"><img src="docs/media/website_tour.gif" alt="A walkthrough of the ForeverFree website" width="92%"></a>
  <br>
  <sub><i>Tour of the website: the coating gallery, one coating with its water and then its oil droplet settling, and the results. Select the image to open it as a video with pause and play; the <a href="https://lakshivs.github.io/foreverfree/">website itself</a> is linked at the top.</i></sub>
</p>

### 3.4 AI agents

<p align="center"><img src="results/figures/agents_scorecard.png" alt="Agent performance on tests with known answers" width="100%"></p>

On tests with known answers, the Prosecutor and Judge caught all 24 planted faults without rejecting any good run, against 1 of 24 for the automatic checks alone. The Engineer chose a safe fix for every crashed run, and every Reporter summary passed the integrity rules. The Scientist chose simulations worse than random picks, because it followed the textbook expectation that denser packing is better, which this model contradicts. In a live round on the cluster the agents proposed five new coatings, ran and reviewed 15 simulations, and found none that beat F8H2. The Judge raised one false alarm, which the human reviewer caught.

## 4. Conclusion

- **Materials.** No fluorine-free hydrocarbon coating matched the fluorinated F8H2 coating. The best came within about 3°, and water keeps a wider gap above fluorinated surfaces.
- **Computing.** One GPU per simulation, launched as Slurm job arrays, was the most efficient use of the cluster and completed the screening 18 times faster than a single GPU. Strong scaling of one droplet is limited by CPU-side work, while weak scaling keeps 73% to 86% efficiency up to 4 GPUs.
- **AI agents.** The agents were reliable at reviewing, diagnosing and reporting under code-enforced rules, but poor at choosing what to study, and still needed human oversight.

<details>
<summary><b>Additional results</b></summary>

<br>

**Chain length and packing.** All 20 coatings fall within about 6° of each other. Every coating at 4.6 chains/nm² sits near 130°, while looser coatings reach 131° to 133°. C6 at 2.5 chains/nm² could not be simulated because every seed crashed during set-up.

<p align="center"><img src="results/figures/grid_heatmap.png" alt="Water contact angle across chain length and packing density" width="85%"></p>

**Agreement with experiment.** The model ranks F8H2 above CH3 in water, as experiments do, although all absolute angles are about 15° too high, so only differences are interpreted. For hexadecane the standard force field gave the wrong order. A published correction that weakens the hydrogen–fluorine attraction by 25% restored it: 78.0° on F8H2 against 50.9° on CH3, close to the measured 80° and 48° to 50°.

<p align="center"><img src="results/figures/validation.png" alt="Gain of the fluorinated coating over the hydrocarbon coating, simulation and experiment" width="80%"></p>

**Molecular picture.** Water reaches half its bulk density 2.29 Å above F8H2 and 1.98 Å above CH3, and its first layer is less dense on F8H2.

<p align="center"><img src="results/figures/density_profiles.png" alt="Water density above each coating" width="70%"></p>

**Live agent round.**

| Coating proposed by the Scientist | Mean water angle | Simulations accepted |
| --- | --- | --- |
| C8 at 3.0 chains/nm² | 133.0° | 3 |
| C11 at 3.0 chains/nm² | 133.0° | 3 |
| C7 at 3.5 chains/nm² | 132.2° | 3 |
| C12 at 4.0 chains/nm² | 130.9° | 1 |
| C10 at 2.0 chains/nm² | crashed during set-up | 0 |

F8H2 averaged 134.4° over 12 seeds. The false alarm was a clean run whose two halves agreed almost exactly, which looked suspicious but was a coincidence.

**Scaling measurements.**

| Hardware | One droplet, 20,856 atoms | 4× system, 83,424 atoms | Weak scaling |
| --- | --- | --- | --- |
| 1 CPU core / 32 CPU cores | 1.0 / 7.4 ns/day | | |
| 1 / 2 A40 GPUs | 16.3 / 21.5 ns/day (1.32×) | 3.7 / 6.1 ns/day (1.68×) | 77% at 2 GPUs |
| 1 / 2 P100 GPUs, 4 excluded | 12.3 / 20.2 ns/day (1.64× at 2) | 2.8 / 5.3 / 9.3 ns/day (3.30× at 4) | 76% at 4 GPUs |
| 1 / 2 V100 GPUs, 4 excluded | 13.5 / 22.9 ns/day (1.69× at 2) | 2.9 / 5.6 / 9.9 ns/day (3.43× at 4) | 73% at 4 GPUs |

Four GPUs means 2 nodes with 2 GPUs each. The one-droplet 4-GPU runs are excluded because the energies of those runs did not reproduce the 1-GPU run. Speeds are the LAMMPS performance lines of a 2,000-step timed run after a 200-step warm-up. The per-section timings and energy checks are in [results/scaling_breakdown.json](results/scaling_breakdown.json). Raw timings are in [results/scaling.json](results/scaling.json), [results/scaling_p100.json](results/scaling_p100.json) and [results/scaling_v100.json](results/scaling_v100.json). Job start and end times from the cluster are in [data/slurm_gpu_jobs.csv](data/slurm_gpu_jobs.csv).

</details>

<details>
<summary><b>Limitations</b></summary>

<br>

- **Surface definition.** A contact angle needs a surface height. The planned analysis places it at the chain tips. An exploratory analysis that places it where water reaches half its bulk density shrinks the F8H2 advantage from 4.1° to 3.0° and ranks C14 at 2.5 chains/nm² above F8H2, so the answer depends on this choice.
- **Model surfaces.** The coatings are flat and nanoscale. Fabric texture, roughness, durability, toxicity and cost are not modelled.
- **Absolute angles.** Angles run about 15° above experiment, so only differences between coatings are interpreted.
- **Oil.** Oil results depend on a published force-field correction. Oil droplets on the finalists averaged 46° to 57°, far below F8H2, but oil droplets fluctuate too much to pass the settling rule, so the oil comparison is descriptive.
- **Crashes.** Fourteen simulations crashed without an error message, 13 on loosely packed coatings, and the cause was not found.
- **Agent tests.** The planted faults were designed alongside the agent prompts, so the fault tests are not fully blind.

</details>

<details>
<summary><b>Repository, references and acknowledgements</b></summary>

<br>

| Folder | Contents |
| --- | --- |
| [`sims/`](sims/) | Builders for each stage, screening, statistics and scaling |
| [`tools/`](tools/) | Force field, surface builder, contact-angle fit, checks, Slurm, figures |
| [`agents/`](agents/) | The five agents, the agent benchmarks and the fault study |
| [`data/`](data/) | Every simulation in [`runs.csv`](data/runs.csv), cluster job times, reviews and the fault set |
| [`results/`](results/) | Every number and figure, each produced by a script in this repository |
| [`docs/`](docs/) | The website, the agent evaluation, human decisions and the research plan |

Every human decision that departed from the protocol is recorded in [docs/human-decisions.md](docs/human-decisions.md).

1. Graupe M. *et al.* Self-assembled monolayers of CF3-terminated alkanethiols on gold. *Colloids Surf. A* **154**, 239–244 (1999).
2. Colorado R. Jr. & Lee T. R. Wettabilities of self-assembled monolayers on gold generated from progressively fluorinated alkanethiols. *Langmuir* **19**, 3288–3296 (2003).
3. Jorgensen W. L., Maxwell D. S. & Tirado-Rives J. Development and testing of the OPLS all-atom force field. *J. Am. Chem. Soc.* **118**, 11225–11236 (1996).
4. Watkins E. K. & Jorgensen W. L. Perfluoroalkanes: conformational analysis and liquid-state properties. *J. Phys. Chem. A* **105**, 4118–4125 (2001).
5. Berendsen H. J. C., Grigera J. R. & Straatsma T. P. The missing term in effective pair potentials. *J. Phys. Chem.* **91**, 6269–6271 (1987).
6. Song W., Rossky P. J. & Maroncelli M. Modeling alkane + perfluoroalkane interactions using all-atom potentials. *J. Chem. Phys.* **119**, 9145–9162 (2003).
7. Thompson A. P. *et al.* LAMMPS, a flexible simulation tool for particle-based materials modeling. *Comput. Phys. Commun.* **271**, 108171 (2022).

Simulations ran on the Discovery cluster of the USC Center for Advanced Research Computing. This project was completed for CSCI 596, taught by Prof. Aiichiro Nakano. The agents use Claude by Anthropic.

Code is released under the MIT license. The generated data in `data/` and `results/` is released under CC BY 4.0.

</details>
