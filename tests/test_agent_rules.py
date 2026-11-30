"""Code-level rules that stop agents from inventing values or citing evidence that does not exist."""
import csv
import json

import pytest

from agents import live, reporting, review, roles
from agents.llm import AgentError, FakeLLM

REFS = {"f8h": [134.95, 133.66, 132.47, 136.18, 135.74], "ch3": [131.84, 129.44, 130.88, 129.17, 129.32]}
LABELS = {"live_c13_d42": "C13 at 4.2 chains/nm²", "live_c15_d30": "C15 at 3.0 chains/nm²"}


def _pk(angle, verdict="pass"):
    return {"kind": "simulation run", "checks_verdict": verdict, "checks_reasons": [] if verdict == "pass" else ["halves"],
            "checks": {"halves": {"passed": verdict == "pass", "value": 1.0, "limit": 5.0}},
            "angle": {"angle_deg": angle}}


PACKETS = {"S_live_c13_d42_s1": _pk(133.0), "S_live_c13_d42_s2": _pk(134.0), "S_live_c13_d42_s3": _pk(135.0),
           "S_live_c15_d30_s1": _pk(131.0), "S_live_c15_d30_s2": _pk(129.0, "reject"), "S_live_c15_d30_s3": _pk(130.0)}
VERDICTS = {"S_live_c13_d42_s1": "accept", "S_live_c13_d42_s2": "accept", "S_live_c13_d42_s3": "accept",
            "S_live_c15_d30_s1": "accept", "S_live_c15_d30_s2": "reject", "S_live_c15_d30_s3": "rerun"}


def facts():
    return reporting.build_facts(VERDICTS, PACKETS, REFS, LABELS)


# ---- Reporter ---------------------------------------------------------------------------
def test_facts_are_computed_from_accepted_runs_only():
    f = facts()
    assert f["ranking"] == ["live_c13_d42", "live_c15_d30"]
    assert f["facts"]["live_c13_d42.mean"]["value"] == pytest.approx(134.0)
    assert f["facts"]["live_c15_d30.summary"]["value"]["n"] == 1          # the reject and the rerun are not used
    assert f["facts"]["n_rejected"]["value"] == 2 and f["facts"]["n_rerun"]["value"] == 1
    assert f["facts"]["rejection_rate"]["text"] == "33%"
    assert "not tested" in f["facts"]["live_c15_d30.vs_f8h"]["text"]       # one seed: no comparison
    vs = f["facts"]["live_c13_d42.vs_f8h"]["value"]
    assert vs["diff"] == pytest.approx(134.0 - sum(REFS["f8h"]) / 5) and not vs["resolved"]


def test_reporter_cannot_write_its_own_numbers(tmp_path, monkeypatch):
    monkeypatch.setenv("FOREVERFREE_TEST_LOGS", str(tmp_path))
    f = facts()
    tries = []

    def answer(role, prompt, system):
        tries.append(prompt)
        return {"headline": "C13 at 4.2 reached 139.9 degrees, beating F8H2; {n_rejected} runs not accepted.", "caveats": []}
    with pytest.raises(AgentError):
        FakeLLM(answer).ask("reporter", roles.REPORTER, reporting.facts_prompt(f), roles.RoundProse,
                            check=lambda x: reporting.check_prose([x.headline, *x.caveats], f))
    assert len(tries) == 2 and "write no numbers yourself" in tries[1]


def test_reporter_placeholders_render_and_verify():
    f = facts()
    head = "Best was {live_c13_d42.summary}; versus F8H2 {live_c13_d42.vs_f8h}; {n_rejected} runs not accepted ({scope})."
    assert not reporting.check_prose([head, "{live_c15_d30.label} rests on {live_c15_d30.summary}."], f)
    assert reporting.check_prose([head, "{live_c15_d30.label} has one accepted seed."], f)   # number words (0.4.6)
    assert reporting.check_prose(["{n_rejected} runs not accepted."], f)                     # scope missing (0.4.6)
    assert reporting.check_prose(["{made_up.value} and {n_rejected}"], f)             # unknown placeholder
    assert reporting.check_prose(["{live_c13_d42.summary}"], f)                         # rejected count missing
    s = reporting.summary(head, [], f, {})
    assert "134.0°" in s["headline"] and "not resolved" in s["headline"]
    assert not reporting.verify_summary(s, f)
    s["headline"] = s["headline"].replace("134.0", "139.9")                             # tampered after rendering
    assert any("139.9" in p for p in reporting.verify_summary(s, f))
    s2 = reporting.summary(head, [], f, {})
    s2["counts"]["n_rejected"] = 0
    assert reporting.verify_summary(s2, f)


