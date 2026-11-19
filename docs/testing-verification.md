# ForeverFree — Testing and Verification Plan

Nov 18, 2026 · @Lakshi VS

Every result passes three layers: plain-code automatic tests, an adversarial AI review, and human spot checks. AI can add doubt but never override a failed automatic test. This addresses the failure in Prof. Nakano's agentic-AI lecture (the Schwartz slide), where an agent adjusted parameters to make plots match and its self-review found nothing wrong.

## 1. AI layer: Prosecutor and Judge

One agent tries to prove each result wrong; a different agent decides. Neither can override the automatic tests.

| Role | Job | Can | Cannot |
| --- | --- | --- | --- |
| Prosecutor (new agent) | "Assume this result is wrong. Find every piece of evidence against it." | Call read-only tools: energy drift, angle over time, a second droplet render, comparison with similar coatings | Give a verdict; change inputs or results |
| Skeptic as Judge | Weighs run data, automatic test results and the Prosecutor's objections | Rule accept, reject or rerun, naming the objection that decided it | Accept any run that failed an automatic test |

- **Rule:** AI can only add doubt, never remove it.
- **Metric:** objections upheld (%) is reported, but it can't show missed errors, so the fault-injection benchmark below is the main evidence.

### Fault-injection benchmark (added Nov 18)

A controlled test set with known answers, so we can measure what each verification setup misses.

| Group | Cases | Examples |
| --- | --- | --- |
| Valid runs | 8 | Normal reference and candidate runs |
| Numerical faults | 8 | Wrong temperature, truncated equilibration, broken droplet, wrong timestep |
| Scientific faults | 8 | Wrong force-field cross-term, wrong grafting density, faulty angle extraction, mislabelled surface |

Compare (1) automatic tests only, (2) automatic tests + one AI reviewer, (3) automatic tests + Prosecutor + Judge. Report false acceptance, false rejection, detection rate, human–agent agreement, and added time and API cost. Cases are labelled before any system sees them; most are made by corrupting existing runs or short runs (about 15–20 GPU-hours).

## 2. Automatic testing (no AI)

Plain Python that runs on every run and every code change; agents cannot edit it.

| Test | What it checks | When |
| --- | --- | --- |
| Unit tests (CI) | Contact-angle script recovers synthetic droplets of known angle (60°, 90°, 120°) within about 2° | Every commit |
| Invariant checks | Energy drift under limit, temperature near 300 K, no lost atoms, surface intact | Every run |
| Known-answer (regression) tests | Frozen reference runs (CH3, CF3-capped, F8H2; water and hexadecane); build fails if their angles move more than a few degrees | Every code change |
| Locked files | `tests/`, `checks.py` and thresholds are read-only to agents; hash-checked at startup | Every orchestrator start |

The known-answer tests are what catch an agent quietly "adjusting parameters to make plots match."

## 3. Manual testing

Small but deliberate: you check a sample of everything and record it.

- [ ] **Physics gate by hand:** run and inspect the first CH3 and CF3 droplets yourself before automating anything.
- [ ] **Spot checks each round:** open 2–3 random accepted runs and 1 rejected run in OVITO. Judge it yourself \*\*before\*\* seeing the Judge's verdict, to avoid anchoring: does it look like a settled droplet, and would you accept it? Log it in `manual_review.csv`.
- [ ] **Agreement score:** compare your verdicts with the Judge's (e.g. "matched on 18 of 20 runs") and report it in the README.
- [ ] **Final sign-off:** inspect the top 3 coatings yourself before publishing.

## 4. How the layers fit

&#91;embedded content: verification pipeline · code, AI, human\]

AI handles judgment calls, code enforces the rules, and you check a sample of everything. Building this adds about 1–2 days, mostly in the pipeline week (Nov 23–26).
