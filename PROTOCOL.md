# ForeverFree simulation protocol

**Current version: 0.4.5 (Nov 26, 2026). Changes are listed in the changelog at the end.**
Every run records the protocol version it used. Changing anything below means a new version
with a dated entry in the changelog; agents cannot edit this file.

## 1. Pre-registered decisions

| Item | Decision |
| --- | --- |
| Fluorinated reference for all primary and secondary comparisons | **F8H2** fluorotelomer monolayer, CF3(CF2)7(CH2)2–, 3.5 chains/nm². A fluorinated (PFAS-type) comparator: never a PFAS-free candidate, and not claimed to represent all fluorinated coatings |
| Other reference surfaces (reported, not the comparison baseline) | CH3(CH2)10– at 4.6 chains/nm² (hydrocarbon reference); CF3(CH2)10– at 4.6 chains/nm² (CF3-capped) |
| Primary comparison | **Water** contact-angle difference, each PFAS-free finalist vs F8H2 (from 0.4; was hexadecane, see section 4b) |
| Secondary comparison | Water difference vs the CH3 reference; hexadecane vs F8H2 only if the oil check (section 4b) recovers the model |
| Exploratory | Ranking across all candidates |
| Multiple comparisons | Holm correction across confirmatory tests |
| Wording when a 95% CI includes zero | "the data do not resolve a difference at this precision", never "equivalent" |

## 2. Screening-tier (mW water) acceptance test — V4

The mW tier has one fitted parameter: `eps_scale`, a single factor on every coating–mW
Lennard-Jones well depth (`tools/screening.py`). It is fitted on the **calibration surfaces**
and then judged on **held-out surfaces** it was not fitted on (`sims/calibrate.py`).

**Calibration surfaces** (used to fit `eps_scale`, never to judge it): CH3 and F8H2.
Fit: least squares in degrees of the single `eps_scale` against their all-atom mean angles,
with cos θ interpolated linearly in `eps_scale` from the sweep (`sims/calibrate.py`).

**Held-out surface set (fixed now, before any held-out mW result is examined):**

| ID | Surface | Why it is in the set |
| --- | --- | --- |
| H1 | CF3(CH2)10–, 4.6 chains/nm² (CF3-capped) | terminal fluorination only |
| H2 | CH3(CH2)6–, 4.6 chains/nm² (C8 alkyl) | chain length |
| H3 | CH3(CH2)10–, 3.5 chains/nm² (C12 alkyl, lower density) | packing density |
| H4 | CF3(CF2)5(CH2)2–, 3.5 chains/nm² (F6H2 telomer) | shorter fluorinated segment |

Each held-out surface gets all-atom water references with ≥ 3 independent seeds and mW runs
at the fitted `eps_scale` with ≥ 3 seeds. Held-out results are never used to refit.

**Resolved all-atom difference** (defined before looking at mW): for a pair of surfaces, the
difference of all-atom seed means, with a 95% confidence interval from Welch's t
(n ≥ 3 seeds per surface), whose interval excludes zero.

**mW is validated for ranking only if all of the following hold on the held-out set H1–H4:**

1. Spearman rank correlation between mW and all-atom mean angles over the calibration and
   held-out surfaces (6 surfaces) ≥ 0.8. Not evaluated, and therefore not passed, with fewer
   than 4 held-out surfaces: one or two surfaces cannot establish a rank correlation.
2. Mean absolute angle error vs all-atom over H1–H4 ≤ **3°**.
3. Ordering preserved: for every pair among {CH3, F8H2, H1–H4} whose all-atom difference is
   resolved, mW puts the two surfaces in the same order. This always includes F8H2 vs CH3.

If any criterion fails, mW is not used for candidate ranking. Screening then uses the
validated all-atom setup (small cylindrical droplets), with the candidate count reduced as
needed. **These thresholds are not relaxed after results are observed.**

The CF3-capped surface (H1) was already in the `eps_scale` sweep queue when this was frozen;
its sweep points are not used in the fit, and its held-out score uses only the fitted value.

## 3. Run protocol (as implemented)