def test_live_report_uses_only_this_rounds_reviews(tmp_path):
    rv = tmp_path / "reviews.csv"
    with open(rv, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["item_id", "round", "mode", "checks", "n_objections", "n_major", "judge", "final", "reason"])
        w.writerow(["B_ch3_s1", 0, "full", "pass", 0, 0, "accept", "accept", "grid reference"])
        w.writerow(["S_live_c13_d42_s1", 3, "full", "pass", 0, 0, "reject", "reject", "first review"])
        w.writerow(["S_live_c13_d42_s1", 3, "full", "pass", 0, 0, "accept", "accept", "re-reviewed"])
    v = reporting.round_verdicts(3, rv)
    assert v == {"S_live_c13_d42_s1": "accept"}
    with pytest.raises(ValueError):
        reporting.build_facts({"S_live_x_s1": "accept"}, {}, REFS, LABELS)               # accepted but no evidence


# ---- Judge ------------------------------------------------------------------------------
JP = {"good": {"kind": "simulation run", "checks_verdict": "pass", "checks": {"energy": {"value": 0.001}}},
      "hot": {"kind": "simulation run", "checks_verdict": "reject", "checks_reasons": ["temperature"],
              "checks": {"temperature": {"value": 312.0}}},
      "nochecks": {"kind": "simulation run", "checks_verdict": "missing", "checks_reasons": ["no check results"]},
      "claim": {"kind": "claim", "checks_verdict": "n/a", "statistics": {"ci95_deg": [-1, 2]}}}


def _ruling(**over):
    base = {"good": ("accept", ["checks.energy.value"]), "hot": ("reject", ["checks.temperature.value"]),
            "nochecks": ("reject", ["checks_verdict"]), "claim": ("reject", ["statistics.ci95_deg"])}
    base.update(over)
    return roles.JudgeRuling(verdicts=[roles.Verdict(item_id=k, verdict=v, deciding_evidence=e, reason="r")
                                       for k, (v, e) in base.items()])


def test_judge_rules():
    assert not roles.check_judge(_ruling(), JP)
    assert roles.check_judge(_ruling(hot=("accept", ["checks.temperature.value"])), JP)      # failed check
    assert roles.check_judge(_ruling(nochecks=("accept", ["checks_verdict"])), JP)         # no checks at all
    assert roles.check_judge(_ruling(claim=("rerun", ["statistics.ci95_deg"])), JP)        # a claim cannot be rerun
    assert roles.check_judge(_ruling(good=("accept", ["checks.temperature.value"])), JP)   # path not in its packet
    assert roles.check_judge(_ruling(good=("accept", [])), JP)                             # no evidence cited


def test_judge_accept_of_failed_run_never_reaches_the_record(tmp_path, monkeypatch):
    monkeypatch.setenv("FOREVERFREE_TEST_LOGS", str(tmp_path))

    def answer(role, prompt, system):
        if role == "Prosecutor":
            return {"objections": []}
        return _ruling(hot=("accept", ["checks.temperature.value"])).model_dump()   # breaks the rule every time
    with pytest.raises(AgentError):
        review.review(JP, "full", FakeLLM(answer))


def test_review_prompts_do_not_disclose_reference_values_or_fault_types():
    for prompt in (roles.PROSECUTOR, roles.JUDGE):
        for leak in ("130.1", "134.6", "15 deg", "includes zero", "atoms do not match", "temperature"):
            assert leak not in prompt, (leak, prompt[:40])


