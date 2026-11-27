"""The five agents: what each is told, the exact shape of its answer, and the rules code enforces.

Each role is one structured call (agents/llm.py). The schema fixes what an answer can contain;
the `check_*` functions enforce what a schema cannot (ids must exist, evidence must be real,
no accepting a run that failed a check). A broken rule gets one retry, then the round stops.
"""
from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field

PROMPT_VERSION = "3"   # 1: fault study of Nov 25 (fd04201); 2: neutral review prompts, Python-only numbers;
                      # 3: Reporter states scope and split counts, no number words (PROTOCOL 0.4.6); other roles unchanged
GRID_LENGTHS = {6, 8, 10, 12, 14, 16, 18}
GRID_DENSITIES = {2.5, 3.5, 4.6}

COMMON = """You are part of ForeverFree, a computational study of PFAS-free water-repellent coatings.
All-atom molecular dynamics (LAMMPS, L-OPLS hydrocarbons, SPC/E water, 300 K) places a cylindrical
water droplet on a self-assembled monolayer and measures the contact angle; a higher angle means
the surface repels water more. The fluorinated comparator F8H2 (CF3(CF2)7(CH2)2-, 3.5 chains/nm2)
measured 134.6 deg (95% CI 132.7-136.5, 5 seeds); the CH3-terminated C12 alkyl monolayer at
4.6 chains/nm2 measured 130.1 deg (128.7-131.6). Simulated angles run about 15 deg above
experiment, so only differences between surfaces are meaningful. You return a decision in the
required JSON format; Python carries it out. You never run anything yourself."""


# Prosecutor and Judge get the study description only: no reference values, no list of known
# failure types. They must work from each item's own evidence, and a fault study then measures
# that, not whether the prompt named the planted faults (version 1 did; see docs/agents.md).
REVIEW_COMMON = """You are part of ForeverFree, a computational study of PFAS-free water-repellent coatings.
All-atom molecular dynamics (LAMMPS, L-OPLS hydrocarbons, SPC/E water, 300 K) places a cylindrical
liquid droplet on a self-assembled monolayer and measures the contact angle; a higher angle means
the surface repels the liquid more. Results are compared between surfaces, and between simulation
and experiment, using means over independent seeds with 95% confidence intervals. You return a
decision in the required JSON format; Python carries it out. You never run anything yourself."""


# ---- Scientist --------------------------------------------------------------------------
class Pick(BaseModel):
    candidate_id: str
    reason: str = Field(description="One sentence: the physical reason this pick is informative or promising")


class ScientistPlan(BaseModel):
    hypothesis: str = Field(description="What you currently believe about chain length and packing, in one or two sentences")
    picks: list[Pick]


SCIENTIST = "Scientist\n" + COMMON + """

Your job: choose which PFAS-free coatings to simulate next, from a fixed catalogue of
CH3-terminated alkyl monolayers that differ in chain length (carbons) and packing density
(chains per nm2). Each simulation costs about 3 GPU-hours, and the budget is fixed, so choose
candidates that are most likely to give the highest water contact angle, while learning enough
about the trends to find it. Use what you know about monolayer physics (chain order, packing,
exposure of CH2 versus CH3 groups) and the results you have seen so far. Pick only ids from the
list of available candidates, exactly the number asked for, each at most once."""


def check_scientist(plan: ScientistPlan, available: list[str], k: int) -> list[str]:
    ids = [p.candidate_id for p in plan.picks]
    out = []
    if len(ids) != k:
        out.append(f"pick exactly {k} candidates (you picked {len(ids)})")
    bad = [i for i in ids if i not in available]
    if bad:
        out.append(f"not in the available list: {bad}")
    if len(set(ids)) != len(ids):
        out.append("each candidate at most once")
    return out


class Proposal(BaseModel):
    chain_length: int = Field(description="Total carbons per chain, 6 to 18")
    grafting_density_per_nm2: float = Field(description="Chains per nm2, 2.0 to 5.0")
    reason: str


class ScientistProposals(BaseModel):
    hypothesis: str
    proposals: list[Proposal]