| Item | All-atom tier | mW screening tier |
| --- | --- | --- |
| Engine | LAMMPS 29 Aug 2024 (`lammps-gpu/20240829` on CARC) | same build, CPU pair styles (`sw/gpu` gives wrong forces in `pair hybrid`) |
| Coating | OPLS-AA (Jorgensen 1996 alkanes; Watkins & Jorgensen 2001 perfluoroalkanes), from GROMACS `oplsaa.ff` | same atoms, frozen, trimmed to 12 Å below the top |
| Water | SPC/E, SHAKE | mW (Molinero & Moore 2009) |
| Droplet | 3,000 molecules, cylindrical (axis along y), box ≈ 13 × 5 nm | 2,000 molecules, same geometry |
| Thermostat | Nosé–Hoover NVT, 300 K | Nosé–Hoover NVT on water, 300 K, Tdamp 500 fs |
| Timestep | 2 fs | 5 fs |
| Electrostatics | PPPM 1e-4, slab correction 3.0 | none (mW has no charges) |
| Equilibration / production | 0.5 ns / 1 ns | 0.5 ns / 1 ns |
| Boundary | p p f, frozen anchor layer | p p f, reflecting lid |

## 4. Hexadecane: validating the liquid–surface setup

Hexadecane is not accepted on the strength of its own parameters. What is validated is the
whole liquid–surface model: the hexadecane parameters, the combining rule (geometric, as in
OPLS-AA) and every cross-interaction with the hydrocarbon and fluorocarbon coating atoms.
Before hexadecane results count:

1. the cross-interaction parameters actually used are written out per atom-type pair and cited;
2. bulk hexadecane density at 300 K is within 3% of experiment (0.77 g/cm³);
3. the hexadecane angle is higher on F8H2 than on CH3 with a resolved difference (V3), and the
   offsets from published experimental angles are reported in the literature table;
4. any screening (united-atom) hexadecane model passes the same kind of held-out test as mW
   (section 2), with its own pre-registered set, before it is used for ranking.

## 4b. Oil check (pre-registered in 0.4, before any corrected run)

The 0.3 hexadecane pilots fail section 4, check 3: after 4 ns, hexadecane sits at 54° on F8H2 and
about 67° on CH3 (experiment: about 80° and 48–50°; `results/hex_settling.json`). The suspected
cause is the geometric-mean rule for hydrocarbon–fluorocarbon pairs. Song, Rossky & Maroncelli
(J. Chem. Phys. 119, 9145, 2003) found, from mixture data (virial coefficients, gas solubilities,
liquid–liquid mixing), that H–F cross interactions must be about 25% weaker than the geometric mean.

1. **One correction, fixed now:** every H–F Lennard-Jones ε is 0.75 × the geometric mean; σ and all
   other pairs unchanged (`tools/forcefield.py`, `HF_SCALE_SONG2003`). No other value is tried, and
   the value is never adjusted toward the experimental angles.
2. **Runs** (`sims/oil_check.py`): CH3 pilot continued 2 ns (no fluorine, so the correction cannot
   change it); F8H2 pilot continued 3 ns from its 54° state with the correction (approaches from
   below); a fresh F8H2 droplet, seed 2, 3 ns + 2 ns with the correction (approaches from above).
3. **Angle:** mean of 0.25 ns blocks over the last 1 ns of each run.
4. **Recovered** only if both hold: the two F8H2 runs agree within 5°, and their mean exceeds the CH3
   angle by at least 5°.
5. **Hard stop:** if the three runs have not finished 36 hours after submission, the verdict is
   "not recovered". No second correction is attempted.
6. If recovered: hexadecane runs (corrected, 3 + 2 ns) for CH3, F8H2 and the water finalists, 3 seeds
   each, as far as time allows, reported as the secondary comparison. If not: hexadecane is reported
   as a limitation with all pilot and check runs. Water runs never use the correction.

## 5. Scope rule when time runs short

If Gate A slips, the candidate-screening scope is cut. Replication (seed counts above),
held-out validation and the hexadecane setup checks are never reduced to keep the schedule.

## 6. Contact-angle measurement

`tools/contact_angle.py`: 2D density map over production frames, boundary at half bulk density,
circle fit excluding 5 Å above the surface, cos θ = (z_surface − z_centre)/R, block-averaged
standard error (5 blocks), angle reported separately for each half of production.

