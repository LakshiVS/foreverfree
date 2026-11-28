# ForeverFree — Project Requirements

Nov 4, 2026 · @Lakshi VS

ForeverFree is a CSCI 596 final project: a team of LLM agents that plans, runs and checks parallel GPU molecular-dynamics simulations of water and oil droplets on candidate PFAS-free coatings, then ranks them against PFAS baselines. The GitHub repository was due Dec 11, 2026; **moved to Dec 2, 2026 (Nov 23)** — see the revised schedule in the research plan, section 11.

**Note (Nov 18):** where this doc differs from the Research Workflow and Risk Plan, the plan wins. Key changes there: 15–20 coatings with 3–5 replicas, hexadecane as the primary metric, mW conditional on calibration, references CH3 / CF3-capped / F8H2, five agents (adds Prosecutor), Bayesian-optimization baseline, fault-injection benchmark, and the visualization system.

## 1. Goals and success criteria

The project is done when an agent-run campaign has ranked at least 15 coatings (target 30, set by measured run cost) by water and oil contact angle, every accepted result has passed the Skeptic, and the repo shows it with plots, renders and a video. Priorities: **Must** = needed to pass and present; **Should** = makes it strong; **Could** = stretch.

| ID | Goal | Measurable target | Priority |
| --- | --- | --- | --- |
| G1 | Agent team runs the screening end to end | Scientist → Engineer → Skeptic → Reporter loop completes at least 3 rounds with no manual edits to inputs | Must |
| G2 | Rank PFAS-free coatings against PFAS baselines | N candidates with water contact angles, where N = GPU budget ÷ measured cost per run (floor 15, target 30); top 5–10 also with hexadecane | Must |
| G3 | Results are trustworthy | Every accepted run passes all Skeptic checks (section 4); top 3 confirmed with all-atom water and 3 independent seeds | Must |
| G4 | Measure what the Skeptic catches | Report % of runs rejected and why, and how the ranking would change if rejected runs had been kept | Must |
| G5 | Show parallel speed-up | Throughput (runs per GPU-hour) and wall time at 1 and 4 concurrent jobs (16 only if the queue allows) | Should |
| G6 | Sanity-check the physics | PTFE/CF3 baseline gives a higher water contact angle than PDMS/CH3; simulated ranking agrees in direction with published trends | Must |
| G7 | Compare agents against a plain baseline | Agent-chosen candidates vs a fixed grid of the same budget: which finds the best coating with fewer runs | Should |
| G8 | Publish a reusable dataset | All runs (accepted and rejected) as CSV plus inputs, under an open license | Should |
| G9 | Portfolio-ready repo | README with GIF + headline number, reproducible scripts, CI test, 60–90 s demo video | Must |

## 2. Scope

The project screens model coating surfaces in simulation only; it makes no claims about real fabrics, toxicity or durability.

**In scope**

- Flat, nanoscale model surfaces: self-assembled monolayers (CH3-, CF3-terminated alkyl chains), grafted PDMS, alkyl silanes C8–C18, paraffin wax slab, PTFE slab, C6 fluorotelomer monolayer.
- Variables per surface: chain length, grafting density, terminal group.
- Two probe liquids: water (wetting) and n-hexadecane (oil repellency).
- Static contact angle from equilibrated droplets.
- LLM agent orchestration, Skeptic validation, parallel job submission on CARC.
- Visualization: droplet renders, ranking plots, agent-activity video.

**Out of scope**

- Woven fabric geometry, micro-roughness and the lotus-type texture (Could: one rough-surface test if time allows).
- Toxicity, biodegradability, durability under washing or abrasion.
- Dynamic angles (advancing/receding, roll-off) and droplet impact.
- Quantum-accurate or machine-learned force fields.
- Training new ML models (the agents use an off-the-shelf LLM API).

## 3. System architecture

The agents never touch the cluster directly: they call schema-checked Python tools, which submit LAMMPS jobs to CARC and write every result to the data store.

&#91;embedded content: system architecture · agents, tools, CARC, data\]

The Skeptic (highlighted) reads results through the same tools but cannot change inputs or jobs.

## 4. Agent requirements

