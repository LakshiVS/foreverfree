# Simulated vs experimental contact angles (Stage A, step 6)

Status: **historical table from Stage A (Nov 22, protocol 0.3).** The water values below are the early 5-seed means. The current reference values and the corrected hexadecane results are in the README and in `results/stage_a_B.json`, `results/oil_check.json` and `results/oil_followup.json`. Raw values: [`data/literature_angles.csv`](../data/literature_angles.csv).

## Sources

1. **Graupe M, Koini T, Kim HI, Garg N, Miura YF, Takenaga M, Perry SS, Lee TR.** Self-assembled monolayers of CF3-terminated alkanethiols on gold. *Colloids Surf. A* **154**, 239–244 (1999). CF3(CH2)nSH and CH3(CH2)nSH, n = 9–15; advancing angles in Fig. 3.
2. **Colorado R Jr, Lee TR.** Wettabilities of self-assembled monolayers on gold generated from progressively fluorinated alkanethiols. *Langmuir* **19**, 3288–3296 (2003). F(CF2)n(CH2)11SH, n = 0–10; water work of adhesion in Table 1, hexadecane in Fig. 3. Water hysteresis about 11° (text).

Both are from the same laboratory (T. R. Lee, Houston). An independent CH3 value (Bain et al., *JACS* **111**, 321, 1989) is still to be added.

## Water

| Our surface | Experimental analogue | Experiment θa | Simulation θ (all-atom, 5 seeds, mean [95% CI]) | Sim − exp |
| --- | --- | --- | --- | --- |
| CH3 (C12, 4.6 nm⁻²) | C11–C12 alkanethiol | 114–115° | 131.0 [129.0, 133.1]° | **+17°** |
| CF3-capped (4.6 nm⁻²) | CF3(CH2)11SH | 108–110° | 130.1 [128.3, 131.8]° | **+21°** |
| F8H2 (3.5 nm⁻²) | F(CF2)8(CH2)11SH | 126° | 132.9 [130.6, 135.3]° | **+7°** |

| Difference | Experiment | Simulation |
| --- | --- | --- |
| F8H2 − CH3 | **+12°** | +1.9 [−0.7, +4.5]° (not resolved, p = 0.13) |
| CF3-capped − CH3 | **−5 to −6°** (CF3 cap wets *more*) | −0.9 [−3.2, +1.3]° (not resolved) |

## Hexadecane

| Our surface | Experiment θa | Simulation |
| --- | --- | --- |
| CH3 | 48–50° | 50.9° (corrected model, `results/oil_check.json`) |
| CF3-capped | 61–66° | not simulated with the correction |
| F8H2 | 80° | 78.0° (corrected model, `results/oil_check.json`) |

Experimental F8H2 − CH3 for hexadecane is about **+31°**, roughly 2.5 times the water difference.
This supports the research plan's choice of hexadecane as the primary metric.

## How to read this

- **Advancing vs equilibrium.** Experiments report advancing angles; the simulation gives an
  equilibrium angle, which lies between advancing and receding. With about 11° hysteresis, the
  experimental equilibrium angle is roughly 5° below the advancing values above, so the
  simulation offsets are, if anything, larger than shown.
- **Packing densities match.** Hydrocarbon SAMs have about 5.0 Å lattice spacing (4.6 chains/nm²)
  and long perfluorinated ones about 5.8 Å (about 3.4 chains/nm²) (Colorado & Lee 2003);
  our surfaces use 4.6 and 3.5.
- **Experimental values marked "read from figure" carry about ±2° reading error.** The water
  values from Colorado & Lee Table 1 are exact up to rounding of the tabulated work of adhesion.

## What this tells us (5 seeds per reference surface)

1. **The direction is right for the telomer:** F8H2 is above CH3 in both.
2. **The size is not:** the simulation compresses the water difference from about 12° to about
   2°, which the 5 seeds cannot resolve; the CH3 surface comes out about 17° too hydrophobic.
3. **The CF3-cap effect:** experiment shows a CF3 cap wets *more* than CH3; the simulation now has
   the same sign but only −0.9°, not resolved.
4. **Related findings (Nov 22):** OPLS-AA hexadecane is 15% too dense at 300 K (0.886 vs 0.770
   g/cm³), the known over-ordering of long alkanes in OPLS-AA, which likely also affects the
   coating chains; and the all-atom water runs about 6 K hot (304–308 K) while the whole mobile
   group holds 300 K, a single-thermostat artefact.

These are force-field questions (research plan Q4–Q6) to raise at Gate A, not reasons to change
the frozen protocol after the fact. Candidate checks: the CH3/CH2 – water Lennard-Jones
cross-interaction, the partial charges at the CF3–CH2 junction (the dipole the experiments
detect), and the effect of the frozen anchor layer on chain mobility.