## 7. Screening campaign (0.4)

- **Catalogue** (`data/candidates.csv`): CH3-terminated alkyl monolayers, chain length C6, C8, C10, C12,
  C14, C16, C18 × packing 2.5, 3.5, 4.6 chains/nm² (21 points; C12 at 4.6 is the CH3 reference, already
  measured). References F8H2 and CF3-capped are in the file but are never candidates.
- **Screening:** every catalogue candidate, all-atom water, the 0.3 settings, seeds 1–3, built and run by
  code (`sims/screen.py`, `tools/slurm.py`). A run that fails a check stays rejected; it may be replaced
  once by a new seed numbered from 101, never by rerunning the same seed.
- **Finalists:** the 3 PFAS-free candidates with the highest 3-seed mean water angle (ties: narrower CI).
  Each gets seeds 4 and 5 (n = 5).
- **Confirmatory tests:** each finalist − F8H2, Welch 95% CI, Holm-corrected over the 3 finalists. Each
  finalist − CH3 reference is reported the same way. Everything else (the full ranking, chain-length and
  packing trends from a seed-level linear model) is exploratory.

## 8. Agent evaluation (0.4)

- **Replay benchmark (agent vs random).** On the completed screening table (seed 1–3 means), a selection
  strategy picks candidates in 2 rounds of 5 (budget 10 of 20) and sees results only for what it picked.
  Random: 1,000 replays. Agent (Scientist): 10 independent replays. Metrics: best mean found, regret
  (best in catalogue − best found), and whether a true top-3 candidate was picked. Equal budgets always.
- **Live loop.** The full agent team (Scientist, Engineer, Prosecutor, Judge, Reporter) runs one live round
  on real cluster jobs: up to 5 new alkyl configurations outside the grid (chain length 6–18, packing
  2.0–5.0 chains/nm²), 3 seeds each. Exploratory; reported separately from the grid.
- **Fault injection.** A fault set (copies of real passed runs or written claims, each with one known
  defect, plus unmodified controls) is written to `data/faults.csv` and committed before any system is
  scored on it. Systems: automatic checks only; checks + Prosecutor; checks + Prosecutor + Judge.
  Metrics: faults caught, clean items wrongly rejected, and whether the stated reason is correct.
  Agents are not told which items are faulty.

## Changelog

- **0.1 (Nov 18, 2026):** first frozen version. F8H2 chosen as the fluorinated reference;
  mW threshold tightened from the plan's draft (mean error ≤ 5°) to ≤ 3° plus sign agreement,
  because the reference surfaces differ by only about 3°.
- **0.2 (Nov 18, 2026, still before any held-out mW result was examined):** mW criteria made
  fully explicit (Spearman ≥ 0.8 restored as a required criterion), held-out set H1–H4 and the
  "resolved difference" rule fixed, F8H2 labelled as a comparator only, hexadecane
  liquid–surface validation and the scope rule added.
- **Fitted value (Nov 18, 2026, 19:10 PST):** `eps_scale = 1.260`, from the full 12-run sweep
  (Slurm job 14348792) by the frozen section 2 procedure. Not a protocol change: this value is
  used unchanged for all held-out mW runs (`python -m sims.calibrate heldout-build`).
- **0.3 DRAFT (Nov 22, 2026) — not yet in force; no run may cite it until it is marked final.**
  Triggered by the Stage A results (`results/stage_a.json`), following the failure branches of
  the research plan and section 4 of this protocol:
  1. *mW dropped* (frozen section 2 test failed: Spearman −0.09, F8H2 vs CH3-3.5/nm² order
     flipped). Screening uses small all-atom cylindrical droplets with fewer candidates.
  2. *Thermostats split* (done, `sims/templates/allatom_water.in`): water and mobile coating each
     get their own Nosé–Hoover thermostat; under 0.2 the water ran 304–308 K at 300 K overall.
  3. *L-OPLS for all alkane parameters* (pending the parameter values from Siu, Pluhackova &
     Böckmann, JCTC 8, 1459, 2012, taken from the paper itself): OPLS-AA hexadecane was 15% too
     dense (0.886 vs 0.770 g/cm³). Applied to the hexadecane *and* the coating chains, so the
     liquid–surface model uses one consistent parameter set (section 4). Perfluoroalkyl
     parameters (Watkins & Jorgensen 2001) are unchanged.
  4. *Rerun order once final:* hexadecane bulk density first (section 4, check 2); only if it
     passes, the three reference surfaces × 5 seeds in water, then hexadecane droplets.
  The 0.2 water references stay in the record as the OPLS-AA result; they are not mixed with 0.3.
