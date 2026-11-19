# Project documents

## Which document controls what

| Document | Controls | Wins over |
| --- | --- | --- |
| [`../PROTOCOL.md`](../PROTOCOL.md) | Frozen scientific parameters and acceptance criteria (references, mW and hexadecane validation, run settings, angle method) | Everything below, for those items |
| [research-plan.md](research-plan.md) | Execution: stages, gates, milestones, budget, risks | testing-verification.md and requirements.md |
| [testing-verification.md](testing-verification.md) | How results are checked (automatic tests, Prosecutor/Judge, fault injection, manual review) | requirements.md |
| [requirements.md](requirements.md) | Original requirements (Nov 4) | Nothing: superseded wherever it conflicts with the documents above |
| [repo-presentation-guide.md](repo-presentation-guide.md) | Course rules, README structure, the 1-minute talk | — |

## Known conflicts, resolved

- **Fluorinated reference.** research-plan.md (section 3, P0) calls CF3-capped "the fluorinated surface reference". PROTOCOL.md sets **F8H2** as the reference for all comparisons; CF3-capped is kept as a separate reported control.
- **mW threshold.** research-plan.md drafts "Spearman ≥ 0.8 and mean error ≤ 5°". PROTOCOL.md freezes Spearman ≥ 0.8, mean error ≤ 3°, and ordering preserved, on held-out set H1–H4.
- **PTFE is out of current scope.** requirements.md still lists it in G6, V2, the candidate catalogue (PTFE slab) and D4 (PDMS vs PTFE GIF). These are **deferred, not to be implemented** unless time remains after Stage D. V2's role is covered by F8H2 vs CH3; D4 becomes the CH3 vs F8H2 hero animation.
- **Candidate count, agents, baseline, scaling:** research-plan.md values apply (15–20 candidates, 5 agents incl. Prosecutor, Bayesian-optimization baseline, throughput at 1 and 4 jobs only).