SCIENTIST_LIVE = SCIENTIST + """

Live round: the full grid has been measured. Propose new CH3-terminated alkyl monolayers that
are NOT on the grid (grid chain lengths 6, 8, 10, 12, 14, 16, 18 carbons; grid densities 2.5,
3.5, 4.6 chains/nm2), chosen to test your hypothesis or to beat the best grid result."""


def check_proposals(p: ScientistProposals, k: int) -> list[str]:
    out = []
    if len(p.proposals) != k:
        out.append(f"propose exactly {k} configurations")
    seen = set()
    for q in p.proposals:
        key = (q.chain_length, round(q.grafting_density_per_nm2, 2))
        if not 6 <= q.chain_length <= 18:
            out.append(f"chain length {q.chain_length} outside 6-18")
        if not 2.0 <= q.grafting_density_per_nm2 <= 5.0:
            out.append(f"density {q.grafting_density_per_nm2} outside 2.0-5.0")
        if q.chain_length in GRID_LENGTHS and round(q.grafting_density_per_nm2, 1) in GRID_DENSITIES:
            out.append(f"C{q.chain_length} at {q.grafting_density_per_nm2}/nm2 is already on the grid")
        if key in seen:
            out.append(f"duplicate proposal {key}")
        seen.add(key)
    return out


# ---- Engineer ---------------------------------------------------------------------------
class EngineerAction(BaseModel):
    run_id: str
    action: Literal["resubmit_new_seed", "no_action", "flag_for_human"]
    diagnosis: str = Field(description="What went wrong, in one or two sentences")
    log_lines: list[str] = Field(description="Lines copied exactly from this run's log_tail that show it (may be empty if a check shows it)")
    evidence_fields: list[str] = Field(description="Key paths in this run's packet that show it, e.g. checks.halves.value")


class EngineerReport(BaseModel):
    actions: list[EngineerAction]


ENGINEER = "Engineer\n" + COMMON + """

Your job: look at runs that crashed or failed an automatic check and say, for each, what went
wrong and one action. resubmit_new_seed is for failures that a fresh random seed can fix (a
crash, a droplet that broke apart). no_action is for failures that are physics (for example a
droplet that is still spreading) and must be reported as they are. flag_for_human is for
anything that suggests a setup or code problem. You cannot edit inputs, checks or thresholds.
Support every diagnosis with at least one line copied exactly from that run's log_tail or one key
path in its packet; code rejects quotes that are not in the log and paths that do not exist."""


def check_engineer(r: EngineerReport, packets: dict[str, dict], resubmits_left: dict[str, int]) -> list[str]:
    out = []
    got = [a.run_id for a in r.actions]
    if sorted(got) != sorted(packets):
        out.append(f"give exactly one action for each of {sorted(packets)}")
    for a in r.actions:
        p = packets.get(a.run_id)
        if p is None:
            continue
        if a.action == "resubmit_new_seed" and resubmits_left.get(a.run_id, 0) <= 0:
            out.append(f"{a.run_id} has no resubmissions left; choose no_action or flag_for_human")
        tail = [l.strip() for l in p.get("log_tail", [])]
        for q in a.log_lines:
            if not q.strip() or not any(q.strip() in l for l in tail):
                out.append(f"{a.run_id}: {q!r} is not a line in its log_tail")
        for f in a.evidence_fields:
            if not _has_path(p, f):
                out.append(f"{a.run_id}: '{f}' is not a key path in its packet")
        if not a.log_lines and not a.evidence_fields:
            out.append(f"{a.run_id}: cite at least one log line or packet key path")
    return out


# ---- Prosecutor -------------------------------------------------------------------------
class Objection(BaseModel):
    item_id: str
    claim: str = Field(description="What is wrong, in one sentence")
    evidence_field: str = Field(description="The exact key path in the evidence packet that shows it, e.g. checks.temperature.value")
    severity: Literal["major", "minor"]


class ProsecutorBrief(BaseModel):
    objections: list[Objection]


PROSECUTOR = "Prosecutor\n" + REVIEW_COMMON + """

Your job: find reasons NOT to trust each item (a finished simulation, or a written claim about
results). Judge each item only on its own evidence packet: whether its values are within their
limits, whether its parts are consistent with each other and with what the item says it is, and,
for a claim, whether the wording follows from the numbers given with it. For every problem, cite
the exact key path in that item's packet that shows it, using dots for nesting (for example
checks.energy.value). Major means the item should not be used; minor means it can be used with a
note. Raise nothing for an item you cannot fault. Do not give verdicts."""


