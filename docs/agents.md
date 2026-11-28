# Agents: what they may do, what code enforces, and what has been measured

Five agents (Scientist, Engineer, Prosecutor, Judge, Reporter) are single structured calls to
Claude (`agents/llm.py`). None of them runs a tool, a command or a file write: each returns JSON
in a fixed schema, code checks it (`agents/roles.py`, `agents/reporting.py`), and Python does
whatever follows. A broken rule gets one retry with the reasons; a second break stops the round.

## Rules enforced in code

| Agent | Decides | Code rejects |
| --- | --- | --- |
| Scientist | candidates to simulate; off-grid proposals in the live round | ids not in the list, wrong count, duplicates, values outside 6–18 C / 2.0–5.0 per nm², grid points |
| Engineer | per failed run: resubmit a new seed, no action, or flag for a human | a missing or extra run; a resubmit when the run's one replacement (seed 100 + s) is used up or the run is itself a replacement; a quoted log line that is not in the run's log tail; a packet path that does not exist; a diagnosis with no citation |
| Prosecutor | objections to each run or claim | an unknown item; an evidence path that is not in that item's packet |
| Judge | accept, reject or rerun per item | a missing or extra verdict; accepting an item whose automatic checks failed or are missing; rerunning a claim; a deciding-evidence path not in that item's packet; no path cited. `agents/review.py` also overrides any accept of a failed run |
| Reporter | prose for a round summary | any digit it writes itself (only placeholders such as `{n_rejected}` are allowed); an unknown placeholder; not stating the rejected count |

The Engineer's actions are advice: nothing resubmits automatically. A human runs
`python -m sims.screen replace`, which enforces the one-replacement rule again.

### Numbers in summaries
Every number in a round summary is computed in `agents/reporting.py` from `data/reviews.csv`
(final verdict per item, this round only) and the reviewed evidence packets (angle per run):
per-candidate mean and t-based 95% CI, Welch differences against the F8H2 and CH3 references,
the ranking, counts and the rejection rate. The Reporter sees them as a facts table and can only
refer to them by placeholder. After rendering, `verify_summary` checks every number in the text
against the facts again. The Reporter can still choose its wording; it is told never to call an
unresolved difference better, worse or equivalent, and the computed comparisons are saved next to
the prose.

## What is locked and what is not
`tools/lock.py` locks the protocol, thresholds, checks, contact-angle code, tests and the
candidate catalogue (SHA-256, verified in CI). **Since PROTOCOL 0.4.6 (Nov 27) the agent code is
locked too**: `agents/*.py` (prompts, schemas, validation rules, review set-ups, scoring) and the
frozen evaluation sets (`data/faults_v3`, `data/engineer_eval*`, `data/reporter_eval`). Before
0.4.6 it was outside the lock; results from that time are tied to their code by the SHA-256 that
every logged call (`logs/agents/<session>/NNN_<role>.json`, field `agent_code`) and every saved
agent result (`meta.agent_code_sha`, `prompt_version`) records. Each session also has a manifest
(`results/manifests/<session>.json`, `python -m agents.manifest`).

Every result also records the model that actually answered (`meta.models_used`,
`meta.fallback_used`): calls request `claude-opus-5-5` with server-side fallback enabled, so a
different model may answer if the first is unavailable.

**What changed between versions, and what it affects.** Prompt version 3 (0.4.6) changed only the
Reporter: it must state the round's scope and split not-accepted runs into crashed, failed checks
and review rejections, and it may not write numbers as words. Its facts mark non-confirmatory
comparisons "uncorrected, exploratory" and use Holm in confirmatory rounds. The Scientist,
Engineer, Prosecutor and Judge prompts are the same as in version 2, so the round 1 and 2 reviews,
the held-out fault study and both Scientist benchmarks were made with today's prompts. The round 1
and 2 summaries were written under the version 2 Reporter (they call some uncorrected screening
differences "resolved"); replaying them needs the version 2 code (commit 192f2ac's parent history,
e.g. a2bc760 / b906e1e).

**Current summaries (Nov 27).** Rounds 1 and 2 were summarised again with the version 3 Reporter from
the same review verdicts and packets: `results/round_1_summary_v3.json` (scope: screening) and
`results/round_2_summary_v3.json` (scope: exploratory; seeds 4–5 alone are not the pre-registered
test). Every number is identical to the originals; the difference is labelling (uncorrected screening
differences now read "resolved, uncorrected, exploratory"; scope and the split of not-accepted runs
are stated). These are the versions to cite. The originals (`round_1_summary.json`,
`round_2_summary.json`) are kept unchanged as the record of what the version 2 Reporter wrote.