Each agent is an LLM call with a fixed role prompt, a small set of Python tools, and structured JSON output; no agent can both produce and approve a result.

| Agent | Inputs | Outputs | Tools it may call | Rules |
| --- | --- | --- | --- | --- |
| Scientist | Candidate catalogue; accepted results so far; remaining GPU budget | Next batch of 5–10 candidates, each with a one-line reason | `list_candidates`, `get_results` | Must stay within the round budget; must include at least one "exploration" pick per round |
| Engineer | Candidate specs from Scientist | Built surfaces, LAMMPS inputs, Slurm job IDs | `build_surface`, `write_lammps_input`, `submit_job`, `job_status`, `read_log` | May fix and resubmit a crashed job at most 2 times; never edits analysis or check code |
| Skeptic | Finished run outputs | Pass or reject per run, with the failed check named | `check_energy`, `check_equilibration`, `measure_angle`, `compare_halves`, `request_rerun` | Read-only on results; cannot change inputs; must re-measure the angle itself rather than trust the Engineer's number |
| Reporter | Accepted results; rejection log | Ranking table, plots, OVITO renders, round summary in Markdown | `plot_ranking`, `render_droplet`, `write_summary` | Reports only accepted runs as results; always reports the rejection count |

### Functional requirements

| ID | Requirement | Priority |
| --- | --- | --- |
| A1 | Orchestrator runs rounds: Scientist → Engineer → (jobs) → Skeptic → Reporter, then back to Scientist | Must |
| A2 | Every agent message, tool call and decision is logged to `logs/round_<n>.jsonl` with a timestamp | Must |
| A3 | Tool calls are validated against a JSON schema; invalid calls are rejected, not executed | Must |
| A4 | Hard GPU-hour budget per round and per campaign; the orchestrator stops when it is spent | Must |
| A5 | Single-agent baseline mode: one agent does all four jobs, with no Skeptic, for the G4 comparison | Should |
| A6 | Grid baseline mode: fixed candidate list, no Scientist, same budget, for G7 | Should |
| A7 | Resume from the last completed round after a crash or job-queue delay | Should |
| A8 | (Dropped for this term) LLM provider swappable via config | Could |

**Added after review (Nov 17):**

- **A9 Pre-check (Must):** before any full job, run a 1,000-step smoke test and validate the input (atom counts, box size, no overlapping atoms). A failed pre-check costs minutes, not GPU-hours.
- **A10 LLM decides, Python executes (Must):** agents only return structured choices (e.g. candidate + density); Python builds every input and Slurm script. No agent ever writes or runs shell commands on CARC.
- **A11 Run registry is the single source of truth (Must):** every agent reads and writes `runs.csv` through one module; a run's status moves planned → pre-checked → submitted → finished → passed/rejected.

### Skeptic checks (a run must pass all)

| Check | Pass condition (starting thresholds, to tune in week 1) |
| --- | --- |
| Run completed | LAMMPS exited normally; all expected output files present |
| Temperature control | Mean temperature within ±5 K of 300 K over production |
| Equilibrated | Contact angle from first and second half of production differs by under 5° |
| Droplet intact | Single droplet cluster; under 2% of molecules evaporated or detached |
| Surface intact | Coating atoms' mean displacement stays within a set bound (no peeling or melting) |
| Angle physically sensible | Between 0° and 180°, with circle-fit error below a set threshold |
| Reproducible (top candidates only) | 3 seeds agree within ±4° |

**Technical vs scientific validation.** The Skeptic checks *technical* validity only: did this run work? *Scientific* validity (does the setup reproduce known physics?) is a separate gate, V1–V4 in section 5, which must pass before any agent campaign starts. A run can pass every Skeptic check and still be wrong if the force field is wrong; the physics gate is what guards against that.

## 5. Simulation requirements

Screening uses fast, cheaper settings; the top candidates are re-run at full detail. All numbers below are starting values to confirm in week 1.

### System setup