- **0.3 FINAL (Nov 22, 2026, before any 0.3 run):** items 1–4 of the draft are in force.
  L-OPLS implemented in `tools/forcefield.py` (default parameter set; `use("opls")` reproduces
  0.2): hydrocarbon charges C(H3) −0.222, C(H2) −0.148, H +0.074; methylene-H ε 0.110 kJ/mol;
  CT–CT–CT–CT Ryckaert–Bellemans 0.518787, −0.230192, 0.896807, −1.49134 kJ/mol, applied only
  when all four atoms are hydrocarbon carbons (the constant term V0 = −0.305938 kJ/mol is dropped;
  it changes no force). Values read from Table 2 of the article (USC library access); unit tests
  check the conversion against the paper's Fourier values. Every run records
  `parameter_set` in `system.json`. Hexadecane H atoms split into LH3/LH2 (different ε).
- **0.3.1 (Nov 22, 2026, before any hexadecane droplet run):** hexadecane droplet settings.
  160 molecules (8,000 atoms) on every surface, started as a melted-in-place lattice block;
  box widened to about 160 Å in x because oil spreads far more than water (a 48° drop of this
  size is about 100 Å wide; the gap to its periodic image stays above 50 Å); 1 ns equilibration
  + 1 ns production at 2 fs (`production_hex`), because hexadecane is about 3× more viscous than
  water; same split thermostats; the density probe for the angle fit is the hexadecane carbons
  (`dump_liquid.lammpstrj`). First a pilot of one seed per reference surface to measure cost and
  check that no droplet spreads into a film; the full 5 seeds follow only if the pilot passes.
- **0.3.2 (Nov 23, 2026): automatic run checks (Stage B).** Every finished run passes or fails
  on plain code (`tools/checks.py`, thresholds in `config/thresholds.json`), with the angle
  re-measured from the raw trajectory: completed without errors; liquid and coating mean
  temperatures each 300 ± 5 K; mean potential energy changes by ≤ 2% between production halves;
  angle in (0°, 180°) with circle-fit rms ≤ 2 Å; production halves within 5°; ≤ 2% of the liquid
  more than 10 Å outside the fitted droplet (last 20% of frames); outermost coating atoms drift
  ≤ 2 Å in mean height. Results go to `data/runs.csv` (`tools/registry.py`). PROTOCOL.md, the
  thresholds, the checks, the angle code and the tests are locked by SHA-256
  (`config/locked.sha256.json`, verified in CI); changing them needs a human, a changelog
  entry here, and `python -m tools.lock update`.
- **Hexadecane pilot extension (Nov 23, 2026). Not a protocol change; diagnostic only.**
  The three 0.3.1 pilots (`runs/H_*_s1`) passed temperature and integrity but failed the halves
  check (angle still falling: CH3 100→81°, CF3-cap 96→88°, F8H2 110→74°). Each is continued for
  2 ns from its final state (`python -m sims.extend`; same force field, thermostats and timestep,
  no minimisation or new velocities; verified locally to restart at the identical energy). The
  angle is then measured in 0.25 ns blocks over the whole 4 ns (`results/hex_settling.json`) to
  choose the equilibration length of the 5-seed hexadecane runs, which will be fixed in a 0.3.3
  entry before any of them is built. Extension runs are never reported as results.
- **0.4 (Nov 25, 2026, before any candidate run and any corrected oil run).** Triggered by the oil
  pilot result (section 4b). Water becomes the primary comparison (section 1); hexadecane becomes
  secondary and conditional on the pre-registered oil check (section 4b, one literature correction,
  hard stop). Screening campaign, finalist rule and confirmatory tests fixed (section 7); agent
  evaluation by replay benchmark, one live round and a fault-injection study (section 8). Deadline
  moved to Dec 2, so the campaign is the 21-point alkyl grid rather than 15–20 agent-chosen candidates.
