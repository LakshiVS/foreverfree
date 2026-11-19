# ForeverFree — Repo, README and Presentation Guide

Nov 18, 2026 · @Lakshi VS

The GitHub repository is the presentation: no slides, no separate images. Everything the class and Prof. Nakano see lives in the repo and its README.

## 1. Course rules

From Prof. Nakano's announcement and in-class guidance (Nov 18):

- **Presentation:** about one minute, informal, high-level: the problem, the methods, the expected direction of results.
- **Show only the GitHub repository**, in its "very preliminary" state. No slides, no separate images or decks.
- **Videos and animations** must be embedded in the repo (README), not shown from elsewhere.
- **Signup table:** add (1) the names of all team members (one presentation per team) and (2) the GitHub repository URL. Slots: Mon Nov 30 or Wed Dec 2. [Signup sheet](https://docs.google.com/document/d/1dPQkK9voB9B9M96isIUyM7Gq1Y59AnJa/edit?usp=drive_link&ouid=107538612611145416801&rtpof=true&sd=true).
- **Private repo:** give Prof. Nakano access, or email him for access.
- **Research framing:** goal-oriented and guided by a question, not a predicted answer. A negative result is as valid as a positive one.
- **Final deadline:** repository due Fri Dec 11.

### To do now

- [ ] Create the repo (e.g. `foreverfree`) with a first commit and a README stub
- [ ] Make it public, or add Prof. Nakano as a collaborator
- [ ] Sign up for the Wed Dec 2 slot with your name and repo URL
- [ ] Commit steadily from now to Dec 11

## 2. README structure

The README follows Prof. Nakano's Problem → Finding → So what format and carries every visual inline.

| Section | Contents | Ready by |
| --- | --- | --- |
| Title + hero animation | Droplet settling on a hydrocarbon vs fluorinated surface (GIF or embedded MP4) | Dec 2 (first version) |
| Abstract | Problem (PFAS bans, need for alternatives), question, approach, finding, so what | Dec 2 draft, final Dec 9 |
| Research questions | (1) Can PFAS-free surfaces match fluorinated ones for water and oil in simulation? (2) Can an adversarial agent team run this screening reliably? | Dec 2 |
| Approach | Workflow diagram, agent roles, verification layers, simulation protocol summary | Dec 2 |
| Status | Honest progress note: what's done, what's next | Updated weekly |
| Results | Ranking with 95% CIs, water vs oil scatter, comparison with experiment, verification funnel, agents vs baselines | Dec 9 |
| Visualizations | Droplet gallery, interfacial density profiles, settling animation | Dec 9 |
| Limitations | Flat model surfaces, static angles, force-field limits, no toxicity or durability | Dec 9 |
| Reproduce it | Environment, CARC commands, one-command rerun, data and code licences | Dec 9 |
| References | Literature and prior work (incl. agentic MD paper) | Dec 9 |

**Embedding animations:** commit GIFs under `docs/media/` and reference them with relative paths; keep each under about 10 MB. For MP4, drag the file into the README editor on GitHub so it's hosted with the repo.

### Visual story, in README order

1. **Hero:** "Can we replace fluorinated surfaces?" CH3 vs fluorinated droplet movie, side by side.
2. **The science:** water vs hexadecane on the same surfaces, identical camera and scale.
3. **Measurement:** animated droplet profile with fitted circle and angle, plus its uncertainty.
4. **AI methodology:** workflow diagram and one real Prosecutor/Judge case, including a rejected run.
5. **Results:** water vs oil scatter with confidence intervals and rankings (interactive if time).
6. **Explore:** optional 3D viewer link (ask Prof. Nakano whether a GitHub Pages link is acceptable; embedded MP4s are always safe).

For the class talk, prioritize items 1, 2 and 3 plus the workflow diagram: show scientific substance, not an elaborate interface.

## 3. The 1-minute talk (Wed Dec 2)

Scroll the README top to bottom while saying three things, about 20 seconds each.

1. **Problem** (on the hero animation): "PFAS make rain gear repel water and oil, and they're being banned. Can PFAS-free coatings match them? I'm testing that with molecular dynamics."
2. **Method** (on the workflow diagram): "An AI agent team plans and runs simulations on CARC GPUs, and a Prosecutor and Judge agent check every result before it counts."
3. **Where it stands** (on the status section): "Reference surfaces are validated with error bars; next is screening 15–20 coatings for water and oil."

### Checklist before Dec 2

- [ ] Hero animation embedded and playing on GitHub
- [ ] Abstract and research questions written
- [ ] Workflow diagram in the README
- [ ] Reference-surface results with error bars
- [ ] Status section current
- [ ] Rehearsed once with a timer (under 70 seconds)