| Item | Screening tier | Confirmation tier (top 3–5) |
| --- | --- | --- |
| Engine | LAMMPS with GPU or KOKKOS package | Same |
| Water model | Coarse-grained mW (one bead per molecule) | SPC/E or TIP4P/2005 all-atom |
| Oil probe | United-atom hexadecane (e.g. TraPPE-UA) | All-atom (e.g. OPLS-AA) |
| Coating force field | OPLS-AA or GAFF for alkyl, PDMS, fluorocarbon chains | Same |
| Droplet size | About 2,000 water molecules | About 4,000–8,000 molecules |
| Droplet shape | Cylindrical droplet spanning the periodic box (removes line-tension size effects) | Cylindrical, plus one spherical check |
| Surface | Slab of about 10 × 10 nm, bottom atoms fixed | Same |
| Box | Periodic in x and y; at least 5 nm of vacuum above the droplet | Same |

### Run protocol

1. Build the coating slab (Packmol or moltemplate) and minimise its energy.
2. Place a pre-equilibrated water or hexadecane block above the surface, not touching it.
3. Equilibrate at 300 K in NVT (Nosé–Hoover), about 0.5 ns.
4. Production in NVT, about 1 ns, saving frames every 1–2 ps.
5. Timestep 1–2 fs with SHAKE on bonds to hydrogen (all-atom tier); 5–10 fs for mW.
6. Long-range electrostatics with PPPM in the all-atom tier, with a slab correction for the vacuum gap.

