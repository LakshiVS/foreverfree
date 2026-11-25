# ForeverFree — Research Workflow and Risk Plan

Nov 18, 2026 · @Lakshi VS

Research question: can PFAS-free coatings match fluorinated coatings at repelling water and oil in molecular simulation, and can an adversarial agent team run that screening reliably? The infrastructure gate passed on Nov 18 (scientific validation is still pending in Stage A), so this plan shifts weight to rigor: about 60% scientific validity, 40% agent-system depth. Either answer, yes or no, is a valid result.

## 1. Where we stand (Nov 18)

The pipeline works end to end on CARC, but the key physical signal is small, so the next step is to make it statistically solid, not to scale up.

| Result | Value | What it means |
| --- | --- | --- |
| Physics gate | Passed on CARC | LAMMPS, surfaces, droplets and angle measurement all work |
| All-atom droplets run | CH3, CF3-capped, F8H2 (fluorotelomer) | Three reference surfaces exist |
| All-atom cost | About 3 GPU-hours per droplet | Affordable for 20–40 confirmation runs, not for broad screening |
| F8H2 vs CH3 water angle | +3.3 ± 1.6° | Right direction, but only about 2 standard errors: not yet a firm result |
| mW screening droplet | 0.64 GPU-hours | Under the 1-hour budget; about 5× cheaper than all-atom |
| mW calibration | Running now | Decides whether mW can be trusted for ranking |

**Two things a scientist will notice immediately:**

