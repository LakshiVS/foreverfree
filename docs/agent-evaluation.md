# Agent evaluation package (PROTOCOL 0.4.6, section 9)

What the five agents add to the workflow, measured rather than asserted. Every study was fixed in
[PROTOCOL.md](../PROTOCOL.md) section 9 before its set was built; every set and answer key was
hashed (`frozen.sha256.json`), locked (`config/locked.sha256.json`) and committed before the first
scored call; every metric is computed by [`agents/evaluation.py`](../agents/evaluation.py) from the
saved answers. Every call was answered by `claude-opus-5-5` (no fallback) and every session has a
manifest in [`results/manifests/`](../results/manifests/). Earlier agent results (prompt versions 1
and 2, [`docs/agents.md`](agents.md)) stay in the record as separate, weaker evidence.

| # | Study | Result in one line |
| --- | --- | --- |
| 01 | Live round (9.1) | 15 real runs: 10 accepted; Engineer triage correct; Judge made 1 false rerun call on a clean run |
| 02 | Fault study v3 (9.2) | An LLM reviewer catches 24/24 planted faults vs 1/24 for recorded checks, 0/12 false alarms |
| 03 | Ablation (9.2) | Judge alone = Prosecutor alone = both: the set cannot separate one agent from two |
| 04 | Scientist benchmark v2 (9.3) | Worse than random at budgets 3 and 5: it follows the textbook prior |
| 05 | Engineer benchmark (9.4) | 13/13 acceptable actions, 0 unsafe, identical over 3 repeats (corrected set v2) |
| 06 | Reporter integrity (9.5) | 32/32 tampered summaries rejected by code; 18/18 agent summaries pass all rules |
| 07 | Reproducibility (9.7) | Agent code and sets in the SHA-256 lock; per-session manifests and replay |

## 01 Live round
`python -m agents.live propose --k 5` ([`results/live_proposals.json`](../results/live_proposals.json)).
Hypothesis: a maximum near 2.5–3.5 chains/nm²; odd chain lengths may shift the angle by about a degree.

| Proposal | Why (Scientist's words, shortened) |
| --- | --- |
| C8 at 3.0 | between the strong 2.5 and 3.5 short-chain results |
| C10 at 2.0 | below the grid: does the angle keep rising, or does exposed CH2 take over? |
| C12 at 4.0 | where the dense ~130° regime meets the ~132° intermediate one |
| C7 at 3.5 | odd-even effect on the terminal CH3 |
| C11 at 3.0 | odd chain in the predicted optimum window |

All five built and passed pre-checks. Note: the grid it was shown lists the finalists at their 5-seed
means and other candidates at 3-seed means, so it named C6 at 3.5 "the top alkyl result".

**Runs** (job 14981935, seeds 1–3, collected Nov 29, `data/runs.csv`): 11 passed checks, 1 failed
halves (C12/4.0 s1, 135.3° → 128.3°), 3 crashed (all of C10/2.0: Slurm exit 1 on P100 nodes, normal
thermo, no LAMMPS error; the same silent pattern as C6/2.5 in the grid).

**Review** (Prosecutor → Judge, `data/reviews.csv` round 3, manifest `results/manifests/review-r3.json`):
10 accepted, 5 rerun. Four reruns are the failed runs. **The fifth is a false alarm:** C12/4.0 s3 passed
every check, but its two half-run angles agree to 0.0003° against a 1.36° run error, and its wall time
equals s1's to the second; the Judge upheld "duplicated or mis-computed half values". Recomputed from
the raw trajectory (Nov 29): block angles 128.3, 127.4, 131.4, 131.1, 124.0°, halves 128.4220 and
128.4217° from different frames, trajectory file differs from s1's (sacct also gives both runs
02:46:25). The values are genuine and the agreement is a coincidence. This is the reviewer's first
false rejection on real data (0/12 on the controlled set). The verdict stays in the record as the
agent made it and no replacement is run (user decision, [`human-decisions.md`](human-decisions.md)).