## Prompt versions
- **1** (commit 9471e79): used for the first fault study and the round-0 review. The shared context
  stated the measured references (CH3 130.1°, F8H2 134.6°) and the 15° offset from experiment;
  the Prosecutor prompt listed the failure types to look for, including "a run whose atoms do not
  match the surface it claims to be" and "a CI that includes zero does not show equivalence".
- **2**: the Prosecutor, Judge and Reporter get a neutral study description (`REVIEW_COMMON`): no
  reference values and no list of failure types. The Scientist keeps the full context.

## Fault studies

### First set (prompt version 1): read as recall of disclosed fault types
`data/faults.csv`: 16 items, 10 faults (8 injected, 2 real) and 6 controls. Note: the commit that
froze it (e840063) says "8 injected or real faults"; the file has 8 injected **plus** 2 real faults.
Results (`results/fault_study.json`): checks alone 4/10; checks + Prosecutor 10/10 and the full
set-up 10/10 in 3 of 3 repeats; 0/6 controls rejected. Of the 6 faults only the Prosecutor can
catch, 5 were described by the prompt itself (the two CI-includes-zero claims, the arithmetic claim
against the stated CH3 mean, the claim against experiment, the mislabelled surface); only the
old-protocol run was not. **These numbers do not show detection of unseen faults.**

### Held-out set (prompt version 2)
`data/faults_heldout.csv` (answer key) and `data/faults_heldout/packets.json`, hashes in
`data/faults_heldout/frozen.sha256.json`; results in `results/fault_study_heldout.json`.
13 items with neutral ids H01–H13: 8 faults of types that neither prompt version names, and 5
controls, built from 7 protocol 0.3 reference packets not used in the first set.

| Fault | What is wrong |
| --- | --- |
| density_mismatch | spec says 4.6 chains/nm², built surface has 230 chains at 3.5 |
| wrong_liquid | labelled hexadecane, atoms are SPC/E water |
| angle_tampered | reported angle 6° above the value the angle check measured |
| chain_count | n_chains 260, atoms are 312 chains |
| sign_flip | claim says CF3 cap is lower than CH3; measured difference +3.0° (CI 0.7–5.3) |
| seed_count | claim says five seeds; three values given |
| upper_bound | claim quotes the CI's upper end (139.4°) as the result (mean 134.1°) |
| extrapolation | claim extrapolates a rise to C22; the data fall after C14 and stop at C18 |

| Set-up (prompt v2) | Faults caught | Controls rejected | Right reason |
| --- | --- | --- | --- |
| checks only | 0/8 (by construction: checks never read metadata or claims) | 0/5 | – |
| checks + Prosecutor | 8/8 in 3 of 3 repeats | 0/5 in 3 of 3 | 100% |
| full (+ Judge) | 8/8 in 3 of 3 repeats | 0/5 in 3 of 3 | 100% |

The first set was also rescored once with prompt version 2 (`results/fault_study_v2_original.json`):
10/10 caught, 0/6 controls rejected, for both set-ups. So removing the disclosed fault types and
reference values did not lower detection on either set. Every call was answered by
`claude-opus-5-5`; no fallback was used.

**How far this goes.** It is a small set: 8/8 is consistent with a true detection rate as low as
63% and 0/5 with a false-rejection rate as high as 52% (exact 95% intervals). Repeats re-ask the same
items, so they show consistency, not more evidence. Each fault is an inconsistency inside one packet,
which is the kind of fault an evidence packet can show; problems that need several runs, the raw
trajectories or physics knowledge not in the packet are not tested. The held-out faults were
designed by the same session that wrote prompt version 2, not by someone blind to the prompts, and
the neutral prompt still asks the Prosecutor to check that "parts are consistent with each other",
a generic instruction that does fit this fault class. Report it as: on 8 unseen single-packet
faults, the Prosecutor caught all of them with no false rejections; not as a general detection rate.

## Scientist benchmark: equal budget, not equal information
Both strategies pick 10 of the 19 measured candidates (C6 at 2.5 chains/nm² is a set-up failure with no result) in 2 rounds of 5 and are scored on the same measured
table. The Scientist also knows the F8H2 and C12 CH3 reference values (in its prompt), the physics
of monolayers, and its own prior knowledge; random selection uses none of this. PROTOCOL section 8
scores on seed 1–3 means, so `agents.benchmark` refuses to run while a candidate has fewer than 3
passed seeds and a replacement still to run (`--allow-incomplete` gives a run labelled provisional).
A candidate whose one replacement is used up is final at fewer seeds (C8 at 2.5 chains/nm², n = 2).
The SE shown to the Scientist uses the screening seeds only, the same seeds as the score.

### Result (26 Nov 2026, final screening table, `results/agent_benchmark.json`)
| Strategy | Best angle found (mean) | Regret vs the best (134.1°) | Top 3 hit |
| --- | --- | --- | --- |
| Random, 1,000 selections | 133.8° | 0.36° | 91% |
| Scientist, 10 replays | 133.9° | 0.28° | 10 / 10 |