def test_heldout_packets_carry_no_answer_key():
    from agents import faults
    path, key, _ = faults.SETS["heldout"]
    if not path.exists():
        pytest.skip("held-out set not built")
    text = path.read_text()
    for word in ("injected", "control", "fault", "expected_catcher", "B_"):
        assert word not in text


# ---- Engineer ---------------------------------------------------------------------------
EP = {"S_alk_c06_d35_s1": {"kind": "simulation run", "checks_verdict": "reject", "checks_reasons": ["halves"],
                           "checks": {"halves": {"value": 5.4, "limit": 5.0}},
                           "log_tail": ["Step Temp PotEng", "ERROR: Lost atoms: original 21000 current 20998"]}}


def _eng(action="resubmit_new_seed", lines=(), fields=()):
    return roles.EngineerReport(actions=[roles.EngineerAction(run_id="S_alk_c06_d35_s1", action=action, diagnosis="d",
                                                              log_lines=list(lines), evidence_fields=list(fields))])


def test_engineer_citations_must_exist():
    left = {"S_alk_c06_d35_s1": 1}
    assert not roles.check_engineer(_eng(lines=["ERROR: Lost atoms: original 21000 current 20998"]), EP, left)
    assert not roles.check_engineer(_eng(fields=["checks.halves.value"]), EP, left)
    assert roles.check_engineer(_eng(lines=["ERROR: Out of range atoms - cannot compute PPPM"]), EP, left)   # not in the log
    assert roles.check_engineer(_eng(fields=["checks.temperature.value"]), EP, left)                       # not in the packet
    assert roles.check_engineer(_eng(), EP, left)                                                          # nothing cited


def test_engineer_resubmission_limit():
    assert roles.check_engineer(_eng(fields=["checks.halves.value"]), EP, {"S_alk_c06_d35_s1": 0})
    assert not roles.check_engineer(_eng("no_action", fields=["checks.halves.value"]), EP, {"S_alk_c06_d35_s1": 0})
    assert live.resubmits_left("S_alk_c06_d35_s1", set()) == 1
    assert live.resubmits_left("S_alk_c06_d35_s1", {"S_alk_c06_d35_s101"}) == 0      # replacement already built
    assert live.resubmits_left("S_alk_c06_d35_s101", set()) == 0                     # a replacement is never replaced
    assert live.resubmits_left("gate_ch3", set()) == 0                               # not a seeded screening run


def test_engineer_command_saves_actions_and_model(tmp_path, monkeypatch):
    monkeypatch.setenv("FOREVERFREE_TEST_LOGS", str(tmp_path))
    monkeypatch.setattr(live, "ROOT", tmp_path)
    packets = {k: {**v, "resubmits_left": 0} for k, v in EP.items()}

    def answer(role, prompt, system):
        return _eng("flag_for_human", lines=["ERROR: Lost atoms: original 21000 current 20998"]).model_dump()
    out = live.engineer(packets, FakeLLM(answer))
    saved = json.loads((tmp_path / "results" / "engineer_actions.json").read_text())
    assert saved["actions"][0]["action"] == "flag_for_human" and saved["resubmits_left"] == {"S_alk_c06_d35_s1": 0}
    assert "agent_code_sha" in out["meta"] and "fallback_used" in out["meta"]


def test_engineer_tag_keeps_earlier_triage(tmp_path, monkeypatch):
    monkeypatch.setenv("FOREVERFREE_TEST_LOGS", str(tmp_path))
    monkeypatch.setattr(live, "ROOT", tmp_path)
    packets = {k: {**v, "resubmits_left": 0} for k, v in EP.items()}
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "engineer_actions.json").write_text("{}")          # an earlier round's triage

    def answer(role, prompt, system):
        return _eng("flag_for_human", lines=["ERROR: Lost atoms: original 21000 current 20998"]).model_dump()
    live.engineer(packets, FakeLLM(answer), tag="r9")
    assert (tmp_path / "results" / "engineer_actions.json").read_text() == "{}"     # untouched
    assert json.loads((tmp_path / "results" / "engineer_actions_r9.json").read_text())["actions"]
    with pytest.raises(SystemExit):                                               # no tag, file exists, real LLM
        live.engineer(packets)
