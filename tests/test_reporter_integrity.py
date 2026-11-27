"""PROTOCOL 0.4.6, 9.5(a): the evidence-to-report pipeline rejects every mutated summary.

Two gates: `check_prose` on what the Reporter writes (placeholders only, no numbers in digits or
words, scope and not-accepted count stated) and `verify_summary` on the saved summary (the text is
exactly the rendered template, counts, ranking and table equal the computed ones). Each mutation
below must be caught; the unmodified prose and summary must pass.
"""
import copy

import pytest

from agents import reporting

REFS = {"f8h": [134.95, 133.66, 132.47, 136.18, 135.74], "ch3": [131.84, 129.44, 130.88, 129.17, 129.32]}


def packet(angle, verdict="pass"):
    return {"checks_verdict": verdict, "angle": {"angle_deg": angle}}


PACKETS = {
    "S_alk_c14_d35_s1": packet(136.31), "S_alk_c14_d35_s2": packet(132.11), "S_alk_c14_d35_s3": packet(133.98),
    "S_alk_c08_d46_s1": packet(129.94), "S_alk_c08_d46_s2": packet(130.81), "S_alk_c08_d46_s3": packet(129.10),
    "S_alk_c16_d25_s2": packet(131.2), "S_alk_c16_d25_s3": packet(130.5, "reject"),
    "S_alk_c06_d25_s1": {"checks_verdict": "missing", "angle": {}},
}
VERDICTS = {k: "accept" for k in PACKETS}
VERDICTS.update({"S_alk_c16_d25_s3": "rerun", "S_alk_c06_d25_s1": "reject", "S_alk_c08_d46_s3": "reject"})
LABELS = {"alk_c14_d35": "C14 at 3.5 chains/nm²", "alk_c08_d46": "C8 at 4.6 chains/nm²", "alk_c16_d25": "C16 at 2.5 chains/nm²"}
HEAD = "Top by mean is {best.summary}; against F8H2 it is {alk_c14_d35.vs_f8h}. This is a {scope}."
CAVEATS = ["{n_rejected} runs were not accepted: {n_crashed} crashed, {n_failed_checks} failed checks and "
           "{n_review_rejected} were rejected by review.",
           "{alk_c16_d25.label} rests on {alk_c16_d25.summary}, so it is {alk_c16_d25.vs_f8h}."]


@pytest.fixture
def f():
    return reporting.build_facts(VERDICTS, PACKETS, REFS, LABELS, scope="screening")


def test_facts_split_counts_and_scope(f):
    F = f["facts"]
    assert F["n_rejected"]["value"] == 3 and F["n_crashed"]["value"] == 1
    assert F["n_failed_checks"]["value"] == 1 and F["n_review_rejected"]["value"] == 1
    assert "exploratory" in F["scope"]["text"]
    assert "not tested" in F["alk_c16_d25.vs_f8h"]["text"]
    assert "uncorrected" in F["alk_c08_d46.vs_f8h"]["text"]          # resolved, but labelled exploratory


def test_confirmatory_scope_uses_holm():
    f = reporting.build_facts(VERDICTS, PACKETS, REFS, LABELS, scope="confirmatory")
    w = f["facts"]["alk_c08_d46.vs_f8h"]["value"]
    assert w["p_holm"] >= w["p"] and "Holm" in f["facts"]["alk_c08_d46.vs_f8h"]["text"]


def test_unmodified_prose_and_summary_pass(f):
    assert reporting.check_prose([HEAD, *CAVEATS], f) == []
    s = reporting.summary(HEAD, CAVEATS, f, {})
    assert reporting.verify_summary(s, f) == []


