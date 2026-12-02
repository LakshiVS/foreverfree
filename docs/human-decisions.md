# Human decisions

Decisions the protocol hands to a human (PROTOCOL 0.4.1: "a systematic set-up fault is fixed and
recorded here, not rerun around"). Each entry: the evidence, the decision, and how it is tested.

## Nov 25, 2026: the four silent crashes (C6 at 2.5/nm², all 3 seeds; C16 at 2.5/nm², seed 1)

**Evidence** (`data/engineer_packets.json`, `logs/crash_tails.txt`): every crash was on a Tesla P100
(nodes e21-07, e21-08, e21-09, e22-15). Slurm reports exit code 1 after 6 min to 2.5 h. Thermo was normal
to the last line (about 300 K, steady energy), and LAMMPS printed no error. 33 other grid runs passed on P100s.
**Engineer agent** (`results/engineer_actions.json`): flag_for_human on all four. Its claim that C16 s1
had already crashed twice is wrong: its replacement had only just been built.

**Decision:** use the one replacement the protocol allows (seeds 101–103) for C6 at 2.5/nm², on V100 GPUs
(`tools.slurm submit --gpu-type v100`). Nothing in the inputs, checks or thresholds changes. The C16
replacement (s101) is already queued on any GPU.

**What would change the reading:** if the V100 replacements finish and pass, the crashes are attributed
to the P100 nodes and the C6 point is kept. If they crash again, C6 at 2.5/nm² is reported as a set-up
failure: no angle is given for it, and the grid has 19 of 20 candidates. No further replacement is made.

**Outcome (Nov 26, 2026):** all three V100 replacements crashed the same way: exit code 1 after
15–39 min (job 14874587, nodes d14-06, d14-08, d14-12), normal thermo to the last line, no LAMMPS
error. The P100 explanation is rejected. As decided above, C6 at 2.5/nm² is reported as a set-up
failure with no angle, and the grid has 19 of 20 candidates. The C16 replacement (s101) passed.
Two other runs also crashed silently in this batch, and neither is replaced: the C8 at 2.5/nm²
replacement (s101, 30 min; C8 at 2.5 keeps n = 2) and the oil reference run O_f8h_s3 (after 5 h;
the oil comparison uses F8H2 n = 2). All nine silent crashes so far are on sparse (2.5/nm²) alkyl coatings
or the F8H2 oil run, which points to the systems rather than to GPU hardware. The cause is not
diagnosed, so this is reported as a limitation. Log tails: `logs/crash_tails_replacements.txt`.

## Nov 29, 2026: the Judge's rerun call on a clean live-round run (C12/4.0, seed 3)

**Evidence** (`data/reviews.csv` round 3, `results/manifests/review-r3.json`): the run passed every
automatic check. The Judge upheld a Prosecutor objection that its two half-run angles (128.4220° and
128.4217°) agree too closely against a 1.36° run error to be real, and that its wall time equals seed 1's.
Recomputed from the raw trajectory: block angles 128.3, 127.4, 131.4, 131.1, 124.0°; the halves come from
different frames; the trajectory differs from seed 1's; Slurm gives both runs 02:46:25. The data are
genuine and the agreement is a coincidence, so the verdict is a false alarm.

**Decision (user):** keep the Judge's verdict as the agent made it. The run stays out of the round-3
numbers (C12/4.0 is reported on one accepted seed), no replacement is run, and the false alarm is reported
in `docs/agent-evaluation.md` as the reviewer's first false rejection on real data.

**What would change the reading:** nothing further is run; the round is exploratory and does not feed
the confirmatory answer.

## Nov 29, 2026: the live-round coating that crashed on every seed (C10 at 2.0 chains/nm²)

**Evidence** (`data/packets/eng_r3.json`, `results/engineer_actions_r3.json`): all three seeds stopped with
Slurm exit code 1 after 7 to 43 minutes on P100 nodes, with normal thermo to the last line and no LAMMPS
error. The Engineer flagged all three for a human as a set-up problem, not chance. This is the same
pattern as C6 at 2.5 chains/nm², which also crashed on V100 replacements.

**Decision:** the same rule as C6 at 2.5/nm². C10 at 2.0/nm² is reported as a set-up failure with no angle.
No replacement is run: the live round is exploratory and every silent crash so far is on the loosest
coatings, which points to the systems rather than to the hardware. The cause is not diagnosed and is
reported as a limitation.

## Dec 1, 2026: one-droplet scaling runs on 4 GPUs excluded

**Evidence** (`results/scaling_breakdown.json`, read from `runs/scaling_p100|v100/gpu_r1_n4/log.lammps` on CARC):
every scaling case starts from the same saved droplet, so E_pair at the end of the 200-step warm-up must match
the 1-GPU run (−34,415.85 kcal/mol). It does on 1 and 2 GPUs of every type, and the 4× system matches on 1, 2
and 4 GPUs. The one-droplet case on 4 GPUs used a 2 × 1 × 2 processor grid, which splits the thin coating and
water layer vertically, and its E_pair at step 200 is +580,508 kcal/mol (Temp 347.6 K) on both P100 and V100.

**Decision:** the two one-droplet 4-GPU runs are excluded from every speed-up, efficiency and Amdahl fit. Their
reported 1.91× (P100) and 1.87× (V100) are not used. The raw series files `results/scaling_p100.json` and
`results/scaling_v100.json` are left as written by `sims.scaling analyse`; `tools/gpu_figures.py` reads the
`valid` flag in `results/scaling_breakdown.json`. No production run is affected: every production simulation ran
on one GPU.