- **0.4.1 (Nov 25, 2026, after the oil check recovered, before any follow-up run is built).**
  Operational rules for two steps section 7 and section 4b item 6 already require; no threshold
  or comparison above changes.
  1. *Replacements* (`python -m sims.screen replace`): a screening run that failed a check, or
     crashed without completing, gets exactly one replacement seed 100 + s; a replacement is never
     replaced. Finalists are chosen only after every replacement has finished, so each candidate's
     screen mean is over 3 seeds where the rule allows it. If all seeds of one candidate crash, its
     replacements wait for an Engineer triage of the crash logs (a systematic set-up fault is fixed
     and recorded here, not rerun around).
  2. *Oil follow-up* (`sims/oil_followup.py`): fresh corrected hexadecane droplets (`O_<surface>_s1–3`,
     H–F ε × 0.75, `production_hex_long`, velocity seed 20,000 + s); the oil-check runs are not reused
     as seeds. Run angle = mean of 0.25 ns blocks over the last 1 ns. A run is averaged only if those
     four blocks span ≤ 8° (otherwise it is reported as unsettled). For reference, the three
     oil-check runs spanned 5°, 8° and 5°. Differences vs F8H2 and vs CH3: Welch 95% CI, exploratory
     (secondary measure), no Holm correction.
- **0.4.2 (Nov 25, 2026, after the first fault-study scoring, before the benchmark and the live round).**
  Agent verification only; no run setting, threshold value, check or comparison changes.
  1. *Version label:* `config/thresholds.json` said 0.3.1 although the protocol was at 0.4.1. It now
     carries the current version (0.4.2), which new runs and check results record. Run settings and
     check thresholds are unchanged since 0.3.1, so runs labelled 0.3.1 and 0.4.x are pooled.
  2. *Disclosure about the first fault study (section 8):* the Prosecutor prompt used for it (prompt
     version 1) named most of the planted fault types and stated the reference values, so its 10/10
     measures recall of disclosed fault types, not detection of unseen ones. Prompt version 2 gives the
     Prosecutor and Judge the study description only.
  3. *Held-out fault set (added to section 8):* 8 faults of types no prompt names (4 metadata faults in
     run packets, 4 faulty claims) and 5 controls, built from protocol 0.3 reference packets not used in
     the first set (`python -m agents.faults heldout-build`, hashes in `data/faults_heldout/frozen.sha256.json`),
     scored with prompt version 2: checks only, checks + Prosecutor, full (3 repeats each).
  4. *Agent code is outside this lock.* Prompts, schemas, validation rules and fault scoring live in
     `agents/`; every logged call and saved agent result records their SHA-256 (`agent_code_sha`) and the
     model that actually answered (server-side fallback is recorded, not hidden). See `docs/agents.md`.
- **Nov 26, 2026 (bookkeeping only; no version change, no run setting, threshold, check or comparison changes).**
  A run that crashed before LAMMPS finished stayed `submitted` in `data/runs.csv`, because the array
  script stops before writing `timing.json`. `tools.slurm collect` now asks sacct about each unfinished
  run and writes `crash.json` for an array task that ended FAILED, TIMEOUT, CANCELLED, OUT_OF_MEMORY or
  NODE_FAIL; the registry then moves the run `submitted -> rejected` (an arrow that already existed) with
  the reason `crashed: Slurm <state> exit <code> after <time>, no LAMMPS error | LAMMPS ERROR line`.
  New locked test: `tests/test_crash_records.py`.
  Review packets (`agents/review.py`) now carry each run's replacement history from `data/runs.csv`
  (whether it is a replacement, and whether its one replacement exists and how it ended), so the Judge
  sees that a crashed replacement cannot be replaced again. New locked test: `tests/test_review_replacements.py`.