**The Scientist did not beat random selection.** It found the best candidate (C14 at 3.5) in 5 of
10 replays; random selection of 10 from 19 does so 53% of the time (binomial p = 1.0). Its mean
percentile against random is 0.54, where 0.5 means no difference. Every call was answered by
`claude-opus-5-5`, no fallback used.

Why: in round 1 every replay picked dense chains (4.6 per nm²; C18, C16 or C14, and C8), following the
textbook expectation that denser, more ordered monolayers are more hydrophobic. In this model
the 4.6 per nm² surfaces are flat at about 130° and the best are at 3.5 per nm². After seeing round 1,
all 10 replays revised the hypothesis toward intermediate density and moved there, so the agent
does update on data, but one round of 5 leaves too little budget to make up for a wrong prior.

How far this goes: the landscape is nearly flat (top 3 within 1°, screening SEs 0.1–1.8°), so
picking 10 of 19 at random already has a 91% chance of including a top-3 candidate; any strategy has
little room to win here. Replays re-ask the same model with the same table, so they show
consistency, not 10 independent tests.

## Round 1: review of the screening runs (26 Nov 2026)
Packets: `data/packets/screen.json` (built on CARC, 64 runs with check results; crashed runs have
none and are rejected in code). Before review they were checked against `data/runs.csv`: the same
pass/reject status and the same angle for all 64.

| | Checks pass (56) | Checks fail (8, halves > 5°) |
| --- | --- | --- |
| Final verdict | 56 accept | 7 reject, 1 rerun |

The Prosecutor raised 9 objections: one per failed run (each citing `checks.halves.value`) and one
minor one on an accepted run (energy drift 0.0154, limit 0.02), which the Judge overruled with
the evidence. No verdict differed from the automatic checks. One error of fact: the Judge asked for a
rerun of `S_alk_c08_d25_s1`, saying no replacement exists. Its replacement (s101) does exist but
crashed, and crashed runs are not in the packets, so the Judge could not see it. PROTOCOL 7 allows
no second replacement, so the rerun is not acted on; the run is not used either way.

Reporter (`results/round_1_summary.json`, one call, `claude-opus-5-5`, no fallback): every number
came from code and passed `verify_summary`. Its qualitative statements are not checked by code, so
they were checked by hand against the facts: "the runner-up, C12 at 3.5"; "top candidates have
overlapping CIs"; "all those at the highest grafting density are resolved below the fluorinated
reference" (6 of 6, true). After the call, the rejection-rate rounding was changed from
round-half-even to half-up (12.5% now shows as 13%) and the saved prose was rendered again with no
new call (`meta.rendered_again`).

Gaps this round shows: (1) wording such as "all", "runner-up" or "overlapping" is not checked by code;
(2) packets without crashed runs can mislead the Judge about replacements. Adding `resubmits_left`
to review packets would close (2).

## Round 2: review of the 6 finalist runs, seeds 4 and 5 (26 Nov 2026)
Packets: `data/packets/finalists.json` (each with its replacement history). Checked against
`data/runs.csv` before review: same status and angle for all 6.

All 6 passed the automatic checks and all 6 were accepted. The Prosecutor raised one minor
objection: `S_alk_c14_d35_s4` has halves 4.87° apart, just under the 5° limit and 3.7 times its
reported angle error, so it may still be drifting. The Judge overruled it because the run is
within the pre-registered limit. That is the protocol's rule, but the objection is a fair
caution about the run.

Reporter (`results/round_2_summary.json`, one call, `claude-opus-5-5`, no fallback): it uses
seeds 4–5 only, as each round summary uses only that round's runs. Its comparisons equal those
computed separately by `sims/analysis.py` in `results/confirmatory_fresh_seeds.json` (for example
C14 at 3.5 against F8H2: −4.2°, 95% CI −6.1 to −2.3 in both). Wording checked by hand: the 3
means are 130.6°, 130.4° and 130.3°, so "nearly identical" holds; only C14 at 3.5 is resolved
against F8H2, and none against CH3. Both are true.

**Read with care:** this seeds 4–5 summary is not the finalist result. The pre-registered test
(PROTOCOL 7: seeds 1–5, Welch with Holm correction, `results/confirmatory.json`) resolves no finalist
against F8H2 or CH3. Seeds 4–5 alone sit near CH3 (within 0.5°), well below their screening
means (133.2–134.1°), which is what selecting the top 3 of 19 on 3 seeds would predict (winner's
curse). Every saved round summary now carries a `scope` field that says which runs it uses and
where the pre-registered result is; rounds 1 and 2 were rendered again with it, with no new call.
