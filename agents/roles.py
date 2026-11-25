"""The five agents: what each is told, the exact shape of its answer, and the rules code enforces.

Each role is one structured call (agents/llm.py). The schema fixes what an answer can contain;
the `check_*` functions enforce what a schema cannot (ids must exist, evidence must be real,
no accepting a run that failed a check). A broken rule gets one retry, then the round stops.
"""
from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field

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
    diagnosis: str = Field(description="What went wrong, citing the log line or check that shows it")


class EngineerReport(BaseModel):
    actions: list[EngineerAction]


ENGINEER = "Engineer\n" + COMMON + """

Your job: look at runs that crashed or failed an automatic check and say, for each, what went
wrong and one action. resubmit_new_seed is for failures that a fresh random seed can fix (a
crash, a droplet that broke apart). no_action is for failures that are physics (for example a
droplet that is still spreading) and must be reported as they are. flag_for_human is for
anything that suggests a setup or code problem. You cannot edit inputs, checks or thresholds."""


def check_engineer(r: EngineerReport, run_ids: list[str], resubmits_left: dict[str, int]) -> list[str]:
    out = []
    got = [a.run_id for a in r.actions]
    if sorted(got) != sorted(run_ids):
        out.append(f"give exactly one action for each of {run_ids}")
    for a in r.actions:
        if a.action == "resubmit_new_seed" and resubmits_left.get(a.run_id, 0) <= 0:
            out.append(f"{a.run_id} has no resubmissions left; choose no_action or flag_for_human")
    return out


# ---- Prosecutor -------------------------------------------------------------------------
class Objection(BaseModel):
    item_id: str
    claim: str = Field(description="What is wrong, in one sentence")
    evidence_field: str = Field(description="The exact key path in the evidence packet that shows it, e.g. checks.temperature.value")
    severity: Literal["major", "minor"]


class ProsecutorBrief(BaseModel):
    objections: list[Objection]


PROSECUTOR = "Prosecutor\n" + COMMON + """

Your job: find reasons NOT to trust each item (a finished simulation, or a claim about results).
For every problem, cite the exact key path in that item's evidence packet that shows it, using
dots for nesting (for example checks.temperature.value or system.atom_counts.F). Look for:
temperatures off 300 K, energy drift, a droplet still settling (production halves disagree), a
poor circle fit, liquid detached from the droplet, a surface that moved, a run whose atoms do not
match the surface it claims to be, numbers that do not follow from the statistics, and claims
stronger than a confidence interval allows (a CI that includes zero does not show equivalence).
Major means the item should not be used; minor means it can be used with a note. Raise nothing
for an item you cannot fault. Do not give verdicts."""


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
    deciding_evidence: str = Field(description="Key path(s) in the evidence packet that decided it")
    reason: str


class JudgeRuling(BaseModel):
    verdicts: list[Verdict]


JUDGE = "Judge\n" + COMMON + """

Your job: decide each item: accept (use it as a result), reject (never use it), or rerun (a fresh
seed is likely to give a usable run). Read the automatic check results first, then weigh each of
the Prosecutor's objections against the evidence: uphold an objection only if the cited evidence
really shows the problem. An item that failed any automatic check can never be accepted. Cite the
key path(s) that decided each verdict."""


def check_judge(r: JudgeRuling, packets: dict[str, dict]) -> list[str]:
    out = []
    got = [v.item_id for v in r.verdicts]
    if sorted(got) != sorted(packets):
        out.append(f"give exactly one verdict for each item: {sorted(packets)}")
    for v in r.verdicts:
        p = packets.get(v.item_id, {})
        if v.verdict == "accept" and p.get("checks_verdict") == "reject":
            out.append(f"{v.item_id} failed automatic checks {p.get('checks_reasons')}; it cannot be accepted")
    return out


# ---- Reporter ---------------------------------------------------------------------------
class RoundSummary(BaseModel):
    headline: str = Field(description="One sentence; numbers only from the table you were given")
    ranking: list[str] = Field(description="Accepted candidate ids, best first")
    caveats: list[str]
    rejected_count: int


REPORTER = "Reporter\n" + COMMON + """

Your job: summarise a round for the project log. Use only accepted results from the table you
are given, quote numbers exactly as given with their confidence intervals, rank by mean angle,
and say plainly when the data do not resolve a difference (95% CI including zero). Always state
how many runs were rejected."""


def check_reporter(s: RoundSummary, accepted: list[str], rejected: int) -> list[str]:
    out = []
    bad = [c for c in s.ranking if c not in accepted]
    if bad:
        out.append(f"ranking includes ids that are not accepted results: {bad}")
    if s.rejected_count != rejected:
        out.append(f"rejected_count must be {rejected}")
    return out


def packet_text(packets: dict[str, dict]) -> str:
    return "\n\n".join(f"ITEM {k}\n{json.dumps(v, indent=1, sort_keys=True, default=float)}" for k, v in packets.items())