- **0.4.3 (Nov 26, 2026, 9 pm; after the confirmatory water result and the finalist oil runs, before any
  run below is built).** Adds one exploratory measurement; no run setting, threshold, check or existing
  comparison changes.
  1. *Oil across the grid (exploratory):* one corrected-hexadecane droplet (`O_<candidate>_s1`, the 0.4.1
     item 2 settings: H–F ε × 0.75, `production_hex_long`, velocity seed 20,001) on each of the 16
     remaining grid candidates (every candidate except the 3 finalists, which have 3 oil seeds, and
     alk_c06_d25, a set-up failure). CH3 and F8H2 already have oil seeds.
  2. *How it is used:* the settled-run rule of 0.4.1 item 2 (last four 0.25 ns blocks within 8°). With one
     seed per candidate there are no per-candidate confidence intervals and no tests; the runs feed only
     an exploratory description (an oil map over chain length × packing, and the same seed-level linear
     trend as for water) and the website. They never change the water result or the finalists.
  3. *Failures:* a crash or unsettled run is reported as such; no replacement seed (deadline).
  4. `config/thresholds.json` carries the version label 0.4.3.
- **0.4.4 (Nov 26, 2026, 10 pm; after the oil follow-up table, before any extension below is built).**
  The oil follow-up of 0.4.1 item 2 is inconclusive under its own rule: oil droplets fluctuate 5–15°
  between 0.25 ns blocks with no drift, so no CH3 or F8H2 run met "last four blocks within 8°". That
  result stands and is reported. This adds a longer average, fixed before any extended data exist:
  1. *Extension:* every oil follow-up run that completed (O_ch3_s1–3, O_f8h_s1–2, the 9 finalist runs) is
     continued for 2 ns from its final state (`<run>/ext/`, `python -m sims.oil_followup extend`), same
     settings and H–F ε × 0.75. Crashed runs (O_f8h_s3) are not extended or replaced.
  2. *Angle:* mean of the 0.25 ns blocks over the last 3 ns (the last 1 ns of production and the 2 ns
     extension: 12 blocks). *Settled:* the means of the first and second 1.5 ns of that window differ by
     ≤ 5° (the water halves limit). The block standard deviation is reported for every run.
  3. *Comparisons:* unchanged from 0.4.1 item 2 (settled runs only; Welch 95% CI vs F8H2 and vs CH3;
     exploratory, secondary measure, no Holm correction). Reported next to the 0.4.1 result, never in
     place of it.
  4. The 0.4.3 add-on (one oil droplet on 16 more candidates) is on hold, not built; if run later it uses
     the same 5 ns + 2 ns length and the rule in item 2. New locked test: `tests/test_oil_extension.py`.
- **0.4.5 (Nov 26, 2026, 11:30 pm; after the 0.4 confirmatory result, before any run below is built).**
  The 0.4 confirmatory test (n = 5, section 7) resolved nothing; that result stands and is reported.
  This adds a second, decisive stage, fixed before any of its runs exist:
  1. *Runs:* water seeds 6–12 for each finalist (`S_<finalist>_s6–s12`) and for both references
     (`B_ch3_s6–s12`, `B_f8h_s6–s12`), the 0.3 settings, velocity seed 10,000 + s. A run that fails a check
     or crashes gets one replacement (seed 100 + s), as in 0.4.1.
  2. *Data:* each finalist uses only its fresh seeds 4–12 (never used to choose it, so free of the winner's
     curse; n = 9). F8H2 and CH3 use all seeds 1–12 (n = 12).
  3. *Answer per finalist,* Welch, with a Bonferroni correction over the 3 finalists (α = 0.05/3):
     - vs F8H2: **worse** if the 98.3% CI of finalist − F8H2 lies below 0; **as good as F8H2** if the 96.7%
       CI (equivalence, two one-sided tests) lies inside ±2°; **better** if the 98.3% CI lies above 0;
       otherwise **inconclusive**.
     - vs CH3: **better than CH3** if the 98.3% CI of finalist − CH3 lies above 0; **not better** if the
       96.7% CI lies inside ±2°; **worse** if the 98.3% CI lies below 0; otherwise **inconclusive**.
     - The ±2° margin is about one run-to-run SD and under half the F8H2 − CH3 gap (4.5°).
  4. Output `results/confirmatory_stage2.json` (`python -m sims.analysis confirm2`), reported next to the
     0.4 result. New locked test: `tests/test_confirm2.py`.