1. **The water signal is small.** Fluorination is known to change water angles only modestly; its big effect is on oils. A careful study of terminally fluorinated monolayers found hexadecane angles higher on CF3- than on CH3-terminated films, while some polar liquids actually wet CF3 surfaces *more*, because of a surface dipole at the CF3 end group ([Surface dipoles and wettability, MRS](https://www.cambridge.org/core/journals/mrs-online-proceedings-library-archive/article/surface-dipoles-influence-the-wettability-of-terminally-fluorinated-organic-films/C1A6F0ACEA21E1A51FB26CBDFAC1B233)). **Oil (hexadecane) should be a primary measurement, not an extra.**
2. **mW water has no charges.** It is a single bead with no electrostatics, so it cannot "see" the surface dipoles that partly drive the fluorinated vs hydrocarbon difference. Its ranking may be set by how you calibrate it rather than by the chemistry. The calibration result decides how much we use it.

## 2. What a scientist will ask

Every question below should have a concrete answer, with evidence, somewhere in the repo by Dec 11. The "where" column says which stage produces it.

| # | Question a reviewer would ask | Our answer / evidence | Stage |
| --- | --- | --- | --- |
| Q1 | Is a 3.3° difference real or noise? | Independent replicas (≥5 seeds), block-averaged errors, a stated significance test | A, E |
| Q2 | Do your angles depend on droplet size? | Size check: 2 droplet sizes on 2 surfaces; cylindrical droplets to remove line tension | A |
| Q3 | Is the droplet equilibrated? | Angle vs time plot; first vs second half agree; equilibration time reported | A, B |
| Q4 | Why these force fields? Are they validated for fluorocarbons? | Cite the source of each parameter set; compare reference angles against published values | A |
| Q5 | Matching a contact angle doesn't validate a force field. What else did you check? | Interfacial water density profile and layering near each surface, not only the angle ([Flinders](https://researchnow.flinders.edu.au/en/publications/force-fields-for-water-surface-interaction-is-reproduction-of-the/)) | A |
| Q6 | How do simulated angles compare to experiment? | Table vs literature for CH3 and fluorinated monolayers; claims framed as rankings, offsets reported honestly | A, E |
| Q7 | mW has no electrostatics. Why trust its ranking? | Rank agreement with all-atom on ≥5 calibration surfaces; if weak, mW is dropped | A |
| Q8 | Are your surfaces realistic (packing density, tilt, defects)? | Grafting density from literature; tilt angle reported; density sensitivity test on one surface | A |
| Q9 | Why water and hexadecane? What about real stains? | Water = rain; hexadecane = standard oil probe in wetting literature; others out of scope | Scope |
| Q10 | How do you know the agents didn't fake or cherry-pick? | Locked checks, known-answer tests, Prosecutor/Judge log, manual agreement score, all runs (incl. rejected) published | B, C |
| Q11 | Do agents beat a simple strategy? | Same budget vs random and Bayesian-optimization baselines | C, D |
| Q12 | Is the result reproducible by someone else? | Pinned versions, input hashes, one-command rerun, data and code licences | B, E |
| Q13 | What are the limits? | Flat model surfaces, no roughness, static angles only, no toxicity/durability | E |

## 3. Scope check: what holds, what changes

The project still fits by Dec 11, but only if we trade breadth for rigor: fewer candidates, more replicas, and oil as a main measurement.

### GPU budget estimate

| Block | Runs | Cost per run (GPU-h) | Total (GPU-h) |
| --- | --- | --- | --- |
| Reference set, all-atom: 3 surfaces × 2 liquids × 5 seeds | 30 | about 3 | about 90 |
| Size check: 2 surfaces × larger droplet × 3 seeds | 6 | about 6 | about 36 |
| Screening (mW water + united-atom oil): 15–20 candidates × 2 liquids × 3 seeds | 90–120 | about 0.6–1 | about 55–120 |
| Confirmation, all-atom: top 3 × 2 liquids × 3 seeds | 18 | about 3 | about 54 |
| **Total** |  |  | **about 235–300** |

Hexadecane cost is not yet measured; time one run this week. If CARC can't supply about 250 GPU-hours by Dec 5, RunPod at roughly $0.6–0.9 per GPU-hour covers 100 hours for about $60–90.

### Changes

| Item | Before | Now | Why |
| --- | --- | --- | --- |
| Candidate count | 15 floor, 30 target | **15–20** | Replicas cost more than breadth; a reviewer trusts 15 solid points over 30 noisy ones |
| Oil (hexadecane) | Top 5–10 only | **Every candidate** | Fluorination's main effect is oleophobicity; water alone may not separate candidates |
| Replicas | 3 seeds for top 3 only | **5 for reference surfaces, 3 for every candidate** | A 3° effect needs real error bars |
| mW screening | Default screening tier | **Conditional on calibration** | No electrostatics; ranking may not transfer |
| Validation | Angle trends only | **Plus interfacial density profiles, size check, literature comparison** | Answers Q2, Q5, Q6 |
| Agents | 4 agents, grid baseline | **5 agents (adds Prosecutor), random + Bayesian-optimization baselines** | The 40% agent share goes into verification and a fair comparison |
| Benchmarks | 1/4/16 jobs, multi-GPU scaling | **Throughput at 1 and 4 jobs only** | Not central to the research question |
| Out | Roughness, durability, toxicity, dynamic angles | Unchanged | Listed as limits and future work |

### Second review (Nov 18): changes adopted

An independent review gave a GO with conditions. All seven of its changes are adopted; one is scaled down to fit the GPU budget.

| Priority | Change | How we apply it |
| --- | --- | --- |
| P0 | Validate both screening liquid models | mW water **and** united-atom hexadecane each tested against all-atom on held-out surfaces. Pass threshold fixed in `PROTOCOL.md` **before** looking at held-out results (e.g. Spearman ≥ 0.8 and mean error ≤ 5°). Use ≥4 calibration and ≥4 held-out surfaces if GPU allows; with only 3 held out, rank agreement is weak evidence. |
| P0 | Fault-injection benchmark for verification | See the testing plan. Scaled to 8 valid + 8 numerical-fault + 8 scientific-fault cases (24, not 30), mostly built by corrupting existing runs or short runs, about 15–20 GPU-hours. |
| P0 | One reference set everywhere | CH3 (hydrocarbon reference), CF3-capped (fluorinated surface reference), F8H2 (fluorotelomer reference); PTFE dropped unless time remains. F8H2 is always in the fluorinated group, never a PFAS-free candidate. |
| P1 | Stronger statistics | Pre-registered comparisons (below), Holm correction for confirmatory tests, fresh seeds for confirmation runs. |
| P1 | Size vs geometry not mixed | Size check keeps the baseline geometry; geometry change is its own test. |
| P1 | Enforceable permissions | Orchestrator executes only allowlisted tools; checks, tests and protocol live in a read-only directory the agent process can't write to (hashes detect, permissions prevent); every action audit-logged. |
| P2 | Report AI claims separately | Claim A (candidate selection vs random and Bayesian optimization) and Claim B (error detection) get separate results sections. |

**Pre-registered comparisons:**

- **Primary:** hexadecane contact-angle difference, each PFAS-free candidate vs the fluorinated reference.
- **Secondary:** water contact-angle difference vs the same reference.
- **Exploratory:** ranking across all candidates.

When a confidence interval includes zero, the wording is "the data do not resolve a difference at this precision", never "equivalent".

**Fairness for search baselines:** random, Bayesian optimization and the Scientist get the same design space, starting data, GPU budget, stopping rule and metrics (best oil angle, best balanced water/oil candidate, GPU-hours, unique candidates). A baseline reusing an already-simulated candidate is charged its GPU cost.

**Working title:** *ForeverFree: Trustworthy Agentic Discovery of PFAS-Free Surface Chemistries Through Molecular Dynamics.*

## 4. Workflow at a glance

&#91;embedded content: workflow · 5 stages, 3 gates, 1 fallback\]

Stage A (highlighted) is where we are now. Stages A and B overlap, since A's replica runs exercise the pipeline; each gate must pass before the next stage's results count.

## 5. Stage A: calibration and physics validation (Nov 18–24)

Goal: a reference set of surfaces whose angles are statistically solid, physically sensible and compared with experiment. Nothing is screened until this stage's gate passes.

### Steps

1. **Freeze the protocol** in `PROTOCOL.md`: force-field sources, water and oil models, droplet size and shape, box, thermostat, timestep, equilibration and production lengths, angle method. Every later run cites a protocol version.
2. **Replicas:** run CH3, CF3-capped and F8H2 with 5 independent seeds each, for water and for hexadecane (all-atom). Seeds change initial velocities and droplet placement.
3. **Equilibration check:** plot angle vs time for each run; discard the equilibration window; confirm first and second halves of production agree.
4. **Size check:** one larger droplet on CH3 and F8H2 (3 seeds). Same geometry as the baseline, so only size changes; angles should agree within error. Any switch to cylindrical droplets is a separate geometry-control test.
5. **Interfacial structure:** water density profile normal to each surface (first-layer peak height and distance). Report it beside the angle.
6. **Literature comparison:** table of simulated vs published angles for CH3- and fluorine-terminated monolayers (water and hexadecane), from at least two experimental sources. State the offset; don't hide it.
7. **mW calibration:** fit the mW–surface interaction on 2 surfaces, then test on 3 *held-out* surfaces against all-atom. Report rank agreement (Spearman) and mean absolute error.
8. **Surface sensitivity:** one surface at 2 grafting densities, to show how much packing moves the angle.

**Gate A (Tue Nov 24):** (a) F8H2 vs CH3 difference reported with a 95% confidence interval for both liquids; (b) size check within error; (c) literature table done; (d) mW decision made.

### What can go wrong

| Symptom | Likely cause | How to check | Fix |
| --- | --- | --- | --- |
| Water difference stays within noise after 5 seeds | Real effect is small for water; or CF3 dipole offsets it | Check hexadecane difference; compare to literature | Report water honestly as "not distinguishable"; make hexadecane the main ranking metric |
| Fluorinated surface less oil-repellent than CH3 | Fluorocarbon parameters wrong, or wrong combining rules | Compare F–hexadecane parameters to source paper; test PTFE slab | Switch to a fluorocarbon-specific parameter set; document the change |
| Angles drift for the whole run | Not equilibrated, or droplet evaporating | Angle vs time; vapour count | Longer equilibration; larger box only if evaporation is low |
| Large droplet gives a different angle | Size or line-tension effect | Compare sizes | Use cylindrical droplets; report the larger size as reference |
| Surface chains tilt, melt or detach | Thermostat or restraint problem; wrong density | Chain tilt vs time; anchor atom positions | Restrain anchor atoms; fix grafting density |
| All simulated angles far from experiment | Known MD offset, or force-field mismatch | Literature table | Keep if consistent in direction; frame as rankings; flag in limits |
| mW ranks surfaces differently from all-atom | No electrostatics in mW | Spearman on held-out surfaces | Drop mW; screen all-atom with smaller droplets and 12–15 candidates |
| Angle fit unstable between frames | Too few frames, poor binning | Fit error per block | Average density over more frames before fitting; tune bin size once, freeze it |

## 6. Stage B: pipeline and verification (Nov 21–26, overlaps A)

Goal: one command that takes a candidate spec and returns a checked, logged result, with tests no agent can change. Built in parallel with Stage A, because A's runs exercise it.

### Steps

1. **Run registry:** `runs.csv` (or SQLite) with status planned → pre-checked → submitted → finished → passed / rejected, input hash, protocol version, seed, GPU-hours, verdict.
2. **Pre-check:** 1,000-step smoke run plus input validation (atom counts, no overlaps, box size) before any full job.
3. **Automatic checks** (plain Python): completion, temperature, energy drift, equilibration halves, droplet intact, surface intact, fit quality.
4. **Known-answer tests:** the Stage A reference results become frozen regression targets; CI fails if a code change moves them beyond their error bars.
5. **Unit tests:** contact-angle code recovers synthetic droplets (60°, 90°, 120°) within about 2°.
6. **Locking:** `checks.py`, `tests/`, thresholds and `PROTOCOL.md` read-only to agents; SHA-256 hashes verified at startup.
7. **Provenance:** every result links to its exact input, LAMMPS version, Slurm job ID and git commit.

**Gate B (Thu Nov 26):** a human-launched batch of 5 runs passes through the pipeline untouched, all tests green in CI.

### What can go wrong

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Jobs sit in the Slurm queue for hours | Busy GPU partition | Smaller array chunks; overnight submission; RunPod for screening only |
| Jobs die at the wall-time limit | Underestimated run time | Restart files every N steps; resume support |
| Results differ between reruns of the same seed | Non-deterministic GPU summation | Expected at the last digits; compare statistically, not exactly |
| A check passes a visibly bad droplet | Threshold too loose | Add the case to known-answer tests; tighten after manual review, never by an agent |
| Disk quota exceeded on CARC | Full trajectories saved | Thin frames; keep full trajectories only for confirmation runs; check quota in advance |
| Silent version drift (LAMMPS module updated) | Shared cluster modules | Pin the module version or build your own; record it per run |

## 7. Stage C: agent system (Nov 26–30)

Goal: five role agents on top of the verified pipeline, with the AI only choosing and arguing, never executing or approving its own work.

### Agents

| Agent | Decides | Can never |
| --- | --- | --- |
| Scientist | Next candidates from a fixed design space (family, chain length, density), with a reason | Invent chemistry outside the catalogue without a flagged "exploration" slot |
| Engineer | Which tool calls to make; reads crash logs and proposes one fix | Edit inputs by hand, checks, tests or protocol |
| Prosecutor | Writes objections with evidence against each finished run | Give a verdict |
| Judge (Skeptic) | Accept / reject / rerun, citing the deciding evidence | Accept a run that failed an automatic check |
| Reporter | Ranking, figures, round summary | Report a rejected run as a result |

### Baselines (same GPU budget)

- **Random selection** from the catalogue.
- **Bayesian optimization** (a Gaussian-process surrogate on chain length, density, family) — the standard non-LLM way to choose experiments.
- **Single-agent, no Prosecutor/Judge** — to measure what verification adds.

**Gate C (Mon Nov 30):** one full logged round of 5 candidates, with at least one objection raised and adjudicated.

### What can go wrong

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Scientist proposes the same thing repeatedly | No memory of tried candidates | Pass the registry summary; reject duplicates in code |
| Scientist proposes impossible chemistry | Free-text generation | Choices only from a validated menu (A10) |
| Prosecutor objects to everything | Prompted to be adversarial with no threshold | Require evidence from a tool call per objection; Judge weighs it |
| Judge accepts everything | Too lenient, or anchored by the Engineer's summary | Judge sees raw check results first; track agreement with your manual review |
| Agents look good only because the task is easy | Small design space | Compare against random and Bayesian optimization; report honestly if agents don't win |
| LLM output changes run to run | Sampling | Fixed temperature, logged prompts and responses, replay from logs |
| API costs or rate limits | Long prompts | Short structured context; cache; cap calls per round |

## 8. Stage D: screening and confirmation campaign (Dec 1–7)

Goal: 15–20 candidates measured for water and oil with 3 seeds each, the top 3 confirmed at full detail, and the agent strategy compared with baselines on equal budget.

### Steps

1. **Rounds 1–3 (Dec 1–4):** 5–7 candidates per round, water + hexadecane, 3 seeds. Every run goes automatic checks → Prosecutor → Judge.
2. **Baselines (in parallel):** random and Bayesian-optimization selections with the same per-round budget; these can reuse already-run candidates instead of re-simulating.
3. **Manual review each round:** 2–3 accepted and 1 rejected run opened in OVITO; logged in `manual_review.csv`.
4. **Confirmation (Dec 4–7):** top 3 PFAS-free candidates by oil and water, all-atom, 3 seeds, plus the reference surfaces for side-by-side comparison.
5. **Stop rule:** new candidate selection ends Dec 5 regardless of count, while confirmation runs continue to Dec 7; confirmation and analysis take priority over more candidates.

### What can go wrong

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| All candidates within error of each other | Effects smaller than noise | Report the resolution limit ("differences under X° are not resolvable"); this is a finding, not a failure |
| Top 3 change at all-atom confirmation | Screening tier bias | Report the screening–confirmation correlation; trust the all-atom ranking |
| A PFAS-free candidate beats fluorinated ones | Possible real result, or artefact | Extra seeds, size check, manual inspection, interfacial profile before believing it |
| GPU budget runs out early | Underestimated cost | Cut to 12 candidates; never cut replicas or confirmation |
| Many rejections in one family | Systematic setup problem | Pause that family; fix builder; rerun |

## 9. Stage E: statistics, analysis and reporting (Dec 6–10)

Every number in the README carries an uncertainty, a sample size and a method, following standard practice for molecular simulation ([Grossfield et al., LiveCoMS](https://livecomsjournal.org/index.php/livecoms/article/view/v1i1e5067)).

### Statistical rules

- **Unit of evidence = independent replica (seed)**, not frames. Frames within a run are correlated.
- **Within a run:** block averaging to estimate the angle's error; report the block length.
- **Across replicas:** mean ± standard error, and 95% confidence interval (t-distribution, n = 3–5).
- **Comparisons:** difference of means with its CI; Welch's t-test; say "not resolvable" when the CI includes zero.
- **Rankings:** bootstrap over replicas to show how often each candidate lands in the top 3.
- **Agent evaluation:** best angle found vs GPU-hours spent, per strategy; Prosecutor objections upheld (%); Judge vs manual agreement (e.g. 18/20).
- **No hidden runs:** all runs, including rejected ones, in the published dataset.

### Required figures

1. Water and hexadecane angle per candidate with 95% CIs, fluorinated references marked.
2. Water vs hexadecane scatter (each candidate a point): the "repels both" corner is the target.
3. Simulated vs experimental angles for reference surfaces.
4. Interfacial water density profiles for 3 representative surfaces.
5. Screening tier vs all-atom correlation.
6. Best-so-far vs GPU-hours for agents, Bayesian optimization, random.
7. Verification funnel: runs → passed checks → survived Prosecutor → accepted, with reasons.
8. Droplet renders (side views) and one settling animation.

### Claims we will and won't make

| Will claim (if data supports) | Won't claim |
| --- | --- |
| Ranking of model surfaces by simulated repellency, with uncertainty | That a coating works on real fabric |
| Whether any PFAS-free surface is resolvably close to fluorinated ones | Absolute contact angles matching lab values |
| What verification caught, with counts | Anything about toxicity, durability or cost |

### Visualization system (added Nov 18)

Visualization is a core deliverable: every visual answers a scientific question or shows an AI capability. OVITO first; Blender + Molecular Nodes only for the final hero movie.

| Priority | Visual | Tool | First version | Final |
| --- | --- | --- | --- | --- |
| Essential | Hero movie: CH3 vs fluorinated surface, side by side, from initial placement to equilibrium | OVITO, then Blender polish | Class talk | Dec 11 |
| Essential | Water vs hexadecane on the same surface | OVITO | Class talk | Dec 11 |
| Essential | Contact-angle measurement animation: profile, fitted circle, baseline, angle | Python + matplotlib (same code as the analysis) | Class talk | Replicated results |
| Important | "From simulation to verified result": one run shown through simulation → measurement → Prosecutor/Judge → finding, plus one rejected run | OVITO + matplotlib + logs | Diagram at talk | Real replay |
| Important | Interactive results: water vs oil scatter with CIs, linked to structures | Plotly | — | If time |
| Important | Agent control-room replay from real logs | Plotly | — | Dec 11 |
| Optional | Browser 3D viewer (pick NGL only) | NGL on GitHub Pages | — | Optional |
| Future | VR / WebXR | — | — | Future work |

**Pipeline:** finished run → automatic checks → a **visualization module** (plain code: OVITO snapshot, angle figure, density profile, metadata) → Reporter agent writes captions from verified outputs only.

**What gets rendered:** static snapshots for every accepted run; angle plots for every evaluated run; full animations only for the three reference surfaces, the confirmed top candidates and one rejected run.

**Rules:**

- Don't animate anything that didn't happen in the simulation.
- Comparisons use identical camera, scale, droplet size, surface size and time interval.
- Show at least one rejected run.
- Angle animations use exactly the analysis code behind the reported numbers.
- Label animations as one representative trajectory; conclusions come from replicas and uncertainty.

## 10. Better methods to consider

Three changes are worth adopting now, one depends on the mW calibration, and one is a stretch option if Stage A finishes early. Items marked "verify" are from memory and need a source check before use.

| Option | What it is | Benefit | Cost | Recommendation |
| --- | --- | --- | --- | --- |
| Hexadecane as primary metric | Rank on oil repellency first, water second | Matches where fluorination actually differs; stronger signal | Oil runs on every candidate | **Adopt now** |
| All-atom small cylindrical droplets for screening | Replace mW with all-atom at reduced size | Keeps electrostatics and surface dipoles | About 2–3× mW cost; fewer candidates | **Adopt if mW calibration fails** |
| Bayesian optimization as Scientist's tool | Scientist calls a Gaussian-process model for suggestions, then reasons about them | Combines a proven search method with LLM reasoning; a fair comparison story | 1–2 days | **Adopt** (also serves as baseline) |
| Thermodynamic (droplet-free) route | Compute the solid–liquid work of adhesion, e.g. the "dry-surface" method (Leroy & Müller-Plathe; verify), then the angle from Young–Dupré | No droplet size or fitting artefacts; more rigorous | New method to learn; several days | **Stretch:** apply to 2 reference surfaces as a cross-check |
| Fluorocarbon-specific parameters | Use perfluoroalkane OPLS-AA parameters (Watkins & Jorgensen, 2001; verify) rather than generic ones | Better F–liquid interactions; answers Q4 | Small, if done in Stage A | **Adopt now** |
| Machine-learned potential cross-check | Score a few configurations with a pretrained ML potential | Shows force-field error size | Setup heavy | **Skip this term**; future work |

## 11. Schedule and decision gates

### Revised schedule (Nov 25, 2026): protocol 0.4, expanded scope, still due Wed Dec 2

Replaces the Nov 23 table below. The oil pilots got the fluorinated vs hydrocarbon order wrong, so
water is primary (PROTOCOL 0.4) and oil gets one pre-registered check. Nothing from the agent and
verification work is cut; a parallel scaling study, an interactive 3D viewer and a hero video are added
because CSCI 596 grades parallel computing and visualization.

| Date | Work | Gate |
| --- | --- | --- |
| Wed Nov 25 | PROTOCOL 0.4 frozen; full alkyl grid (20 candidates x 3 seeds = 60 runs, job 14834250), oil check (3 runs, job 14834236) and scaling study (13 cases) submitted; interactive 3D viewer published | B |
| Thu Nov 26 | Grid results through checks and registry; scaling analysis; orchestrator + Scientist, Engineer, Prosecutor, Judge, Reporter; fault set written and committed | |
| Fri Nov 27 | Oil-check verdict (36 h hard stop); finalists (top 3) get seeds 4-5; agent replay benchmark vs random; agents' first live run on real jobs | A, C |
| Sat Nov 28 | Live agent round (up to 5 off-grid configurations x 3 seeds); fault-injection study (3 verification set-ups) | |
| Sun Nov 29 | Finalist statistics (Holm); structure-property trends; interfacial density profiles; parallel analysis speed-up | |
| Mon Nov 30 | Hero video (side-by-side settling, rendered from the saved frames); figures generated by code; viewer updated with finalists | |
| Tue Dec 1 | README with viewer link, GIF and headline numbers; dataset CSV; CI green; talk slides | |
| Wed Dec 2 | Final check, push, repo access for Prof. Nakano, talk | |

Kept from the original plan: agents and the live round, Prosecutor/Judge, fault injection, agent vs
random on equal budgets, all seeds and checks. Still cut: Bayesian-optimisation baseline, PTFE/PDMS/wax
(limitations), the 15-run hexadecane reference set unless the oil check recovers the model.
Compute: about 60 + 6 + 15 water runs, 3 oil runs and the scaling cases, roughly 350-450 GPU-hours
in all. Parallelism shown at three levels: GPU force computation in every run, MPI domain
decomposition across 1-4 GPUs and 1-32 CPU cores (strong and weak scaling), and up to 36 concurrent
runs through job arrays.

### Earlier schedule (Nov 23, 2026)

The final repo, results and talk are all due Dec 2 (previously Dec 11). Following the scope rule,
the campaign shrinks to about 10 candidates in 2 agent rounds; seed counts, checks and validation are
unchanged. This replaces the dates below where they differ.

| Date | Work | Gate |
| --- | --- | --- |
| Mon Nov 23 | Pilot extensions finish; oil settling time; PROTOCOL 0.3.3 (oil run length); start `data/candidates.csv`, `tools/slurm.py` | |
| Tue Nov 24 | Submit 15 hexadecane references (3 surfaces x 5 seeds) + size check (CH3, F8H2 x 3 seeds) through the pipeline; start agent code | B |
| Wed Nov 25 | Orchestrator + Scientist, Engineer, Prosecutor, Judge, Reporter; schemas, round logs, budget stop; water density profiles | |
| Thu Nov 26 | Hexadecane references in; F8H2 vs CH3 CIs for both liquids; literature table at protocol 0.3; agent dry run | A |
| Fri Nov 27 | Agent round 1: 5 candidates, water + hexadecane, 3 seeds (30 runs), objection raised and judged | C |
| Sat Nov 28 | Round 1 checked; round 2: 5 more candidates (30 runs); random baseline on equal budget | |
| Sun Nov 29 | Round 2 checked; figures start | |
| Mon Nov 30 | Statistics (Welch, Holm), ranking and rejection charts, renders, GIF, density-profile figure | |
| Tue Dec 1 | README, dataset CSV, CI green, talk slides | |
| Wed Dec 2 | Final check, push, repo access for Prof. Nakano, talk | |

Cut: candidates 15-20 -> ~10, third round, separate confirmation tier (screening is already all-atom,
3 seeds), Bayesian-optimisation baseline (only if time; no new runs), demo video, scaling benchmark,
PTFE/PDMS/wax (limitations). Decision points: oil settling > 3 ns -> round 2 drops to 3-4 candidates;
agents not working by Nov 27 morning -> round 1 from a fixed list through the same pipeline, agent
round shown on 2-3 candidates. Compute: ~80 more runs, roughly 300-500 GPU-hours (< 2% of the
account's remaining SUs), up to 36 GPUs at once.

If Gate A slips past Nov 24, cut candidates, never replicas. The class talk assumes the Dec 2 slot; Thanksgiving (Nov 26) falls in Stage C, so start the agent code early in Stage B.

&#91;embedded content: schedule · Nov 18 to Dec 11, 2026\]

Show at the talk: the reference droplets with error bars and one logged agent round. Show at the Dec 2 office hour: first ranking and verification counts.

## 12. Questions for Prof. Nakano today

Lead with the result (physics gate passed, 3 GPU-hours per all-atom droplet, F8H2 +3.3 ± 1.6° over CH3), then ask:

1. The water difference is small, which matches the literature. Is it reasonable to make **hexadecane the primary metric** and water secondary?
2. **mW has no electrostatics.** If its ranking doesn't match all-atom on held-out surfaces, is dropping it and screening fewer candidates all-atom the right call?
3. Is **15–20 candidates with 3–5 replicas** better for this class than 30 with fewer?
4. Would you rather see the **agents compared against Bayesian optimization** or the **verification layer (Prosecutor/Judge)** as the main AI contribution?
5. Is the job-array parallelism (plus about 250 GPU-hours) acceptable on the class allocation, or should I budget cloud GPUs?
6. Can you introduce me to the postdoc working on self-improving agents?

## 13. Sources

- [Surface dipoles influence the wettability of terminally fluorinated organic films (MRS Proceedings)](https://www.cambridge.org/core/journals/mrs-online-proceedings-library-archive/article/surface-dipoles-influence-the-wettability-of-terminally-fluorinated-organic-films/C1A6F0ACEA21E1A51FB26CBDFAC1B233) — hexadecane higher on CF3 than CH3; polar liquids affected by CF3 surface dipole (abstract only).
- [Fluorination increases hydrophobicity at the macroscopic but not the microscopic level (arXiv 2202.02716)](https://arxiv.org/pdf/2202.02716) — fluorination raises a polymer's water angle only modestly (about 100° vs 94°).
- [Force fields for water–surface interaction: is reproduction of the contact angle enough? (Flinders)](https://researchnow.flinders.edu.au/en/publications/force-fields-for-water-surface-interaction-is-reproduction-of-the/) — matching the angle alone does not validate a force field.
- [Best practices for quantification of uncertainty and sampling quality in molecular simulations (LiveCoMS)](https://livecomsjournal.org/index.php/livecoms/article/view/v1i1e5067) — replicas, correlation, uncertainty reporting.
- [Contact angle of water droplets on graphite by MD (arXiv 1204.3715)](https://ar5iv.arxiv.org/html/1204.3715) — MD angles can sit below experiment.
- [Prof. Nakano: Do-it-yourself agentic AI at CARC](https://aiichironakano.github.io/cs596/AgenticAI.pdf) — agents adjusting parameters to fake results (Schwartz slide).
- [Vriza et al., agentic MD (Digital Discovery 2026)](https://aiichironakano.github.io/cs596/Vriza-AgenticMD-DigDisc26.pdf) — closest prior work on agents running MD.
- Companion docs: requirements, testing and verification plan.

Not yet sourced (to verify before citing): experimental water and hexadecane angles for CH3 and CF3 monolayers; Watkins & Jorgensen perfluoroalkane parameters; the Leroy & Müller-Plathe dry-surface method.