def _has_path(packet: dict, path: str) -> bool:
    cur = packet
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False
    return True


def check_prosecutor(b: ProsecutorBrief, packets: dict[str, dict]) -> list[str]:
    out = []
    for o in b.objections:
        if o.item_id not in packets:
            out.append(f"unknown item {o.item_id}")
        elif not _has_path(packets[o.item_id], o.evidence_field):
            out.append(f"{o.item_id}: '{o.evidence_field}' is not a key path in its evidence packet")
    return out


# ---- Judge ------------------------------------------------------------------------------
class Verdict(BaseModel):
    item_id: str
    verdict: Literal["accept", "reject", "rerun"]
    deciding_evidence: list[str] = Field(description="Key path(s) in this item's evidence packet that decided it")
    reason: str


class JudgeRuling(BaseModel):
    verdicts: list[Verdict]


JUDGE = "Judge\n" + REVIEW_COMMON + """

Your job: decide each item: accept (use it as a result), reject (never use it), or rerun (a fresh
seed is likely to give a usable run). Read the automatic check results first, then weigh each of
the Prosecutor's objections against the evidence: uphold an objection only if the cited evidence
really shows the problem. An item that failed or is missing automatic checks can never be accepted,
and only a simulation run can be rerun (a claim is accepted or rejected). Cite the key path(s) in
that item's packet that decided each verdict; code rejects paths that do not exist."""


def check_judge(r: JudgeRuling, packets: dict[str, dict]) -> list[str]:
    out = []
    got = [v.item_id for v in r.verdicts]
    if sorted(got) != sorted(packets):
        out.append(f"give exactly one verdict for each item: {sorted(packets)}")
    for v in r.verdicts:
        p = packets.get(v.item_id)
        if p is None:
            continue
        if v.verdict == "accept" and p.get("checks_verdict") not in ("pass", "n/a"):
            out.append(f"{v.item_id} has automatic checks '{p.get('checks_verdict')}' {p.get('checks_reasons')}; it cannot be accepted")
        if v.verdict == "rerun" and p.get("kind") == "claim":
            out.append(f"{v.item_id} is a claim; it cannot be rerun")
        if not v.deciding_evidence:
            out.append(f"{v.item_id}: cite at least one key path")
        for f in v.deciding_evidence:
            if not _has_path(p, f):
                out.append(f"{v.item_id}: '{f}' is not a key path in its evidence packet")
    return out


# ---- Reporter ---------------------------------------------------------------------------
# Every number is computed in agents/reporting.py. The Reporter writes prose with placeholders
# ({n_rejected}, {<candidate>.summary}, ...); code rejects any digit it writes itself.
class RoundProse(BaseModel):
    headline: str = Field(description="One sentence; every number as a {placeholder} from the facts")
    caveats: list[str] = Field(description="Short sentences; every number as a {placeholder}")


REPORTER = "Reporter\n" + REVIEW_COMMON + """

Your job: summarise a round for the project log from the FACTS you are given. You never write a
number yourself: wherever a value is needed, write its placeholder exactly as listed, for example
{n_rejected} or {live_c13_d42.summary}; Python substitutes the value. Code rejects any digit
outside a placeholder, and any placeholder that is not listed. The ranking and the comparison
table are produced by code; your headline should name the best candidate with its .summary
placeholder and its comparison with the fluorinated reference (.vs_f8h). Say plainly when a
comparison is "not resolved"; never call an unresolved difference better, worse or equivalent.
Always state how many runs were not accepted with {n_rejected} (this count includes reruns), and
where the facts separate them, say how many crashed ({n_crashed}), failed automatic checks
({n_failed_checks}) and were rejected or sent for rerun by review ({n_review_rejected}); do not
merge these into one word. State the round's scope with {scope}: a screening or exploratory
round is not a pre-registered test. Report unfavourable results as plainly as favourable ones.
Write no numbers in words either (no "three", "half", "first"): use placeholders."""


def packet_text(packets: dict[str, dict]) -> str:
    return "\n\n".join(f"ITEM {k}\n{json.dumps(v, indent=1, sort_keys=True, default=float)}" for k, v in packets.items())
