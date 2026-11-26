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