The 0.5 ns + 1 ns protocol matches a published water-on-graphite contact-angle study ([arXiv 1204.3715](https://ar5iv.arxiv.org/html/1204.3715)).

### Contact-angle measurement

| ID | Requirement | Priority |
| --- | --- | --- |
| S1 | Bin liquid density in 2D (along the droplet's cross-section) over production frames | Must |
| S2 | Find the liquid–vapour boundary at half the bulk density | Must |
| S3 | Fit a circle to the boundary, excluding the layer within about 5 Å of the surface | Must |
| S4 | Contact angle = angle where the circle meets the surface plane; report mean and block-averaged standard error | Must |
| S5 | Script is tested on a synthetic droplet of known angle in CI | Must |
| S6 | Also report the angle from each half of production (feeds the Skeptic's equilibration check) | Must |

### Physics validation

| ID | Check | Priority |
| --- | --- | --- |
| V1 | CF3-terminated monolayer gives a higher water angle than CH3-terminated | Must |
| V2 | Water on PTFE gives a clearly hydrophobic angle (well above 90°) | Must |
| V3 | Hexadecane wets CH3 surfaces more than CF3 surfaces | Must |
| V4 | mW screening ranking agrees in order with all-atom results on at least 3 calibration surfaces; if not, all-atom becomes the screening tier at reduced candidate count | Must |
| V5 | Note that MD angles can sit below lab values (about 111° vs 127° in the graphite study), so claims are framed as rankings | Must |

## 6. Data requirements

The project's dataset is generated by the agents: one catalogue of candidates in, one table of every run out (accepted and rejected).

### Candidate catalogue (`data/candidates.csv`)

| Family | Variants to cover | Role |
| --- | --- | --- |
| CF3-terminated alkyl monolayer | 2–3 grafting densities | PFAS-type baseline |
| PTFE slab | 1 | PFAS baseline |
| C6 fluorotelomer monolayer | 1–2 densities | Current-generation PFAS baseline |
| CH3-terminated alkyl monolayer | C8, C10, C12, C14, C16, C18 × 2–3 densities | PFAS-free candidate |
| Grafted PDMS | 3–4 chain lengths × 2 densities | PFAS-free candidate |
| Paraffin wax slab | 1–2 | PFAS-free candidate |
| Mixed / branched chains | Agent-proposed (Scientist may add up to 10) | Exploration |

Columns: `candidate_id`, `family`, `chain_length`, `terminal_group`, `grafting_density_per_nm2`, `is_pfas` (true/false), `proposed_by` (catalogue or scientist), `reason`.

### Run table (`data/runs.csv`)

| Column | Meaning |
| --- | --- |
| `run_id` | Unique ID |
| `candidate_id` | Link to the catalogue |
| `liquid` | water or hexadecane |
| `tier` | screening or confirmation |
| `seed` | Random seed |
| `round` | Agent round number |
| `n_molecules` | Droplet size |
| `gpu_hours` | Cost of the run |
| `angle_deg`, `angle_err_deg` | Measured contact angle and its error |
| `angle_first_half`, `angle_second_half` | For the equilibration check |
| `skeptic_verdict` | pass or reject |
| `reject_reason` | Name of the failed check, if any |
| `slurm_job_id`, `input_hash` | Traceability back to the exact job and input |

### Other outputs

- `logs/round_<n>.jsonl` — every agent message and tool call.
- `runs/<run_id>/` — LAMMPS input, log and a thinned trajectory (full trajectories stay on CARC scratch, not GitHub).
- `results/ranking.csv` — final ranking with mean angle, error and number of seeds.
- Dataset license: CC BY 4.0; code license: MIT.

## 7. Compute and parallelism

Parallelism comes at two levels: many independent droplet runs at once (job arrays), and each run itself using a GPU (plus MPI across GPUs for the larger confirmation runs).

| ID | Requirement | Priority |
| --- | --- | --- |
| C1 | Runs on USC CARC Discovery under the class allocation (`anakano_429`) | Must |
| C2 | Each agent round submits its batch as one Slurm job array, one droplet per array task | Must |
| C3 | Screening runs use 1 GPU each; confirmation runs may use 2–4 GPUs with MPI domain decomposition | Must |
| C4 | LAMMPS built with the GPU or KOKKOS package; build steps scripted in `env/build_lammps.sh` | Must |
| C5 | The orchestrator runs on a login or light CPU node and only submits and polls jobs; no heavy compute there | Must |
| C6 | Campaign budget set in `config.yaml` (starting proposal: about 150 GPU-hours total, about 30 per round) | Must |
| C7 | Benchmark: single-run speed on 1 GPU vs CPU-only, and campaign throughput at 1 and 4 concurrent jobs (16 only if the queue allows) | Should |
| C8 | (Skipped unless time remains) Strong-scaling plot for one confirmation run on 1, 2, 4 GPUs | Could |
| C9 | Trajectories written to scratch; only thinned frames and summaries copied to the repo | Must |

**To confirm in week 1:** which GPU models and how many are available to the class account, typical queue wait, GPU-hour limits, and scratch storage quota. The budget in C6 is a placeholder until a test droplet is timed.

## 8. Visualization and deliverables

The final deliverable is a public GitHub repo whose README alone tells the story: problem, method, headline result, and who did what.

### Figures and media

| ID | Deliverable | Priority |
| --- | --- | --- |
| D1 | Droplet gallery: side-view OVITO renders of water on every family, ordered from flat to round | Must |
| D2 | Ranking chart: water and hexadecane angle per candidate with error bars, PFAS baselines highlighted | Must |
| D3 | Skeptic chart: runs accepted vs rejected per round, by rejection reason | Must |
| D4 | Droplet time-lapse GIF: one droplet settling on PDMS vs PTFE, side by side | Must |
| D5 | Agent-activity video (60–90 s): screen capture of a round with the log and renders | Should |
| D6 | Throughput and scaling plots (from C7, C8) | Should |
| D7 | Agents vs grid baseline: best angle found vs GPU-hours spent | Should |
| D8 | Close-up of water near the surface (density layers) for the best PFAS-free candidate | Could |

### Repository structure

```
foreverfree/
  README.md            problem, GIF, headline number, how to run
  config.yaml          budget, models, thresholds
  agents/              scientist.py, engineer.py, skeptic.py, reporter.py, orchestrator.py
  tools/               build_surface.py, lammps_io.py, slurm.py, contact_angle.py, checks.py
  sims/templates/      LAMMPS input templates per tier and liquid
  env/                 build_lammps.sh, environment.yml
  data/                candidates.csv, runs.csv
  results/             ranking.csv, figures/
  logs/                round_<n>.jsonl
  tests/               test_contact_angle.py, test_checks.py
  .github/workflows/   CI running the tests on CPU
```

### README must include

- [ ] Hero GIF (D4) and one headline sentence with numbers
- [ ] Problem → Approach → So what, in Prof. Nakano's abstract format
- [ ] Architecture diagram of the agent loop
- [ ] Results: ranking chart, Skeptic chart, droplet gallery
- [ ] Exact reproduction steps on CARC
- [ ] Limitations (model surfaces, MD vs lab angles)
- [ ] Commits spread steadily from now to Dec 11, as the professor recommends

## 9. Milestones

Physics first, agents second: nothing automated is built until two hand-run droplets reproduce the known CH3 vs CF3 trend (gate on Nov 22), and the campaign starts only after one full agent round works (gate on Nov 29).

&#91;embedded content: milestones · Nov 4 to Dec 11, 2026\]

What to show, and when: Nov 18 office hour, scope and questions only. Class talk (Nov 30 or Dec 2): the CH3 vs CF3 droplets plus one logged agent round. Dec 2 office hour: the first ranking and the Skeptic's rejection count. The campaign stops on Dec 5 at whatever N it has reached.

## 10. Risks, fallbacks and open questions

The biggest risk is simulation speed; the fallback ladder below keeps a credible result in hand at every step.

| Risk | Likelihood | Impact | Mitigation / fallback |
| --- | --- | --- | --- |
| Droplet runs too slow for 30+ candidates | Medium | High | mW water, cylindrical droplets, smaller slabs; if still slow, cut to about 15 candidates and keep all-atom only for the top 3 |
| mW ranking disagrees with all-atom (V4 fails) | Medium | Medium | Use all-atom with smaller droplets as the only tier; fewer candidates |
| Force-field setup for PDMS or fluorotelomers takes too long | Medium | Medium | Start with CH3/CF3 monolayers (simple, well documented); add PDMS later |
| Agent makes invalid or expensive choices | Medium | Medium | JSON-schema tool validation, per-round GPU budget, Skeptic gate (A3, A4) |
| CARC queue delays | Medium | Medium | Small array jobs, resume support (A7), submit overnight |
| LLM API cost or rate limits | Low | Low | Few calls per round; cache prompts; swappable provider (A8) |
| Results contradict published trends | Low | High | Check V1–V3 first; if they fail, fix the setup before any campaign |
| Scope creep (roughness, durability) | Medium | Medium | Keep to section 2; list extras as future work |

**Switch rule:** if by Sun Nov 22 the physics gate fails (CF3 not more water-repellent than CH3) or a single screening droplet can't be run and measured in under about 1 GPU-hour, switch to the Protein Wiggle Detective backup. The agent and orchestration code carries over.

### Open questions

- [ ] Confirm with Prof. Nakano that many parallel small runs (job arrays) plus a multi-GPU confirmation run is enough parallel computing
- [ ] Which GPUs, how many GPU-hours, and how much scratch storage the class account has on CARC
- [ ] Which LLM API to use, and whether there is a course or personal budget for it
- [ ] Exact force-field source for PDMS and the C6 fluorotelomer
- [ ] Whether any USC group could sanity-check the coating results

## 11. Status log

Where the project stands, newest entry first. Each entry: what is done, what is running, what is left.
Everything is due **Wed Dec 2, 2026**. Decisions a human made are in [`human-decisions.md`](human-decisions.md);
rule changes are in the PROTOCOL changelog.

### To-do (kept current)

**Owners (Nov 27):** stage 2 → physics session (Work Session); live agent round → Project scope and results review;
website (docs/index.html, docs/assets/, tools/site_export.py) → PFAS-free liquid-repellent surfaces.

(On CARC, `data/jobs.csv` has the live-round line uncommitted: run `git checkout data/jobs.csv` before the next `git pull`.)

0. **Stage 2 (PROTOCOL 0.4.5), the decisive water test:** collected Fri Nov 27: 29/35 passed; 4 failed the
   halves check (S_alk_c14_d35_s8, S_alk_c12_d35_s6, S_alk_c12_d35_s8, B_f8h_s11) and 2 crashed silently
   (S_alk_c14_d25_s6, s9). One replacement each (seed 100 + s), job 14982401, `runs/stage2_repl.txt`, 6 h limit.
   When done: (CARC) `python -m tools.slurm collect runs/stage2_repl.txt` → `python -m sims.screen table` →
   `python -m sims.analysis confirm2` → README/website. Answer only after the replacements (no early result saved).
0b. **Live agent round (PROTOCOL 9.1):** job 14981935, 15 runs `runs/S_live.txt` (13 running at submit).
   When done: `python -m tools.slurm collect runs/S_live.txt`, then (CARC) `python -m agents.review runs/S_live_* --packets-out data/packets/live_r3.json`,
   locally `python -m agents.review --from-packets data/packets/live_r3.json --round 3`, Engineer triage of
   any failure, `python -m agents.live report --round 3 --packets data/packets/live_r3.json`. Hard stop Tue Dec 1, 18:00 PST.
1. ✅ Oil extension done (Nov 27): 7 of 13 runs settle under the 3 ns rule, but no F8H2 run does (s1 extension
   crashed, s2 drifts) → oil comparison stays **inconclusive**. Exploratory: F8H2 ≈ 77°, CH3 ≈ 61°, finalists ≈ 47–57°.
2. **Website oil runs:** one oil droplet on each of the 16 other coatings (PROTOCOL 0.4.3, same 5 + 2 ns
   length and 0.4.4 rule), for the website oil views. The 3 ns rule settles only about half of oil runs, so
   these would mainly be movies, not numbers; needs the user's go-ahead;
   about 10–12 GPU-h each, ~1 day in the queue.
3. Scaling study: 3 of 13 cases still queued → `sims.scaling analyse` + figure.
4. Report draft (`docs/report.md`), slides, reproducibility check from a fresh clone.
5. (Dropped: emailing Prof. Nakano, user's decision Nov 26.)

### Fri Nov 27, 2026, 3:30 pm: agent evaluation package (PROTOCOL 0.4.6)

- Pre-registered section 9, sets frozen and agent code locked before scoring; results in `docs/agent-evaluation.md`.
- Fault study v3: recorded checks 1/24; Judge alone, Prosecutor alone and both 24/24 with 0/12 false rejections (ceiling).
- Engineer v2 13/13 acceptable, 0 unsafe (v1 had a duplicated-thermo artefact, disclosed). Reporter 18/18 pass, 32/32
  tampered summaries rejected. Scientist v2 worse than random at budgets 3 and 5.
- Live round: Scientist proposed C8/3.0, C10/2.0, C12/4.0, C7/3.5, C11/3.0; 15 runs submitted (job 14981935).

### Thu Nov 26, 2026, 10 pm: oil

- Oil follow-up (0.4.1 rule) is **inconclusive**: oil droplets fluctuate 5–15° between blocks, so no CH3 or
  F8H2 run met the 8° rule. Exploratory averages: F8H2 ≈ 77°, CH3 ≈ 60°, finalists ≈ 46–57°.
- PROTOCOL 0.4.4 (declared first): all 14 completed oil runs extended by 2 ns, angle = last-3 ns mean,
  settled if halves within 5°. **Running: job 14961189** (14 runs, ~4 h each, started 9 pm).
- 0.4.3 add-on (one oil run on 16 more coatings) on hold; may run after the extension if time allows.
- Website: 27 droplet trajectories exported (c53baae); site numbers checked against results files: all match.

### Thu Nov 26, 2026, 9 pm: confirmatory result

**Main result (PROTOCOL 7, `results/confirmatory.json`).** Each finalist has 5 seeds (all passed checks).
Finalist − F8H2, Welch 95% CI, Holm over 3: C14/3.5 −1.9° [−5.1, +1.2]; C12/3.5 −2.3° [−5.3, +0.6];
C14/2.5 −2.4° [−4.7, −0.1] (p = 0.044, not significant after Holm). **None resolved.** Finalist − CH3:
+2.5°, +2.1°, +2.1°, none resolved. The best PFAS-free monolayers sit between the CH3 reference and F8H2;
at this precision the data neither show that they match F8H2 nor that they beat plain CH3.
**Fresh-seed check** (exploratory, `results/confirmatory_fresh_seeds.json`): seeds 4–5 alone, which played no
part in choosing the finalists, average ~130.5°, within 0.5° of CH3 and ~4° below F8H2. Most of the
finalists' screening advantage was selection noise (winner's curse). Ranking figure now shows seeds 1–3
for every coating, plus each finalist's 5-seed result.
- Agent benchmark (7354a67): the Scientist found the same best angle as random (133.9 vs 133.8°); no edge.
- Round 1 review (a2bc760): Prosecutor + Judge on 64 screening runs; no verdict differs from the checks.
- Finalist review packets: `data/packets/finalists.json` (2f011eb), with replacement history.
- Round 2 review (b906e1e): all 6 finalist runs accepted. Across 70 reviewed runs no agent verdict differs from
  the automatic checks. All agent work for the deadline is done.

**Running:** finalist oil runs (job 14906514, ~10 pm); 3 of 13 scaling cases still queued.
**Left:** oil table; scaling analysis; README, report, viewer,
slides; reproducibility check; email Prof. Nakano.

### Thu Nov 26, 2026 (morning)

**Done**
- Screening grid finished: 20 PFAS-free alkyl monolayers (C6–C18 × 2.5/3.5/4.6 chains/nm²), 3 seeds each,
  plus one replacement seed per failed run (PROTOCOL 0.4.1). All 8 completed replacements passed checks.
- C6 at 2.5/nm² is a set-up failure (all 3 seeds and all 3 V100 replacements crashed silently): the grid
  has **19 of 20** candidates. C8 at 2.5/nm² keeps 2 seeds (its replacement also crashed).
- Finalists (`results/finalists.json`, by 3-seed mean water angle): **C14/3.5 134.1°, C12/3.5 133.6°,
  C14/2.5 133.2°**. F8H2 (fluorinated reference) 134.6°, CH3 reference 130.1°.
- Crashed runs are now recorded in `data/runs.csv` as rejected with Slurm's reason (8 screening runs).
- Agent code committed (e3a51a7, PROTOCOL 0.4.2): neutral review prompts, held-out fault study (8/8 caught,
  0/5 false rejections, 3 repeats), Reporter numbers computed by code, agent code fingerprint in every result.
  Benchmark ready for the final 19-candidate grid. 60 tests pass; lock verifies.
- Oil check recovered under the pre-registered correction (F8H2 78.0° vs CH3 50.9°; experiment 80° vs 48–50°).
- Screening trends (`results/trends.json`, exploratory seed-level fit, 95% CI): denser coatings give *lower*
  water angles (−1.29° per chain/nm², [−1.85, −0.74]); chain length matters little (−0.17° per carbon,
  [−0.29, −0.04]). Figures: `results/figures/ranking.png`, `results/figures/grid_heatmap.png`.

**Running on CARC**
- Finalist water seeds 4–5: job 14906513 (6 runs, ~3 h each).
- Finalist corrected-oil runs: job 14906514 (9 runs, ~11 h each).
- Oil reference O_ch3_s3 (job 14873287_2). O_f8h_s3 crashed (not replaced; F8H2 oil n = 2).
- Scaling study: moved off L40S (stuck a day on low fair-share, 0.012) to A40: single-node cases on the
  `debug` partition, the two 4-GPU cases as 2 nodes × 2 GPUs on `gpu` with a 30-min limit.

**Left**
1. Confirmatory comparison (`sims.analysis confirm`: each finalist vs F8H2 and vs CH3, Welch + Holm), trends, figures.
2. Oil table (`sims.oil_followup table`) and registry entries for the oil runs (incl. crashed O_f8h_s3).
3. Prosecutor + Judge review of the screening and finalist runs.
4. Scaling analysis (`sims.scaling analyse`) and the parallel-analysis timing.
5. Agent vs random replay (`agents.benchmark --agent-replays 10`), the Prosecutor + Judge review and the
   Reporter: waiting for the user to choose which session runs them (real API calls).
6. README (oil result is out of date), report, viewer update with finalist frames, hero video check, slides.
7. Reproducibility check from a fresh clone.
8. Human: email Prof. Nakano (compute about 600 GPU-h so far) and give him repo access.

**Limitations to report:** 9 silent crashes (exit 1, normal thermo, no LAMMPS error), all on sparse 2.5/nm²
alkyl coatings plus one F8H2 oil run; cause not diagnosed. Absolute angles about 15° above experiment.
