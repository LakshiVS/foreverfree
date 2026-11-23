# ForeverFree simulation protocol

**Current version: 0.3.2 (Nov 23, 2026). Changes are listed in the changelog at the end.**
Every run records the protocol version it used. Changing anything below means a new version
with a dated entry in the changelog; agents cannot edit this file.

## 1. Pre-registered decisions

| Item | Decision |
| --- | --- |
| Fluorinated reference for all primary and secondary comparisons | **F8H2** fluorotelomer monolayer, CF3(CF2)7(CH2)2–, 3.5 chains/nm². A fluorinated (PFAS-type) comparator: never a PFAS-free candidate, and not claimed to represent all fluorinated coatings |
| Other reference surfaces (reported, not the comparison baseline) | CH3(CH2)10– at 4.6 chains/nm² (hydrocarbon reference); CF3(CH2)10– at 4.6 chains/nm² (CF3-capped) |
| Primary comparison | Hexadecane contact-angle difference, each PFAS-free candidate vs F8H2 |
| Secondary comparison | Water contact-angle difference vs F8H2 |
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

## 5. Scope rule when time runs short

If Gate A slips, the candidate-screening scope is cut. Replication (seed counts above),
held-out validation and the hexadecane setup checks are never reduced to keep the schedule.

## 6. Contact-angle measurement

`tools/contact_angle.py`: 2D density map over production frames, boundary at half bulk density,
circle fit excluding 5 Å above the surface, cos θ = (z_surface − z_centre)/R, block-averaged
standard error (5 blocks), angle reported separately for each half of production.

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