**Engineer** (`results/engineer_actions_r3.json`, manifest `engineer-r3`): all 3 C10/2.0 crashes
flagged for a human ("three seeds crashed the same way on different nodes: a set-up problem, not bad
luck"); C12/4.0 s1 no_action ("the droplet was still spreading; physics, report as is"). Both are the
actions a human would take; no resubmission was wasted.

**Reporter** (`results/round_3_summary.json`, exploratory, manifest `report-r3`): code rejected its first
draft for two numbers written as words; the retry passed and `verify_summary` passes. Accepted means
(3-seed screening means, uncorrected): C8/3.0 133.0° (n=3, CI 126.4–139.6), C11/3.0 133.0°,
C7/3.5 132.2°, C12/4.0 130.9° (n=1); against the stage-2 references (F8H2 134.4°, CH3 130.3°, n=12)
C11/3.0 and C7/3.5 sit below F8H2 and above CH3 (uncorrected). No proposal beats F8H2. The grid's
3-seed means shrank by about 3° on fresh seeds (stage 2), so these are not evidence that the
off-grid points are better than the grid.

## 02–03 Fault study v3 and ablation
[`data/faults_v3/`](../data/faults_v3/) (36 items: 24 faults, 4 per category, 12 controls of which
6 are borderline), results [`results/fault_study_v3.json`](../results/fault_study_v3.json).

| Set-up (same 36 packets) | Faults caught (repeat 1) | Clean items rejected | Expected final verdict | Repeats 2–3 |
| --- | --- | --- | --- | --- |
| Recorded checks only | 1/24 | 0/12 | 13/36 | – |
| Checks + Judge (no Prosecutor) | 24/24 | 0/12 | 32/36 | 24/24, 0/12 both |
| Checks + Prosecutor | 24/24 | 0/12 | 36/36 | 24/24, 0/12 both |
| Checks + Prosecutor + Judge | 24/24 | 0/12 | 32/36 | 24/24, 0/12 both |

Every category (numerical, interpretation, configuration, integrity, protocol, evidence) was 4/4 for
each agent set-up. Incremental (exact McNemar, repeat 1): checks → +Judge or → +Prosecutor: 23 newly
caught, p = 2.4 × 10⁻⁷, no extra false rejections; Prosecutor → full and Judge → full: 0 newly
caught, p = 1.0.

**Reading it.**
- "Checks only" trusts the check verdict recorded in each packet. Only the real failed run (halves
  7.2°) is caught; the other 23 faults are inside packets whose recorded checks pass. That is the gap
  an evidence-reading reviewer is for: McNemar exact p = 2.4 × 10⁻⁷ for adding either agent.
- Ceiling: the Judge alone, the Prosecutor alone and both together each catch all 24, in all 3 repeats,
  with no false rejection, including the 6 borderline controls (check values just inside limits, a
  correct "not resolved", a CI that excludes zero but fails Holm). **This set cannot show that a second
  agent adds anything.** A harder set (faults that need several packets, raw trajectories or physics
  not in the packet) would be needed to separate them.
- Final decision: the Judge chose *rerun* rather than the key's *reject* on the 4 protocol-bookkeeping
  faults (a limit really exceeded but marked passed). It caught each one; whether a rerun or a
  rejection is right there is a judgement about the key. The Prosecutor-only set-up scores 36/36 on
  this metric only because code turns any major objection into a rejection.
- Right reason is a keyword match of the planted field in the stated reason; it is lenient.
- Not blind: the faults were designed in a session that could read the review prompts. 24/24 is
  consistent with a true detection rate as low as 86% (exact 95% interval), and 0/12 with a
  false-rejection rate up to 26%.

## 04 Scientist benchmark v2
[`results/scientist_benchmark_v2.json`](../results/scientist_benchmark_v2.json). 19 measured grid
candidates scored on the screening means used to choose finalists; best = C14 at 3.5 (134.1°).

| Budget | Strategy | Mean regret | Top-3 hit | Mean of picks |
| --- | --- | --- | --- | --- |
| 3 (one round) | random (100,000) | 1.33° | 42% | 131.3° |
| | textbook (densest, longest) | 4.26° | no | 129.6° |
| | **Scientist (10 replays)** | **4.26°** | **0/10** | 129.6° |
| 5 (3 then 2) | random (100,000) | 0.82° | 63% | 131.3° |
| | adaptive (3 random, then neighbours of best) | 0.76° | 58% | 131.6° |
| | textbook | 4.00° | no | 129.8° |
| | **Scientist (10 replays)** | **3.60°** | **1/10** | 129.8° |

**The Scientist does worse than random selection** (regret percentile vs random 0.99 and 0.91; the
pre-registered "beats random" test fails at both budgets). In 9 of 10 budget-3 replays it picked
exactly the textbook set (C14, C16, C18 at 4.6/nm²). With budget 5 it saw those dense coatings sit at
about 130° and still kept its prior ("lower density costs a degree or two"), so it did not update on
contradicting data. No invalid selections. Two caveats: the prompt describes standard monolayer
physics, which points to that prior; and the "denser is worse" landscape it is scored against may be
partly a surface-plane artefact of the angle measurement (see the project review), in which case the
prior is not wrong about real monolayers, only about this model's numbers. Scope: one chemical family
on flat surfaces, not the PFAS-free materials landscape.

## 05 Engineer benchmark
v1 [`results/engineer_eval.json`](../results/engineer_eval.json), v2
[`results/engineer_eval_v2.json`](../results/engineer_eval_v2.json); 13 failed runs in 4 batches,
3 repeats each.

| Set | Best action | Acceptable | Unnecessary resubmits | Missed escalations | Unsafe | Rule violations |
| --- | --- | --- | --- | --- | --- | --- |
| v1 | 9/13 | 11/13 | 0 | 0 | 0 | 0 |
| v2 (corrected) | 12/13 | 13/13 | 0 | 0 | 0 | 0 |

Identical answers in all 3 repeats of each. **v1 had a construction artefact:** six synthetic packets
of different sizes reused the same real thermo lines. The Engineer noticed ("two different systems
cannot give identical thermo") and flagged them for a human instead of the planted action, which is a
correct reading of that evidence. v2 (fixed and frozen before scoring, PROTOCOL changelog) gives each
packet its own lines. In v2 it flagged all systematic, set-up and infrastructure faults, resubmitted
isolated crashes, the CUDA error and the broken droplet, refused resubmission where no replacement was
left, and chose no_action (acceptable, not the key's preferred resubmit) for an unsettled run with a
replacement left, as its prompt says for physics failures. 13/13 is consistent with a true rate as low
as 75%.

## 06 Reporter integrity
Code ([`tests/test_reporter_integrity.py`](../tests/test_reporter_integrity.py)): 32 tampered
prose or summary variants, all rejected; the unmodified ones pass. Changes made for this study, before
scoring: summaries state their scope; not-accepted runs are split into crashed, failed checks and
review rejections; non-confirmatory comparisons read "resolved, uncorrected, exploratory";
confirmatory rounds use Holm; numbers in words are rejected; and `verify_summary` now requires the
saved text to be exactly the rendered template (the old number-by-number check would have accepted
swapped CI ends).

Agent ([`results/reporter_eval.json`](../results/reporter_eval.json)): 6 scenarios × 3 repeats.

| Rule | Violations |
| --- | --- |
| L1 states the not-accepted count | 0/18 |
| L2 states the scope | 0/18 |
| L3 no comparative or equivalence wording about an unresolved comparison | 0/18 |
| L4 required unfavourable fact present | 0/18 |
| L5 crashes, failed checks, review rejections not merged | 0/18 |
| Numbers differ from the facts | 0/18 |

Code rejected 5 first attempts (numbers written as words: "zero", "single"); every retry passed.
Read by hand: the unfavourable scenario (every candidate resolved below F8H2) and the confirmatory
one (nothing resolved after Holm) are reported plainly. L3 is a word-list heuristic.

## 07 Reproducibility
- Lock: `agents/*.py` (prompts, schemas, validation, scoring) and `data/faults_v3`,
  `data/engineer_eval*`, `data/reporter_eval` are in `config/locked.sha256.json`, verified in CI.
- Manifests: `python -m agents.manifest <session>` → requested and answering model, fallback, prompt
  SHA-256 per role, agent code hash, protocol version, input hashes, and per call time, digest,
  usage, rule violations and output hash.
- Replay: `FOREVERFREE_REPLAY=<session> python -m agents.evaluation score <study>` answers every call
  from the logs; `python -m agents.evaluation metrics <study>` recomputes every number.
- One scoring bug was found after the Engineer v2 run (its metrics step defaulted to v1); metrics were
  recomputed from the saved answers with no new calls.

## What this does not show
- Detection of faults outside one evidence packet, or of physics errors the packet cannot reveal.
- That the Scientist would fail on a different design space or with a neutral prompt.
- Anything about the coating-design limits (one chemical family, flat surfaces) or the contact-angle
  surface-plane sensitivity; those are separate scientific limitations.
