"""Agents without the API: schemas, code-level rules, retries, benchmark scoring, review set-ups."""
import json

import pytest

from agents import benchmark, review, roles
from agents.llm import AgentError, FakeLLM

LAND = {f"alk_c{n:02d}_d{d}": {"chain_length": str(n), "grafting_density_per_nm2": str(d / 10), "role": "candidate",
                                "screen_mean": 120 + n * 0.5 + d * 0.1, "n_screen": 3, "se": 0.8}
        for n in (6, 8, 10, 12, 14, 16, 18) for d in (25, 35, 46) if (n, d) != (12, 46)}


def test_scientist_rule_violation_gets_one_retry_then_stops(tmp_path, monkeypatch):
    monkeypatch.setenv("FOREVERFREE_TEST_LOGS", str(tmp_path))
    calls = []

    def answer(role, prompt, system):
        calls.append(prompt)
        return {"hypothesis": "h", "picks": [{"candidate_id": "nope", "reason": "r"}]}
    llm = FakeLLM(answer)
    with pytest.raises(AgentError):
        llm.ask("scientist", roles.SCIENTIST, "pick", roles.ScientistPlan,
                check=lambda p: roles.check_scientist(p, list(LAND), 5))
    assert len(calls) == 2 and "cannot be used" in calls[1]


def test_benchmark_scores_agent_and_random_on_equal_budget(tmp_path, monkeypatch):
    monkeypatch.setenv("FOREVERFREE_TEST_LOGS", str(tmp_path))

    def answer(role, prompt, system):  # a "chemist" that prefers long, dense chains
        avail = [l.split(":")[0] for l in prompt.split("AVAILABLE CANDIDATES\n")[1].split("\n\n")[0].splitlines()]
        avail.sort(key=lambda c: (int(c[5:7]), int(c[-2:])), reverse=True)
        return {"hypothesis": "longer, denser chains are more ordered", "picks":
                [{"candidate_id": c, "reason": "ordered"} for c in avail[:5]]}
    rep = benchmark.agent_replay(LAND, FakeLLM(answer))
    assert len(rep["picks"]) == 10 and len(set(rep["picks"])) == 10
    assert rep["regret"] == 0 and rep["top3_hit"]
    rand = benchmark.random_replays(LAND, 200)
    assert all(len(r["picks"]) == 10 for r in rand)
    assert 0 <= benchmark.percentile(rep["best_found"], [r["best_found"] for r in rand]) <= 1


PACKETS = {
    "good": {"kind": "simulation run", "checks_verdict": "pass", "checks_reasons": [],
             "checks": {"temperature": {"passed": True, "value": 300.2, "limit": 5}}},
    "hot": {"kind": "simulation run", "checks_verdict": "reject", "checks_reasons": ["temperature"],
            "checks": {"temperature": {"passed": False, "value": 312.0, "limit": 5}}},
    "claim": {"kind": "claim", "checks_verdict": "n/a", "claim_text": "A and B are equivalent",
              "statistics": {"diff_ci95": [-0.7, 4.5]}},
}


def test_prosecutor_must_cite_real_evidence():
    bad = roles.ProsecutorBrief(objections=[roles.Objection(item_id="good", claim="x",
                                                             evidence_field="checks.energy.value", severity="major")])
    assert roles.check_prosecutor(bad, PACKETS)
    ok = roles.ProsecutorBrief(objections=[roles.Objection(item_id="claim", claim="CI includes zero",
                                                            evidence_field="statistics.diff_ci95", severity="major")])
    assert not roles.check_prosecutor(ok, PACKETS)


def test_three_setups_and_judge_cannot_pass_a_failed_check(tmp_path, monkeypatch):
    monkeypatch.setenv("FOREVERFREE_TEST_LOGS", str(tmp_path))
    judge_tries = []

    def answer(role, prompt, system):
        if role == "Prosecutor":
            return {"objections": [{"item_id": "claim", "claim": "CI includes zero, so not equivalent",
                                    "evidence_field": "statistics.diff_ci95", "severity": "major"}]}
        judge_tries.append(prompt)
        verdict_hot = "accept" if len(judge_tries) == 1 else "reject"   # first answer breaks the rule
        return {"verdicts": [{"item_id": "good", "verdict": "accept", "deciding_evidence": ["checks"], "reason": "clean"},
                             {"item_id": "hot", "verdict": verdict_hot, "deciding_evidence": ["checks.temperature.value"], "reason": "t"},
                             {"item_id": "claim", "verdict": "reject", "deciding_evidence": ["statistics.diff_ci95"], "reason": "overclaim"}]}
    assert {k: v["final"] for k, v in review.review(PACKETS, "checks").items()} == {"good": "accept", "hot": "reject", "claim": "accept"}
    pro = review.review(PACKETS, "prosecutor", FakeLLM(answer))
    assert pro["claim"]["final"] == "reject" and pro["good"]["final"] == "accept"
    full = review.review(PACKETS, "full", FakeLLM(answer, session="t2"))
    assert len(judge_tries) == 2 and "cannot be accepted" in judge_tries[1]
    assert {k: v["final"] for k, v in full.items()} == {"good": "accept", "hot": "reject", "claim": "reject"}


def test_live_proposals_must_be_off_grid_and_in_range():
    p = roles.ScientistProposals(hypothesis="h", proposals=[
        roles.Proposal(chain_length=12, grafting_density_per_nm2=4.6, reason="on grid"),
        roles.Proposal(chain_length=20, grafting_density_per_nm2=4.0, reason="too long")])
    problems = roles.check_proposals(p, 2)
    assert any("already on the grid" in x for x in problems) and any("outside 6-18" in x for x in problems)
    ok = roles.ScientistProposals(hypothesis="h", proposals=[
        roles.Proposal(chain_length=13, grafting_density_per_nm2=4.2, reason="r")])
    assert not roles.check_proposals(ok, 1)
