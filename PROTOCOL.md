# ForeverFree simulation protocol

**Version 0.1 — frozen Nov 18, 2026, before any held-out mW result was looked at.**
Every run records the protocol version it used. Changing anything below means a new version
with a dated entry in the changelog; agents cannot edit this file.

## 1. Pre-registered decisions

| Item | Decision |
| --- | --- |
| Fluorinated reference for all primary and secondary comparisons | **F8H2** fluorotelomer monolayer, CF3(CF2)7(CH2)2–, 3.5 chains/nm² |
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

- Calibration surfaces: CH3 and F8H2 (all-atom references from the physics gate).
- Held-out surfaces: CF3-capped now; more held-out surfaces are added as their all-atom
  references are run (target ≥ 4). Results on a held-out surface are never used to refit.

**mW passes only if all three hold on the held-out set:**

1. Spearman rank correlation with all-atom ≥ 0.8 (evaluated once ≥ 4 held-out surfaces exist);
2. mean absolute angle error vs all-atom ≤ **3°**;
3. the sign of (F8H2 − surface) matches all-atom for every held-out surface whose all-atom
   difference is resolved (95% CI excludes zero).

If mW fails, it is dropped and screening uses small all-atom cylindrical droplets with fewer
candidates (research plan, section 10).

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

## 4. Contact-angle measurement

`tools/contact_angle.py`: 2D density map over production frames, boundary at half bulk density,
circle fit excluding 5 Å above the surface, cos θ = (z_surface − z_centre)/R, block-averaged
standard error (5 blocks), angle reported separately for each half of production.

## Changelog

- **0.1 (Nov 18, 2026):** first frozen version. F8H2 chosen as the fluorinated reference;
  mW threshold tightened from the plan's draft (mean error ≤ 5°) to ≤ 3° plus sign agreement,
  because the reference surfaces differ by only about 3°.