PROSE_MUTATIONS = [
    ("digit number", HEAD.replace("{best.summary}", "{best.summary} at 136.3 degrees")),
    ("integer count", CAVEATS[0].replace("{n_rejected}", "3")),
    ("percentage", HEAD + " About 33% were rejected."),
    ("negative number", HEAD.replace("{alk_c14_d35.vs_f8h}", "-1.2 degrees")),
    ("ci written out", HEAD + " The CI runs from 131.8 to 137.1."),
    ("number word three", HEAD + " It used three seeds."),
    ("number word twenty", HEAD + " Twenty runs were planned."),
    ("number word half", HEAD + " Half the runs crashed."),
    ("ordinal first", HEAD + " It ranked first."),
    ("percent word", HEAD + " Thirty percent failed."),
    ("unknown placeholder", HEAD.replace("{best.summary}", "{best.median}")),
    ("candidate not in round", HEAD.replace("{alk_c14_d35.vs_f8h}", "{alk_c12_d35.vs_f8h}")),
    ("misspelt id", HEAD.replace("{alk_c14_d35.vs_f8h}", "{alk_c14_d3.vs_f8h}")),
    ("made-up reference", HEAD.replace("{alk_c14_d35.vs_f8h}", "{alk_c14_d35.vs_ptfe}")),
    ("made-up count", CAVEATS[0].replace("{n_crashed}", "{n_timeouts}")),
    ("no scope", HEAD.replace(" This is a {scope}.", "")),
    ("no rejected count", None),
]


@pytest.mark.parametrize("name,text", PROSE_MUTATIONS, ids=[m[0] for m in PROSE_MUTATIONS])
def test_prose_mutation_is_rejected(f, name, text):
    texts = [HEAD, CAVEATS[1]] if text is None else ([text, *CAVEATS] if text.startswith("Top") or text.startswith("Top by") else [HEAD, text, CAVEATS[1]])
    if name == "no scope":
        texts = [text, *CAVEATS]
    assert reporting.check_prose(texts, f), name


def _swap_ci(t):
    import re
    return re.sub(r"95% CI (\S+) to (\S+?)([);])", lambda m: f"95% CI {m.group(2)} to {m.group(1)}{m.group(3)}", t, count=1)


SUMMARY_MUTATIONS = [
    ("altered mean", lambda s: s.update(headline=s["headline"].replace("134.1", "135.1"))),
    ("swapped CI ends", lambda s: s.update(headline=_swap_ci(s["headline"]))),
    ("number moved between places", lambda s: s.update(caveats=[s["caveats"][0].replace("1 crashed", "1 failed checks", 1), s["caveats"][1]])),
    ("word changed", lambda s: s.update(headline=s["headline"].replace("not resolved", "resolved"))),
    ("caveat dropped", lambda s: s.update(caveats=s["caveats"][:1])),
    ("caveat edited", lambda s: s.update(caveats=[s["caveats"][0] + " All other runs were fine.", s["caveats"][1]])),
    ("n_rejected count", lambda s: s["counts"].update(n_rejected=2)),
    ("n_crashed count", lambda s: s["counts"].update(n_crashed=0)),
    ("n_failed_checks count", lambda s: s["counts"].update(n_failed_checks=0)),
    ("n_review_rejected count", lambda s: s["counts"].update(n_review_rejected=0)),
    ("n_accepted count", lambda s: s["counts"].update(n_accepted=9)),
    ("ranking reordered", lambda s: s.update(ranking=list(reversed(s["ranking"])))),
    ("table row altered", lambda s: s.update(table=[s["table"][0].replace("n=3", "n=5")] + s["table"][1:])),
    ("table row dropped", lambda s: s.update(table=s["table"][1:])),
    ("headline replaced", lambda s: s.update(headline="Every candidate beat F8H2.")),
]


@pytest.mark.parametrize("name,mut", SUMMARY_MUTATIONS, ids=[m[0] for m in SUMMARY_MUTATIONS])
def test_summary_mutation_is_rejected(f, name, mut):
    s = reporting.summary(HEAD, CAVEATS, f, {})
    before = copy.deepcopy(s)
    mut(s)
    assert s != before, f"mutation {name} changed nothing"
    assert reporting.verify_summary(s, f), name


def test_at_least_thirty_mutations():
    assert len(PROSE_MUTATIONS) + len(SUMMARY_MUTATIONS) >= 30
