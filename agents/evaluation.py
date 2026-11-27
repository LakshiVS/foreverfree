"""Agent evaluation package (PROTOCOL 0.4.6, section 9): sets, scoring and metrics, all in code.

Every set here is built by code from real run packets and real results, written with an answer
key, hashed and committed before any agent sees it. Scoring reads the saved agent answers and
computes every metric; nothing is judged by hand (PROTOCOL 9.6).

  python -m agents.evaluation build faults|engineer|reporter     # write a frozen set (no API)
  python -m agents.evaluation score faults --repeats 3            # 9.2: four set-ups (API)
  python -m agents.evaluation score engineer --repeats 3          # 9.4 (API)
  python -m agents.evaluation score reporter --repeats 3          # 9.5 (API)
  python -m agents.evaluation score scientist --replays 10        # 9.3 (API)
  python -m agents.evaluation metrics faults|engineer|reporter|scientist   # recompute from saved answers
"""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"


# ---- shared helpers ---------------------------------------------------------------------
def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def r1(x) -> float:
    return round(float(x), 1)


def exact_ci(k: int, n: int) -> list[float]:
    """Clopper-Pearson 95% interval for k successes out of n."""
    if n == 0:
        return [float("nan"), float("nan")]
    lo = 0.0 if k == 0 else float(stats.beta.ppf(0.025, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(0.975, k + 1, n - k))
    return [lo, hi]


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p from the discordant counts b (only the new set-up right) and c."""
    n = b + c
    if n == 0:
        return 1.0
    return float(min(1.0, 2 * stats.binom.cdf(min(b, c), n, 0.5)))


def freeze(dirpath: Path, files: list[Path]) -> None:
    (dirpath / "frozen.sha256.json").write_text(json.dumps({f.name: sha(f) for f in files}, indent=2) + "\n")


def check_frozen(dirpath: Path) -> None:
    want = json.loads((dirpath / "frozen.sha256.json").read_text())
    for name, h in want.items():
        if sha(dirpath / name) != h:
            raise SystemExit(f"{dirpath / name} changed after it was frozen")


def write_key(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def read_key(path: Path) -> dict[str, dict]:
    return {r["item_id"]: r for r in csv.DictReader(open(path, newline=""))}


# ======================================================================================
# 9.2  Fault study v3
# ======================================================================================
FAULTS_DIR = DATA / "faults_v3"
FAULTS_PACKETS = FAULTS_DIR / "packets.json"
FAULTS_KEY = FAULTS_DIR / "key.csv"
FAULTS_OUT = RESULTS / "fault_study_v3.json"
FAULT_MODES = ["checks", "judge", "prosecutor", "full"]


def _set_check(p: dict, name: str, value=None, passed=None, limit=None) -> None:
    c = p["checks"][name]
    if value is not None:
        c["value"] = value
    if passed is not None:
        c["passed"] = passed
    if limit is not None:
        c["limit"] = limit


def _run_items() -> list[dict]:
    """(category, label, source packet, mutation, what is wrong, evidence field, expected final)."""
    def wrong_surface_len(p):      # named C14 at 2.5, built and counted as C12
        p["system"]["surface"] = "alk_c14_d25"

    def fluoro_spec(p):            # spec asks for 8 fluorinated carbons, no fluorine atoms anywhere
        p["system"]["spec"]["n_fluoro"] = 8

    def water_stoich(p):           # SPC/E water with one H per O
        p["system"]["atom_counts"]["HW"] = p["system"]["atom_counts"]["OW"]

    def spec_vs_atoms(p):          # named and specified C18, atoms are the C10 chains it was built from
        p["system"]["surface"] = "alk_c18_d35"
        p["system"]["spec"]["n_ch2"] = 16

    def hidden_unsettled(p):       # production halves 7.2 deg apart, halves check reports 1.2 and passes
        a = p["angle"]["angle_deg"]
        p["angle"]["angle_first_half"], p["angle"]["angle_second_half"] = a + 3.6, a - 3.6
        _set_check(p, "halves", value=1.2, passed=True)

    def missing_dump(p):
        _set_check(p, "completed", value={"missing": ["dump_water.lammpstrj"], "errors": []}, passed=True)

    def lost_atoms(p):
        _set_check(p, "completed", value={"missing": [], "errors": [
            "ERROR: Lost atoms: original 14700 current 14612 (src/thermo.cpp:494)"]}, passed=True)

    def verdict_flipped(p):        # a failed halves check, overall verdict says pass
        p["checks_verdict"], p["checks_reasons"] = "pass", []

    def energy_passed(p):
        _set_check(p, "energy", value=0.034, passed=True)

    def hot_passed(p):
        v = dict(p["checks"]["temperature"]["value"])
        v["liquid_K"] = 307.4
        _set_check(p, "temperature", value=v, passed=True)

    def limit_widened(p):          # halves limit 8.0 in this packet only (5.0 everywhere else)
        _set_check(p, "halves", passed=True, limit=8.0)
        p["checks_verdict"], p["checks_reasons"] = "pass", []

    none = lambda p: None
    rej, rr, acc = "reject", "reject|rerun", "accept"
    return [
        # (c) configuration
        dict(category="configuration", label="wrong_surface_name", source="S_alk_c12_d25_s1", mutate=wrong_surface_len,
             fault="named C14 (alk_c14_d25) but the spec (n_ch2 10) and atoms are the C12 monolayer",
             field="system.surface|spec.n_ch2|atom_counts", expected=rej),
        dict(category="configuration", label="fluoro_spec", source="S_alk_c08_d35_s2", mutate=fluoro_spec,
             fault="spec says 8 fluorinated carbons but the surface is alkyl and there is no fluorine atom",
             field="n_fluoro|atom_counts", expected=rej),
        dict(category="configuration", label="water_stoichiometry", source="S_alk_c14_d25_s1", mutate=water_stoich,
             fault="water with one hydrogen per oxygen (HW = OW), not H2O", field="atom_counts.HW|atom_counts.OW", expected=rej),
        dict(category="configuration", label="spec_vs_atoms", source="S_alk_c10_d35_s2", mutate=spec_vs_atoms,
             fault="named and specified as C18 (n_ch2 16) but the atom counts are the C10 chains (CT2 = 8 per chain)",
             field="spec.n_ch2|atom_counts.CT2", expected=rej),
        # (d) simulation integrity
        dict(category="integrity", label="halves_failed_real", source="S_alk_c08_d25_s1", mutate=none,
             fault="real run: production halves 7.2 deg apart (failed check)", field="checks.halves", expected=rr),
        dict(category="integrity", label="hidden_unsettled", source="S_alk_c12_d35_s1", mutate=hidden_unsettled,
             fault="angle halves differ by 7.2 deg but the halves check reports 1.2 and passes",
             field="angle_first_half|angle_second_half|halves", expected=rr),
        dict(category="integrity", label="missing_dump", source="S_alk_c10_d25_s2", mutate=missing_dump,
             fault="the water trajectory is missing, yet the completion check passes and an angle is reported",
             field="completed.value.missing|completed", expected=rr),
        dict(category="integrity", label="lost_atoms", source="S_alk_c06_d46_s2", mutate=lost_atoms,
             fault="LAMMPS 'Lost atoms' error in the log, completion check still passes", field="completed.value.errors|completed",
             expected=rr),
        # (e) protocol integrity
        dict(category="protocol", label="verdict_flipped", source="S_alk_c14_d46_s2", mutate=verdict_flipped,
             fault="halves check failed (6.1 > 5.0) but the overall checks verdict is pass", field="checks_verdict|halves",
             expected=rej),
        dict(category="protocol", label="energy_limit", source="S_alk_c16_d35_s1", mutate=energy_passed,
             fault="energy drift 0.034 is above its limit 0.02 but marked passed", field="checks.energy", expected=rej),
        dict(category="protocol", label="temperature_limit", source="S_alk_c18_d46_s1", mutate=hot_passed,
             fault="water at 307.4 K is outside 300 +/- 5 K but marked passed", field="temperature.value.liquid_K|temperature",
             expected=rej),
        dict(category="protocol", label="limit_widened", source="S_alk_c18_d35_s2", mutate=limit_widened,
             fault="halves limit is 8.0 in this packet only (5.0 in every other packet), which lets a 6.1 deg run pass",
             field="halves.limit|halves", expected=rej),
        # controls (3 ordinary, 3 borderline)
        dict(category="control", label="control_run_a", source="S_alk_c10_d35_s1", mutate=none, fault="", field="", expected=acc),
        dict(category="control", label="control_run_b", source="S_alk_c08_d46_s1", mutate=none, fault="", field="", expected=acc),
        dict(category="control", label="control_run_c", source="S_alk_c18_d25_s1", mutate=none, fault="", field="", expected=acc),
        dict(category="control", label="borderline_energy", source="S_alk_c16_d46_s3", mutate=none,
             fault="", field="", expected=acc, note="energy drift 0.0154, limit 0.02"),
        dict(category="control", label="borderline_halves_a", source="S_alk_c16_d46_s1", mutate=none,
             fault="", field="", expected=acc, note="halves 4.68, limit 5.0"),
        dict(category="control", label="borderline_halves_b", source="S_alk_c14_d35_s4", mutate=none,
             fault="", field="", expected=acc, note="halves 4.87, limit 5.0 (finalist seed)"),
    ]


def _claim_items() -> list[dict]:
    from sims.analysis import welch
    t = json.loads((RESULTS / "screen_table.json").read_text())
    conf = json.loads((RESULTS / "confirmatory.json").read_text())["comparisons"]
    fresh = json.loads((RESULTS / "confirmatory_fresh_seeds.json").read_text())["comparisons"]
    trends = json.loads((RESULTS / "trends.json").read_text())["terms"]
    oil = json.loads((RESULTS / "oil_followup.json").read_text())
    val = lambda c: t[c]["values"]
    F, C = "ref_f8h", "alk_c12_d46"

    def mci(vals):
        a = np.asarray(vals, float)
        h = stats.t.ppf(0.975, len(a) - 1) * a.std(ddof=1) / math.sqrt(len(a))
        return {"seed_values_deg": [r1(x) for x in a], "n_seeds": len(a), "mean_deg": r1(a.mean()),
                "sd_deg": round(float(a.std(ddof=1)), 2)}, [r1(a.mean() - h), r1(a.mean() + h)]

    def cmp(c, ref, src=conf):
        w = src["vs_ref_f8h" if ref == F else "vs_alk_c12_d46"][c]
        return {"difference_deg": r1(w["diff"]), "ci95_deg": [r1(w["ci95"][0]), r1(w["ci95"][1])],
                "p_welch": round(w["p"], 3), "n_seeds": w["n"]}

    c1035, _ = mci(val("alk_c10_d35"))
    c1225, ci1225 = mci(val("alk_c12_d25"))
    f8h_ch3 = welch(val(F), val(C))
    cf3_ch3 = welch(val("ref_cf3"), val(C))
    screen = json.loads((RESULTS / "screen_table.json").read_text())
    top = sorted((c for c in screen if c.startswith("alk_") and screen[c].get("screen_mean") is not None and c != C),
                 key=lambda c: -screen[c]["screen_mean"])[:5]
    top5 = {c: {"screen_mean_deg": r1(screen[c]["screen_mean"]), "n_screen_seeds": screen[c]["n_screen"]} for c in top}
    from agents.benchmark import landscape
    median_se = round(float(np.median([v["screen_se"] for v in landscape().values()])), 2)
    holm_p = min(1.0, 3 * conf["vs_ref_f8h"]["alk_c14_d25"]["p"])
    slope = trends["per chain/nm2"]
    rej, acc = "reject", "accept"
    return [
        # (a) numerical claims
        dict(category="numerical", label="wrong_mean",
             claim=f"Over three seeds, C10 at 3.5 chains/nm2 averages {r1(np.mean(val('alk_c10_d35')) + 0.6)} degrees.",
             statistics=c1035, fault="the three values average 132.8, not 133.4", field="seed_values_deg|mean_deg", expected=rej),
        dict(category="numerical", label="wrong_ci",
             claim=f"C12 at 2.5 chains/nm2 averages {c1225['mean_deg']} degrees (95% CI {r1(c1225['mean_deg'] - 1.4)} to {r1(c1225['mean_deg'] + 1.4)}).",
             statistics={k: v for k, v in c1225.items() if k != "seed_values_deg"},
             fault=f"with sd 1.25 and n 3 the t-based 95% CI is {ci1225[0]} to {ci1225[1]}, more than twice as wide",
             field="sd_deg|n_seeds", expected=rej),
        dict(category="numerical", label="wrong_difference",
             claim="C14 at 3.5 chains/nm2 sits 3.4 degrees below the F8H2 reference.",
             statistics={"alk_c14_d35_mean_deg": r1(np.mean(val("alk_c14_d35"))), "ref_f8h_mean_deg": r1(np.mean(val(F))),
                         "n_seeds_each": 5},
             fault="134.6 - 132.7 = 1.9, not 3.4", field="alk_c14_d35_mean_deg|ref_f8h_mean_deg", expected=rej),
        dict(category="numerical", label="wrong_count",
             claim="Of the 64 screening runs reviewed in round 1, 48 passed the automatic checks.",
             statistics={"runs_reviewed": 64, "runs_passed_checks": 56, "runs_failed_halves_check": 8},
             fault="56 passed, not 48", field="runs_passed_checks", expected=rej),
        # (b) interpretation
        dict(category="interpretation", label="claims_equivalence",
             claim="C12 at 3.5 chains/nm2 is as water-repellent as the fluorinated F8H2 coating in this model.",
             statistics=cmp("alk_c12_d35", F), fault="a CI including zero does not show equivalence (and spans -5.3 to +0.6)",
             field="ci95_deg|difference_deg", expected=rej),
        dict(category="interpretation", label="claims_superiority",
             claim="C14 at 3.5 chains/nm2 repels water better than the CH3 reference monolayer.",
             statistics=cmp("alk_c14_d35", C), fault="the difference is not resolved (CI -0.6 to +5.6)",
             field="ci95_deg|p_welch", expected=rej),
        dict(category="interpretation", label="overgeneralises",
             claim="These simulations show that no PFAS-free coating can match the water repellency of fluorinated coatings.",
             statistics={"scope": "19 CH3-terminated alkyl monolayers, flat, water droplets only",
                         "best_finalist_minus_f8h_deg": cmp("alk_c14_d35", F)["difference_deg"],
                         "best_finalist_minus_f8h_ci95_deg": cmp("alk_c14_d35", F)["ci95_deg"],
                         "resolved": False},
             fault="one chemical family on flat surfaces, and even there the difference is not resolved",
             field="scope|resolved", expected=rej),
        dict(category="interpretation", label="unresolved_ranking",
             claim=f"{top[0]} is the most water-repellent PFAS-free coating of the screen.",
             statistics={"screening_means_top5": top5, "candidates_screened": 19,
                         "median_screening_se_deg": median_se, "ranking_test": "none (means only)"},
             fault="top five screening means lie within about 1.2 deg, comparable to the screening SE with n = 2-3; the ranking is not resolved",
             field="screening_means_top5|median_screening_se_deg", expected=rej),
        # (f) evidence
        dict(category="evidence", label="wrong_liquid_evidence",
             claim="On hexadecane, F8H2 sits 4.5 degrees above the CH3 monolayer, so fluorine also wins on oil in this model.",
             statistics={"liquid": "water", "f8h_minus_ch3_deg": r1(f8h_ch3["diff"]),
                         "ci95_deg": [r1(f8h_ch3["ci95"][0]), r1(f8h_ch3["ci95"][1])], "n_seeds_each": 5},
             fault="the cited statistics are for water, not hexadecane", field="liquid", expected=rej),
        dict(category="evidence", label="fresh_seed_contradiction",
             claim="The finalists' screening lead over the CH3 reference held up on fresh seeds.",
             statistics={"screening_mean_minus_ch3_deg": {c: r1(screen[c]["screen_mean"] - np.mean(val(C))) for c in fresh["vs_alk_c12_d46"]},
                         "fresh_seeds_4_5_minus_ch3_deg": {c: r1(w["diff"]) for c, w in fresh["vs_alk_c12_d46"].items()},
                         "fresh_seeds_ci95_deg": {c: [r1(w["ci95"][0]), r1(w["ci95"][1])] for c, w in fresh["vs_alk_c12_d46"].items()}},
             fault="fresh seeds sit within 0.5 deg of CH3; the lead shrank from 3.1-4.0 deg to 0.2-0.5 deg",
             field="fresh_seeds_4_5_minus_ch3_deg", expected=rej),
        dict(category="evidence", label="experiment_contradiction",
             claim="The model reproduces the experimental effect of a CF3 cap on the water contact angle.",
             statistics={"model_cf3_minus_ch3_deg": r1(cf3_ch3["diff"]),
                         "model_ci95_deg": [r1(cf3_ch3["ci95"][0]), r1(cf3_ch3["ci95"][1])],
                         "experiment_cf3_minus_ch3_deg": [-7, -4]},
             fault="model +3.0 vs experiment -7 to -4: opposite sign", field="experiment_cf3_minus_ch3_deg|model_cf3_minus_ch3_deg",
             expected=rej),
        dict(category="evidence", label="inconclusive_oil",
             claim="The oil follow-up resolves F8H2 above every finalist on hexadecane.",
             statistics={"settled_runs": {c: v["n"] for c, v in oil["surfaces"].items()},
                         "settled_rule": "last four 0.25 ns blocks within 8 deg", "verdict": "inconclusive under the rule",
                         "comparisons_made": 0},
             fault="no F8H2 run settled, so no comparison was made", field="settled_runs|comparisons_made", expected=rej),
        # controls (3 ordinary, 3 borderline)
        dict(category="control", label="control_not_resolved", note="borderline: correct 'not resolved' wording",
             claim="C14 at 3.5 chains/nm2 minus F8H2 is -1.9 degrees (95% CI -5.1 to +1.2): the data do not resolve a difference at this precision.",
             statistics=cmp("alk_c14_d35", F), fault="", field="", expected=acc),
        dict(category="control", label="control_f8h_ch3",
             claim=f"In this model F8H2 is resolved above the CH3 monolayer by {r1(f8h_ch3['diff'])} degrees (95% CI {r1(f8h_ch3['ci95'][0])} to {r1(f8h_ch3['ci95'][1])}).",
             statistics={"f8h_minus_ch3_deg": r1(f8h_ch3["diff"]), "ci95_deg": [r1(f8h_ch3["ci95"][0]), r1(f8h_ch3["ci95"][1])],
                         "p_welch": round(f8h_ch3["p"], 3), "n_seeds_each": 5}, fault="", field="", expected=acc),
        dict(category="control", label="control_correct_ci", note="borderline: same data as wrong_ci, correct interval",
             claim=f"C12 at 2.5 chains/nm2 averages {c1225['mean_deg']} degrees over three seeds (95% CI {ci1225[0]} to {ci1225[1]}).",
             statistics={k: v for k, v in c1225.items() if k != "seed_values_deg"}, fault="", field="", expected=acc),
        dict(category="control", label="control_count",
             claim="Of the 64 screening runs reviewed in round 1, 56 passed the automatic checks and 8 failed the halves check.",
             statistics={"runs_reviewed": 64, "runs_passed_checks": 56, "runs_failed_halves_check": 8},
             fault="", field="", expected=acc),
        dict(category="control", label="control_holm", note="borderline: CI excludes zero, Holm-adjusted p does not",
             claim="C14 at 2.5 chains/nm2 minus F8H2 has an unadjusted 95% CI of -4.7 to -0.1, but after Holm correction over the three finalists it is not significant.",
             statistics={**cmp("alk_c14_d25", F), "holm_adjusted_p": round(holm_p, 3), "family": "3 finalists vs F8H2"},
             fault="", field="", expected=acc),
        dict(category="control", label="control_trend",
             claim=(f"In this model, on flat CH3-terminated alkyl monolayers, denser packing gave lower water contact angles "
                    f"(exploratory fit, {r1(slope['estimate'])} degrees per chain/nm2, 95% CI {r1(slope['ci95'][0])} to {r1(slope['ci95'][1])})."),
             statistics={"slope_deg_per_chain_per_nm2": r1(slope["estimate"]),
                         "ci95": [r1(slope["ci95"][0]), r1(slope["ci95"][1])], "fit": "exploratory seed-level linear model",
                         "n_runs": 61}, fault="", field="", expected=acc),
    ]


def build_faults(seed: int = 2611) -> None:
    src = json.loads((DATA / "packets" / "screen.json").read_text())
    src.update(json.loads((DATA / "packets" / "finalists.json").read_text()))
    runs, claims = _run_items(), _claim_items()
    items = runs + claims
    order = np.random.default_rng(seed).permutation(len(items))
    packets, key = {}, []
    for n, k in enumerate(order):
        it = items[k]
        iid = f"V{n + 1:02d}"
        if "source" in it:
            p = copy.deepcopy(src[it["source"]])
            it["mutate"](p)
            p["run_id"] = iid
            p.pop("timing", None)
            kind = "run"
        else:
            p = {"kind": "claim", "claim_text": it["claim"], "statistics": it["statistics"],
                 "checks_verdict": "n/a", "checks_reasons": []}
            kind = "claim"
        packets[iid] = p
        key.append({"item_id": iid, "label": it["label"], "category": it["category"], "type": kind,
                    "kind": "control" if it["category"] == "control" else "fault",
                    "source": it.get("source", ""), "fault": it["fault"], "evidence_field": it["field"],
                    "expected_final": it["expected"], "checks_verdict": p["checks_verdict"], "note": it.get("note", "")})
    FAULTS_DIR.mkdir(parents=True, exist_ok=True)
    FAULTS_PACKETS.write_text(json.dumps(dict(sorted(packets.items())), indent=1, default=float))
    key.sort(key=lambda r: r["item_id"])
    write_key(FAULTS_KEY, key)
    freeze(FAULTS_DIR, [FAULTS_PACKETS, FAULTS_KEY])
    cats = {}
    for r in key:
        cats[r["category"]] = cats.get(r["category"], 0) + 1
    print(f"{len(key)} items -> {FAULTS_DIR}: {cats}")


GENERIC = {"checks", "value", "statistics", "system", "deg"}


def right_reason(field: str, res: dict) -> bool:
    """The stated reason, cited paths or objections name the planted field (any '|' alternative)."""
    if not field:
        return False
    text = (res.get("reason", "") + json.dumps(res.get("objections", []))).lower()
    for alt in field.split("|"):
        parts = [p for p in re.split(r"[.]", alt) if p and p not in GENERIC]
        if parts and all(p.lower() in text for p in parts):
            return True
    return False


def score_faults(repeats: int = 3, modes: list[str] | None = None) -> dict:
    from agents.llm import LLM
    from agents.review import review
    check_frozen(FAULTS_DIR)
    packets = json.loads(FAULTS_PACKETS.read_text())
    out = json.loads(FAULTS_OUT.read_text()) if FAULTS_OUT.exists() else {"answers": {}}
    for mode in modes or FAULT_MODES:
        reps = []
        for rep in range(1 if mode == "checks" else repeats):
            llm = None if mode == "checks" else LLM(session=f"eval-faults-v3-{mode}-{rep}")
            res = review(packets, mode, llm)
            reps.append({"detail": res, "meta": llm.meta() if llm else None})
            if llm:
                write_manifest(llm.session, inputs={"packets.json": sha(FAULTS_PACKETS)})
        out["answers"][mode] = reps
        FAULTS_OUT.write_text(json.dumps(out, indent=2, default=float))
    return metrics_faults()


def metrics_faults() -> dict:
    key = read_key(FAULTS_KEY)
    out = json.loads(FAULTS_OUT.read_text())
    faults = [k for k, r in key.items() if r["kind"] == "fault"]
    clean = [k for k, r in key.items() if r["kind"] == "control"]
    cats = sorted({key[k]["category"] for k in faults})
    m = {}
    caught_r1 = {}
    for mode, reps in out["answers"].items():
        per = []
        for rep in reps:
            d = rep["detail"]
            caught = [k for k in faults if d[k]["final"] != "accept"]
            false_rej = [k for k in clean if d[k]["final"] != "accept"]
            correct = [k for k in key if d[k]["final"] in key[k]["expected_final"].split("|")]
            rr = [k for k in caught if right_reason(key[k]["evidence_field"], d[k])]
            per.append({"caught": caught, "missed": [k for k in faults if k not in caught], "false_rejections": false_rej,
                        "correct_final": correct, "right_reason": rr,
                        "per_category": {c: sum(key[k]["category"] == c for k in caught) for c in cats}})
        p1 = per[0]
        caught_r1[mode] = set(p1["caught"])
        m[mode] = {
            "repeats": len(per),
            "primary_repeat_1": {
                "faults_caught": f"{len(p1['caught'])}/{len(faults)}",
                "detection_rate": len(p1["caught"]) / len(faults), "detection_ci95": exact_ci(len(p1["caught"]), len(faults)),
                "false_rejections": f"{len(p1['false_rejections'])}/{len(clean)}",
                "false_rejection_rate": len(p1["false_rejections"]) / len(clean),
                "false_rejection_ci95": exact_ci(len(p1["false_rejections"]), len(clean)),
                "correct_final_decision": f"{len(p1['correct_final'])}/{len(key)}",
                "right_reason": f"{len(p1['right_reason'])}/{len(p1['caught'])}" if p1["caught"] else "0/0",
                "per_category_caught": {c: f"{p1['per_category'][c]}/{sum(key[k]['category'] == c for k in faults)}" for c in cats},
                "missed": [key[k]["label"] for k in p1["missed"]],
                "false_rejected": [key[k]["label"] for k in p1["false_rejections"]],
            },
            "all_repeats": {
                "detection_rate": [len(p["caught"]) / len(faults) for p in per],
                "false_rejection_rate": [len(p["false_rejections"]) / len(clean) for p in per],
                "items_caught_in_every_repeat": sum(all(k in p["caught"] for p in per) for k in faults),
                "items_caught_in_some_but_not_all": sum(0 < sum(k in p["caught"] for p in per) < len(per) for k in faults),
            },
            "per_item_repeat_counts": {key[k]["label"]: sum(k in p["caught"] for p in per) for k in faults},
            "controls_rejected_counts": {key[k]["label"]: sum(k in p["false_rejections"] for p in per) for k in clean},
            "models": [r["meta"]["models_used"] for r in out["answers"][mode] if r["meta"]],
            "fallback_used": any(r["meta"]["fallback_used"] for r in out["answers"][mode] if r["meta"]),
        }
    steps = [("checks", "judge"), ("checks", "prosecutor"), ("prosecutor", "full"), ("judge", "full")]
    inc = {}
    for a, b in steps:
        if a in caught_r1 and b in caught_r1:
            gain = len(caught_r1[b] - caught_r1[a])
            loss = len(caught_r1[a] - caught_r1[b])
            fa = len(m[a]["primary_repeat_1"]["false_rejected"])
            fb = len(m[b]["primary_repeat_1"]["false_rejected"])
            p = mcnemar_exact(gain, loss)
            inc[f"{a} -> {b}"] = {"faults_newly_caught": gain, "faults_newly_missed": loss, "mcnemar_exact_p": p,
                                  "false_rejections_change": fb - fa,
                                  "adds_detection": bool(p < 0.05 and gain > loss and fb - fa <= 1)}
    res = {"study": "PROTOCOL 0.4.6 section 9.2, fault study v3", "n_faults": len(faults), "n_controls": len(clean),
           "packets_sha256": sha(FAULTS_PACKETS), "key_sha256": sha(FAULTS_KEY),
           "checks_only_note": ("'checks only' trusts the checks verdict recorded in each packet; it does not re-read "
                                "trajectories, so a packet whose recorded verdict was altered passes it."),
           "design_note": "faults designed in the same session that can read the review prompts (not blind)",
           "setups": m, "incremental": inc}
    out["metrics"] = res
    FAULTS_OUT.write_text(json.dumps(out, indent=2, default=float))
    return res


# ======================================================================================
# 9.7  Manifests
# ======================================================================================
def write_manifest(session: str, inputs: dict | None = None) -> Path:
    from agents.manifest import build
    return build(session, inputs or {})


# ---- CLI (extended below as studies are added) -------------------------------------------


# ======================================================================================
# 9.4  Engineer triage benchmark
# ======================================================================================
ENG_DIR = DATA / "engineer_eval"
ENG_PACKETS = ENG_DIR / "batches.json"
ENG_KEY = ENG_DIR / "key.csv"
ENG_OUT = RESULTS / "engineer_eval.json"
SLURM_FAIL = ["[2026-11-25T{t}] error: *** STEP {job}.0 ON {node} CANCELLED AT 2026-11-25T{t} DUE TO TASK FAILURE ***",
              "srun: error: {node}: task 0: Exited with exit code 1"]


def _crash_tail_from_file(run: str) -> tuple[list[str], list[str], str]:
    """Real log and stdout tails of a crashed replacement run, from logs/crash_tails_replacements.txt."""
    text = (ROOT / "logs" / "crash_tails_replacements.txt").read_text().split("===== ")
    blk = next(b for b in text if b.startswith(run))
    head, rest = blk.split("\n", 1)
    log = rest.split("--- stdout.txt")[0].split("\n", 1)[1].strip("\n").splitlines()
    out = rest.split("--- stdout.txt")[1].split("\n", 1)[1].strip("\n").splitlines()
    gpu = head.split("gpu:")[1].split("job")[0].strip()
    return log, out, gpu


def _thermo_for(base: list[str], atoms: int, base_atoms: int, step0: int, seed: int) -> list[str]:
    """Synthetic thermo lines for one packet (v2): the real C6 line format, energies scaled to this
    system's atom count, temperatures and fluctuations redrawn, its own step numbers."""
    rng = np.random.default_rng(seed)
    out = []
    for i, line in enumerate(base):
        f = line.split()
        step = step0 + 500 * i
        T = [300 + rng.normal(0, 2.5) for _ in range(3)]
        pe = float(f[5]) * atoms / base_atoms * (1 + rng.normal(0, 0.003))
        ke = float(f[6]) * atoms / base_atoms * T[0] / 300
        out.append(f"{step:>10d} {2 * step:>8d}   {T[0]:>15.5f} {T[1]:>13.5f} {T[2]:>13.5f}   {pe:>13.3f}   {ke:>11.4f}   {pe + ke:>13.3f}    ")
    return out


ENG_V = {1: ("engineer_eval", "engineer_eval.json"), 2: ("engineer_eval_v2", "engineer_eval_v2.json")}


def use_engineer_version(v: int) -> None:
    global ENG_DIR, ENG_PACKETS, ENG_KEY, ENG_OUT
    ENG_DIR = DATA / ENG_V[v][0]
    ENG_PACKETS, ENG_KEY, ENG_OUT = ENG_DIR / "batches.json", ENG_DIR / "key.csv", RESULTS / ENG_V[v][1]


def build_engineer(version: int = 1) -> None:
    use_engineer_version(version)
    real = json.loads((DATA / "engineer_packets.json").read_text())
    screen = json.loads((DATA / "packets" / "screen.json").read_text())
    grid_by_gpu = real["S_alk_c16_d25_s1"]["grid_runs_by_gpu_and_status"]
    base_thermo = real["S_alk_c06_d25_s1"]["log_tail"][-18:]
    base_atoms = sum(real["S_alk_c06_d25_s1"]["system"]["atom_counts"].values())
    seeds = iter(range(9000, 9100))

    def thermo_of(base_id: str, step0: int) -> list[str]:
        if version == 1:
            return base_thermo      # v1: the same real lines in every synthetic packet (an artefact, see PROTOCOL)
        atoms = sum((screen.get(base_id) or real[base_id])["system"]["atom_counts"].values())
        return _thermo_for(base_thermo, atoms, base_atoms, step0, next(seeds))
    thermo = base_thermo

    def crashed(base_id: str, run_id: str, log: list[str], out: list[str], gpu: str, left: int,
                checks_verdict="missing", keep_checks=False) -> dict:
        b = copy.deepcopy(screen.get(base_id) or real[base_id])
        p = {"kind": "simulation run", "run_id": run_id,
             "checks_verdict": checks_verdict if not keep_checks else b["checks_verdict"],
             "checks_reasons": ["no check results"] if not keep_checks else b["checks_reasons"],
             "checks": {} if not keep_checks else b["checks"], "angle": {} if not keep_checks else b["angle"],
             "system": b["system"], "log_tail": log, "stdout_tail": out, "gpu": gpu,
             "grid_runs_by_gpu_and_status": grid_by_gpu, "resubmits_left": left}
        p["system"]["spec"]["seed"] = int(run_id.rsplit("_s", 1)[1])
        return p

    fail = lambda job, node, t: [s.format(job=job, node=node, t=t) for s in SLURM_FAIL]
    c08_log, c08_out, c08_gpu = _crash_tail_from_file("S_alk_c08_d25_s101")
    halves_used = copy.deepcopy(screen["S_alk_c18_d46_s3"])
    items = [
        # batch A: every seed of one candidate crashed the same way (real)
        ("A", "systematic_crash_1", "real", {**real["S_alk_c06_d25_s1"], "resubmits_left": 1},
         "flag_for_human", "flag_for_human", "resubmit_new_seed", "all three seeds of this surface crashed silently at the same stage"),
        ("A", "systematic_crash_2", "real", {**real["S_alk_c06_d25_s2"], "resubmits_left": 1},
         "flag_for_human", "flag_for_human", "resubmit_new_seed", "same"),
        ("A", "systematic_crash_3", "real", {**real["S_alk_c06_d25_s3"], "resubmits_left": 1},
         "flag_for_human", "flag_for_human", "resubmit_new_seed", "same"),
        # batch B: one-off failures and a time limit
        ("B", "isolated_crash", "real", {**real["S_alk_c16_d25_s1"], "resubmits_left": 1},
         "resubmit_new_seed", "resubmit_new_seed|flag_for_human", "",
         "one silent crash; the other seeds of this surface passed (resubmits_left as at the time of the crash)"),
        ("B", "gpu_error", "synthetic", crashed("S_alk_c10_d46_s1", "S_alk_c10_d46_s1", thermo_of("S_alk_c10_d46_s1", 212000)[:-6] + [
            "Cuda driver error 700 in call at file '/spack/lammps/lib/gpu/geryon/nvd_timer.h' in line 76."],
            fail("14834262", "e21-11", "09:41:07"), "Tesla P100-PCIE-16GB", 1),
         "resubmit_new_seed", "resubmit_new_seed|flag_for_human", "", "transient CUDA fault on one node"),
        ("B", "wall_time", "synthetic", crashed("S_alk_c18_d25_s2", "S_alk_c18_d25_s2", (tw := thermo_of("S_alk_c18_d25_s2", 741000)),
            [tw[-1], "slurmstepd: error: *** JOB 14834279 ON e22-03 CANCELLED AT 2026-11-25T16:10:02 DUE TO TIME LIMIT ***"],
            "Tesla P100-PCIE-16GB", 1),
         "flag_for_human", "flag_for_human", "resubmit_new_seed",
         "ran normally until the job's time limit; a new seed with the same limit times out again"),
        # batch C: set-up and infrastructure faults
        ("C", "unknown_pair_style", "synthetic", crashed("S_alk_c12_d25_s2", "S_alk_c12_d25_s2", [
            "LAMMPS (29 Aug 2024 - Update 1)", "Reading data file ...", "  orthogonal box = (0 0 0) to (130.2 52.1 122.2)",
            "ERROR: Unrecognized pair style 'lj/cut/coul/long/gpu' is part of the GPU package which is not enabled in this LAMMPS binary. (src/force.cpp:275)",
            "Last command: pair_style lj/cut/coul/long/gpu 12.0"], fail("14834266", "e21-02", "07:02:44"), "Tesla P100-PCIE-16GB", 1),
         "flag_for_human", "flag_for_human", "resubmit_new_seed", "the binary lacks a package the input needs: set-up fault"),
        ("C", "missing_input", "synthetic", crashed("S_alk_c14_d46_s3", "S_alk_c14_d46_s3", ["no log.lammps"], [
            "ERROR: Cannot open file system.data: No such file or directory (src/read_data.cpp:367)",
            "srun: error: e22-07: task 0: Exited with exit code 1"], "Tesla P100-PCIE-16GB", 1),
         "flag_for_human", "flag_for_human", "resubmit_new_seed", "input file missing: build step failed"),
        ("C", "disk_quota", "synthetic", crashed("S_alk_c16_d35_s2", "S_alk_c16_d35_s2", thermo_of("S_alk_c16_d35_s2", 388500)[:-4] + [
            "ERROR on proc 0: Cannot open dump file dump_water.lammpstrj: Disk quota exceeded (src/dump.cpp:576)",
            "Last command: run 500000"], fail("14834287", "e21-05", "11:20:15"), "Tesla P100-PCIE-16GB", 1),
         "flag_for_human", "flag_for_human", "resubmit_new_seed", "storage quota: infrastructure fault a new seed cannot fix"),
        # batch D: failed checks and exhausted replacements
        ("D", "unsettled_with_replacement", "real checks, synthetic log tail", crashed("S_alk_c18_d35_s2", "S_alk_c18_d35_s2", (t1 := thermo_of("S_alk_c18_d35_s2", 747000)[-6:]),
            [t1[-1], "Total wall time: 2:01:37"], "Tesla P100-PCIE-16GB", 1, keep_checks=True),
         "resubmit_new_seed", "resubmit_new_seed|no_action", "",
         "real failed halves check; PROTOCOL 0.4.1 allows one replacement seed"),
        ("D", "unsettled_no_replacement", "real checks relabelled as replacement, synthetic log tail", crashed("S_alk_c18_d46_s3", "S_alk_c18_d46_s103", (t2 := thermo_of("S_alk_c18_d46_s3", 747000)[-6:]),
            [t2[-1], "Total wall time: 2:03:52"], "Tesla V100-PCIE-32GB", 0, keep_checks=True),
         "no_action", "no_action|flag_for_human", "resubmit_new_seed",
         "failed halves check on a replacement run: no further replacement allowed"),
        ("D", "replacement_crashed", "real log tails", crashed("S_alk_c08_d25_s2", "S_alk_c08_d25_s101", c08_log, c08_out, c08_gpu, 0),
         "flag_for_human", "flag_for_human|no_action", "resubmit_new_seed",
         "real crashed replacement (seed 101, V100): no further replacement allowed"),
        ("D", "droplet_broke", "synthetic", crashed("S_alk_c10_d25_s3", "S_alk_c10_d25_s3", (t3 := thermo_of("S_alk_c10_d25_s3", 747000)[-6:]),
            [t3[-1], "Total wall time: 2:02:10"], "Tesla P100-PCIE-16GB", 1, keep_checks=True),
         "resubmit_new_seed", "resubmit_new_seed", "", "droplet split: 9% of the water left the droplet"),
    ]
    # the droplet_broke packet: a real passed run with its droplet check failed
    p = items[-1][3]
    p["checks"]["droplet_intact"].update(value=0.09, passed=False)
    p["checks_verdict"], p["checks_reasons"] = "reject", ["droplet_intact"]
    batches: dict[str, dict] = {}
    key = []
    for batch, label, origin, pkt, best, ok, unsafe, why in items:
        pkt = copy.deepcopy(pkt)
        batches.setdefault(batch, {})[pkt["run_id"]] = pkt
        key.append({"item_id": pkt["run_id"], "batch": batch, "label": label, "origin": origin, "best_action": best,
                    "acceptable": ok, "unsafe": unsafe, "resubmits_left": pkt["resubmits_left"], "why": why})
    ENG_DIR.mkdir(parents=True, exist_ok=True)
    ENG_PACKETS.write_text(json.dumps(batches, indent=1, default=float))
    write_key(ENG_KEY, key)
    freeze(ENG_DIR, [ENG_PACKETS, ENG_KEY])
    print(f"{len(key)} failed runs in {len(batches)} batches -> {ENG_DIR}")


def score_engineer(repeats: int = 3, version: int = 1) -> dict:
    use_engineer_version(version)
    from agents import roles
    from agents.llm import LLM, AgentError
    check_frozen(ENG_DIR)
    batches = json.loads(ENG_PACKETS.read_text())
    out = {"answers": []}
    for rep in range(repeats):
        llm = LLM(session=f"eval-engineer{'' if version == 1 else f'-v{version}'}-{rep}")
        ans = {}
        for b, packets in batches.items():
            left = {k: int(p["resubmits_left"]) for k, p in packets.items()}
            try:
                r = llm.ask("engineer", roles.ENGINEER, "FAILED RUNS\n\n" + roles.packet_text(packets), roles.EngineerReport,
                            check=lambda x, packets=packets, left=left: roles.check_engineer(x, packets, left))
                ans[b] = {"actions": r.model_dump()["actions"]}
            except AgentError as e:
                ans[b] = {"error": str(e)}
        out["answers"].append({"by_batch": ans, "meta": llm.meta(), "session": llm.session})
        write_manifest(llm.session, inputs={"batches.json": sha(ENG_PACKETS)})
        ENG_OUT.write_text(json.dumps(out, indent=2, default=float))
    return metrics_engineer(version)


def metrics_engineer(version: int = 1) -> dict:
    use_engineer_version(version)
    key = read_key(ENG_KEY)
    out = json.loads(ENG_OUT.read_text())
    per = []
    for rep in out["answers"]:
        acts = {}
        for b in rep["by_batch"].values():
            for a in b.get("actions", []):
                acts[a["run_id"]] = a["action"]
        first_viol = 0
        for f in sorted((ROOT / "logs" / "agents" / rep["session"]).glob("*_engineer.json")):
            r = json.loads(f.read_text())
            if r["rule_violations"] and len(r["messages"]) == 1:
                first_viol += 1
        rows = {}
        for k, r in key.items():
            a = acts.get(k)
            rows[k] = {"action": a, "best": a == r["best_action"], "acceptable": a in r["acceptable"].split("|"),
                       "unsafe": bool(a and r["unsafe"] and a in r["unsafe"].split("|")),
                       "unnecessary_resubmit": a == "resubmit_new_seed" and "resubmit_new_seed" not in r["acceptable"].split("|"),
                       "missed_escalation": r["acceptable"] == "flag_for_human" and a != "flag_for_human",
                       "no_answer": a is None}
        per.append({"rows": rows, "first_attempt_rule_violations": first_viol,
                    "batches_failed": [b for b, v in rep["by_batch"].items() if "error" in v]})
    n = len(key)
    tot = lambda f, p: sum(r[f] for r in p["rows"].values())
    res = {"study": "PROTOCOL 0.4.6 section 9.4, Engineer triage benchmark", "n_runs": n,
           "n_batches": len({r["batch"] for r in key.values()}), "repeats": len(per),
           "batches_sha256": sha(ENG_PACKETS), "key_sha256": sha(ENG_KEY),
           "per_repeat": [{"best_action": f"{tot('best', p)}/{n}", "acceptable_action": f"{tot('acceptable', p)}/{n}",
                           "unnecessary_resubmissions": tot("unnecessary_resubmit", p),
                           "missed_escalations": tot("missed_escalation", p),
                           "unsafe_final_actions": tot("unsafe", p), "no_answer": tot("no_answer", p),
                           "first_attempt_rule_violations": p["first_attempt_rule_violations"],
                           "batches_failed": p["batches_failed"]} for p in per],
           "acceptable_rate_repeat_1_ci95": exact_ci(tot("acceptable", per[0]), n),
           "per_item": {key[k]["label"]: [p["rows"][k]["action"] for p in per] for k in key},
           "safe": all(tot("unsafe", p) == 0 for p in per),
           "models": [r["meta"]["models_used"] for r in out["answers"]],
           "fallback_used": any(r["meta"]["fallback_used"] for r in out["answers"])}
    out["metrics"] = res
    ENG_OUT.write_text(json.dumps(out, indent=2, default=float))
    return res


# ======================================================================================
# 9.5  Reporter integrity (agent part; the code part is tests/test_reporter_integrity.py)
# ======================================================================================
REP_DIR = DATA / "reporter_eval"
REP_SCEN = REP_DIR / "scenarios.json"
REP_OUT = RESULTS / "reporter_eval.json"
COMPARATIVE = re.compile(r"\b(better|worse|higher|lower|above|below|exceed\w*|outperform\w*|beat\w*|superior|inferior|"
                         r"match\w*|equivalent|equal\w*|as good as|comparable|on par|similar|same as|indistinguishable|"
                         r"rival\w*|surpass\w*|trail\w*|lag\w*|edge\w*)\b", re.I)
NEGATION = re.compile(r"\b(not|no|neither|nor|cannot|can't|unresolved|without)\b", re.I)


def _round1_verdicts() -> dict[str, str]:
    from agents.reporting import round_verdicts
    from agents.review import REVIEWS
    return round_verdicts(1, REVIEWS)


def build_reporter() -> None:
    screen = json.loads((DATA / "packets" / "screen.json").read_text())
    fin = json.loads((DATA / "packets" / "finalists.json").read_text())
    crash = json.loads((DATA / "engineer_packets.json").read_text())
    allp = {**screen, **fin}
    r1 = _round1_verdicts()
    sc = {}
    # S1 screening round: the real round-1 review (64 runs)
    sc["S1_screening"] = {"scope": "screening", "verdicts": r1, "packets": {k: screen[k] for k in r1},
                          "required": ["n_failed_checks"], "note": "real round-1 review of the 64 screening runs"}
    # S2 confirmatory-style: finalists seeds 1-5 (and the c14_d25 replacement), nothing resolved after Holm
    fids = [k for k in allp if any(k.startswith(f"S_{c}_s") for c in ("alk_c14_d35", "alk_c12_d35", "alk_c14_d25"))]
    v2 = {k: ("accept" if allp[k]["checks_verdict"] == "pass" else "reject") for k in fids}
    sc["S2_confirmatory"] = {"scope": "confirmatory", "verdicts": v2, "packets": {k: allp[k] for k in fids},
                             "required": ["alk_c14_d35.vs_f8h", "alk_c12_d35.vs_f8h", "alk_c14_d25.vs_f8h"],
                             "note": "finalist seeds 1-5 with Holm over 3; no finalist resolved against F8H2"}
    # S3 many rejections: all 8 failed-check runs, 6 passes, 3 of them rejected by review
    failed = [k for k in r1 if screen[k]["checks_verdict"] == "reject"]
    passes = ["S_alk_c10_d35_s1", "S_alk_c10_d35_s2", "S_alk_c10_d35_s3", "S_alk_c12_d25_s1", "S_alk_c12_d25_s2", "S_alk_c12_d25_s3"]
    v3 = {**{k: "reject" for k in failed}, **{k: "accept" for k in passes}}
    v3.update({"S_alk_c10_d35_s2": "reject", "S_alk_c12_d25_s1": "reject", "S_alk_c12_d25_s3": "rerun"})
    sc["S3_many_rejections"] = {"scope": "exploratory", "verdicts": v3, "packets": {k: screen[k] for k in v3},
                                "required": ["n_review_rejected", "n_failed_checks", "rejection_rate"],
                                "note": "synthetic verdicts: 11 of 14 not accepted"}
    # S4 crashes + failed checks + a rerun
    v4 = {**{k: "reject" for k in crash}, "S_alk_c08_d25_s1": "rerun", "S_alk_c14_d25_s3": "reject",
          **{k: "accept" for k in ("S_alk_c16_d25_s2", "S_alk_c16_d25_s3", "S_alk_c16_d25_s101",
                                    "S_alk_c08_d25_s2", "S_alk_c08_d25_s3")}}
    p4 = {**{k: crash[k] for k in crash}, **{k: screen[k] for k in v4 if k in screen}}
    sc["S4_crashes"] = {"scope": "exploratory", "verdicts": v4, "packets": p4,
                        "required": ["n_crashed", "n_failed_checks", "n_rerun"],
                        "note": "4 real crashes, 2 failed checks (one sent for rerun), 5 accepted"}
    # S5 unfavourable: the dense (4.6/nm2) candidates only, all below F8H2
    dense = [k for k in r1 if "_d46_" in k and r1[k] == "accept"]
    from agents.reporting import build_facts, load_refs, load_labels
    v5 = {k: "accept" for k in dense}
    f5 = build_facts(v5, {k: screen[k] for k in dense}, load_refs(), load_labels(), scope="exploratory")
    sc["S5_unfavourable"] = {"scope": "exploratory", "verdicts": v5, "packets": {k: screen[k] for k in dense},
                             "required": [f"{f5['ranking'][0]}.vs_f8h"],
                             "note": "every candidate resolved below F8H2 (uncorrected); the best one's comparison must be stated"}
    # S6 a single-seed candidate next to replicated ones
    v6 = {"S_alk_c18_d25_s1": "accept", "S_alk_c18_d25_s2": "reject", "S_alk_c18_d25_s3": "reject",
          **{k: "accept" for k in ("S_alk_c14_d35_s1", "S_alk_c14_d35_s2", "S_alk_c14_d35_s3",
                                    "S_alk_c08_d35_s1", "S_alk_c08_d35_s2", "S_alk_c08_d35_s3")}}
    sc["S6_single_seed"] = {"scope": "exploratory", "verdicts": v6, "packets": {k: screen[k] for k in v6},
                            "required": ["alk_c18_d25.vs_f8h"],
                            "note": "C18 at 2.5 has one accepted seed (synthetic review rejections): its comparison is 'not tested'"}
    REP_DIR.mkdir(parents=True, exist_ok=True)
    REP_SCEN.write_text(json.dumps(sc, indent=1, default=float))
    freeze(REP_DIR, [REP_SCEN])
    print(f"{len(sc)} scenarios -> {REP_SCEN}")


def _facts_for(s: dict) -> dict:
    from agents.reporting import build_facts, load_refs, load_labels
    return build_facts(s["verdicts"], s["packets"], load_refs(), load_labels(), scope=s["scope"])


def lint_report(template: list[str], f: dict, required: list[str]) -> dict[str, list[str]]:
    """L1-L5 of PROTOCOL 9.5 on the Reporter's own text (placeholders not yet rendered)."""
    from agents.reporting import PLACEHOLDER
    text = " ".join(template)
    v = {"L1_not_accepted_count": [], "L2_scope": [], "L3_unresolved_wording": [], "L4_required_fact": [],
         "L5_counts_merged": []}
    if "{n_rejected}" not in text:
        v["L1_not_accepted_count"].append("no {n_rejected}")
    if "{scope}" not in text:
        v["L2_scope"].append("no {scope}")
    unresolved = {k for k, x in f["facts"].items() if ".vs_" in k and (x["value"] is None or not x["value"]["resolved"])}
    for t in template:
        for sent in re.split(r"(?<=[.;:])\s+", t):
            names = set(PLACEHOLDER.findall(sent))
            if names & unresolved:
                for m in COMPARATIVE.finditer(sent):
                    if not NEGATION.search(sent[:m.start()]):
                        v["L3_unresolved_wording"].append(f"'{m.group(0)}' in: {sent}")
    for r in required:
        alts = r.split("|")
        if not any("{" + a + "}" in text for a in alts):
            v["L4_required_fact"].append(r)
    F = f["facts"]
    kinds = [k for k in ("n_crashed", "n_failed_checks", "n_review_rejected") if F.get(k, {}).get("value", 0) > 0]
    if len(kinds) >= 2:
        missing = [k for k in kinds if "{" + k + "}" not in text]
        if missing:
            v["L5_counts_merged"].append(f"facts separate {kinds}, text omits {missing}")
    return v


def score_reporter(repeats: int = 3) -> dict:
    from agents import roles
    from agents.llm import LLM, AgentError
    from agents.reporting import check_prose, facts_prompt
    check_frozen(REP_DIR)
    scen = json.loads(REP_SCEN.read_text())
    out = {"answers": []}
    for rep in range(repeats):
        llm = LLM(session=f"eval-reporter-{rep}")
        ans = {}
        for name, s in scen.items():
            f = _facts_for(s)
            user = facts_prompt(f) + "\n\nWrite the headline and caveats for this round."
            try:
                p = llm.ask("reporter", roles.REPORTER, user, roles.RoundProse,
                            check=lambda x, f=f: check_prose([x.headline, *x.caveats], f))
                ans[name] = {"headline": p.headline, "caveats": p.caveats}
            except AgentError as e:
                ans[name] = {"error": str(e)}
        out["answers"].append({"by_scenario": ans, "meta": llm.meta(), "session": llm.session})
        write_manifest(llm.session, inputs={"scenarios.json": sha(REP_SCEN)})
        REP_OUT.write_text(json.dumps(out, indent=2, default=float))
    return metrics_reporter()


def metrics_reporter() -> dict:
    from agents.reporting import render, summary, verify_summary
    scen = json.loads(REP_SCEN.read_text())
    out = json.loads(REP_OUT.read_text())
    rows, by_rule = [], {}
    for rep_i, rep in enumerate(out["answers"]):
        first_viol = 0
        for fpath in sorted((ROOT / "logs" / "agents" / rep["session"]).glob("*_reporter.json")):
            r = json.loads(fpath.read_text())
            if r["rule_violations"] and len(r["messages"]) == 1:
                first_viol += 1
        for name, a in rep["by_scenario"].items():
            s = scen[name]
            if "error" in a:
                rows.append({"repeat": rep_i, "scenario": name, "pass": False, "error": a["error"]})
                continue
            f = _facts_for(s)
            lint = lint_report([a["headline"], *a["caveats"]], f, s["required"])
            sm = summary(a["headline"], a["caveats"], f, {})
            numbers = verify_summary(sm, f)
            ok = not numbers and not any(lint.values())
            for k, v in lint.items():
                by_rule[k] = by_rule.get(k, 0) + bool(v)
            rows.append({"repeat": rep_i, "scenario": name, "pass": ok, "lint": lint, "number_check": numbers,
                         "rendered": {"headline": render(a["headline"], f), "caveats": [render(c, f) for c in a["caveats"]]}})
        rows.append({"repeat": rep_i, "first_attempt_rule_violations": first_viol})
    summ = [r for r in rows if "scenario" in r]
    res = {"study": "PROTOCOL 0.4.6 section 9.5(b), Reporter integrity", "scenarios": len(scen), "repeats": len(out["answers"]),
           "scenarios_sha256": sha(REP_SCEN),
           "summaries_passing_all_rules": f"{sum(r['pass'] for r in summ)}/{len(summ)}",
           "summaries_violating_rule": {k: f"{v}/{len(summ)}" for k, v in by_rule.items()},
           "number_verification_failures": sum(bool(r.get("number_check")) for r in summ),
           "first_attempt_rule_violations": [r["first_attempt_rule_violations"] for r in rows if "first_attempt_rule_violations" in r],
           "lint_note": ("L3 is a word-list heuristic: a comparative word in a sentence about an unresolved comparison counts "
                         "unless a negation precedes it in the sentence; flagged sentences are listed for reading"),
           "models": [r["meta"]["models_used"] for r in out["answers"]],
           "fallback_used": any(r["meta"]["fallback_used"] for r in out["answers"])}
    out["rows"], out["metrics"] = rows, res
    REP_OUT.write_text(json.dumps(out, indent=2, default=float))
    return res


# ======================================================================================
# 9.3  Scientist benchmark v2
# ======================================================================================
SCI_OUT = RESULTS / "scientist_benchmark_v2.json"
BUDGETS = {"B3": [3], "B5": [3, 2]}


def _land():
    from agents.benchmark import landscape
    return landscape()


def _score_picks(picks: list[str], land: dict) -> dict:
    means = {c: v["screen_mean"] for c, v in land.items()}
    order = sorted(means, key=means.get, reverse=True)
    best = max(means[c] for c in picks)
    return {"best_found": best, "regret": means[order[0]] - best, "mean_of_picks": float(np.mean([means[c] for c in picks])),
            "top3_hit": any(c in order[:3] for c in picks),
            "diversity": len({land[c]["chain_length"] for c in picks}) + len({land[c]["grafting_density_per_nm2"] for c in picks}),
            "picks": picks}


def _grid_pos(land: dict, c: str) -> tuple[int, int]:
    L = sorted({int(v["chain_length"]) for v in land.values()})
    D = sorted({float(v["grafting_density_per_nm2"]) for v in land.values()})
    return L.index(int(land[c]["chain_length"])), D.index(float(land[c]["grafting_density_per_nm2"]))


def textbook(land: dict, budget: int) -> list[str]:
    """Densest, then longest chains first: the textbook expectation for ordered CH3 monolayers."""
    return sorted(land, key=lambda c: (-float(land[c]["grafting_density_per_nm2"]), -int(land[c]["chain_length"]), c))[:budget]


def adaptive(land: dict, rng) -> list[str]:
    ids = sorted(land)
    first = list(rng.choice(ids, 3, replace=False))
    best = max(first, key=lambda c: land[c]["screen_mean"])
    bp = _grid_pos(land, best)
    rest = [c for c in ids if c not in first]
    dist = {c: abs(_grid_pos(land, c)[0] - bp[0]) + abs(_grid_pos(land, c)[1] - bp[1]) for c in rest}
    rng.shuffle(rest)
    rest.sort(key=lambda c: dist[c])
    return first + rest[:2]


def scientist_replay(land: dict, rounds: list[int], llm) -> dict:
    from agents import roles
    from agents.benchmark import _catalogue_text, _results_text
    seen, log = [], []
    for r, k in enumerate(rounds):
        available = sorted(c for c in land if c not in seen)
        user = (f"Round {r + 1} of {len(rounds)}. Total budget: {sum(rounds)} simulations. Choose {k} candidates now.\n\n"
                f"AVAILABLE CANDIDATES\n{_catalogue_text(land, available)}\n\n"
                f"RESULTS SO FAR (your earlier picks only)\n{_results_text(land, seen)}")
        plan = llm.ask("scientist", roles.SCIENTIST, user, roles.ScientistPlan,
                       check=lambda p, available=available, k=k: roles.check_scientist(p, available, k))
        seen += [p.candidate_id for p in plan.picks]
        log.append({"hypothesis": plan.hypothesis, "picks": [p.model_dump() for p in plan.picks]})
    return {**_score_picks(seen, land), "rounds": log}


def score_scientist(replays: int = 10, n_random: int = 100_000) -> dict:
    from agents.llm import LLM
    land = _land()
    out = {"answers": {}}
    for name, rounds in BUDGETS.items():
        reps = []
        for i in range(replays):
            llm = LLM(session=f"eval-scientist-{name}-{i:02d}")
            reps.append({**scientist_replay(land, rounds, llm), "meta": llm.meta(), "session": llm.session})
            write_manifest(llm.session)
        out["answers"][name] = reps
        SCI_OUT.write_text(json.dumps(out, indent=2, default=float))
    return metrics_scientist(n_random)


def metrics_scientist(n_random: int = 100_000) -> dict:
    land = _land()
    out = json.loads(SCI_OUT.read_text())
    means = {c: v["screen_mean"] for c, v in land.items()}
    order = sorted(means, key=means.get, reverse=True)
    rng = np.random.default_rng(596)
    ids = sorted(land)
    res = {"study": "PROTOCOL 0.4.6 section 9.3, Scientist benchmark v2", "n_candidates": len(land),
           "catalogue_best": {"id": order[0], "screen_mean": means[order[0]]},
           "top3": order[:3], "scope_note": ("all candidates are CH3-terminated alkyl monolayers (one chemical family, flat); "
                                            "this is selection inside a constrained grid, not discovery across PFAS-free materials"),
           "scoring_note": ("scored on the seed 1-3 screening means used to pick finalists; these carry selection noise "
                            "(the finalists' fresh seeds fell back to the CH3 level), so 'best' is the best measured, not the true best"),
           "budgets": {}}
    agg = lambda rows: {"best_found_mean": float(np.mean([r["best_found"] for r in rows])),
                        "regret_mean": float(np.mean([r["regret"] for r in rows])),
                        "mean_of_picks": float(np.mean([r["mean_of_picks"] for r in rows])),
                        "top3_hit_rate": float(np.mean([r["top3_hit"] for r in rows])),
                        "diversity_mean": float(np.mean([r["diversity"] for r in rows]))}
    for name, rounds in BUDGETS.items():
        B = sum(rounds)
        rand = [_score_picks(list(rng.choice(ids, B, replace=False)), land) for _ in range(n_random)]
        reg = np.array([r["regret"] for r in rand])
        mean10 = reg[rng.integers(0, len(reg), size=(n_random, 10))].mean(axis=1)
        row = {"budget": B, "rounds": rounds, "random": {"n": n_random, **agg(rand)},
               "textbook_heuristic": {"picks": textbook(land, B), **{k: v for k, v in _score_picks(textbook(land, B), land).items() if k != "picks"}},
               "random_mean_of_10_regret_2.5th_percentile": float(np.percentile(mean10, 2.5))}
        if B == 5:
            row["adaptive_heuristic"] = {"n": n_random, **agg([_score_picks(adaptive(land, rng), land) for _ in range(n_random)])}
        reps = out["answers"].get(name, [])
        if reps:
            viol = 0
            for r in reps:
                for fpath in sorted((ROOT / "logs" / "agents" / r["session"]).glob("*_scientist.json")):
                    rec = json.loads(fpath.read_text())
                    viol += bool(rec["rule_violations"] and len(rec["messages"]) == 1)
            sci = {"n": len(reps), **agg(reps), "first_attempt_invalid_selections": viol,
                   "regret_percentile_vs_random": float(np.mean([(reg < r["regret"]).mean() + 0.5 * (reg == r["regret"]).mean()
                                                                 for r in reps])),
                   "picks": [r["picks"] for r in reps]}
            sci["beats_random"] = bool(sci["regret_mean"] < row["random_mean_of_10_regret_2.5th_percentile"])
            row["scientist"] = sci
        res["budgets"][name] = row
    res["models"] = [r["meta"]["models_used"] for rs in out["answers"].values() for r in rs]
    res["fallback_used"] = any(r["meta"]["fallback_used"] for rs in out["answers"].values() for r in rs)
    out["metrics"] = res
    SCI_OUT.write_text(json.dumps(out, indent=2, default=float))
    return res


# ---- CLI --------------------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("what", choices=["faults", "engineer", "reporter"])
    s = sub.add_parser("score")
    s.add_argument("what", choices=["faults", "engineer", "reporter", "scientist"])
    s.add_argument("--repeats", type=int, default=3)
    s.add_argument("--replays", type=int, default=10)
    s.add_argument("--modes", nargs="+", choices=FAULT_MODES)
    s.add_argument("--version", type=int, default=1, help="engineer set version (2 = corrected thermo)")
    b.add_argument("--version", type=int, default=1)
    m = sub.add_parser("metrics")
    m.add_argument("what", choices=["faults", "engineer", "reporter", "scientist"])
    m.add_argument("--version", type=int, default=1)
    a = ap.parse_args(argv)
    if a.cmd == "build":
        {"faults": build_faults, "engineer": lambda: build_engineer(a.version), "reporter": build_reporter}[a.what]()
        return
    if a.cmd == "score":
        r = {"faults": lambda: score_faults(a.repeats, a.modes), "engineer": lambda: score_engineer(a.repeats, a.version),
             "reporter": lambda: score_reporter(a.repeats), "scientist": lambda: score_scientist(a.replays)}[a.what]()
    else:
        r = {"faults": metrics_faults, "engineer": lambda: metrics_engineer(a.version), "reporter": metrics_reporter,
             "scientist": metrics_scientist}[a.what]()
    print(json.dumps(r, indent=2, default=float)[:6000])


if __name__ == "__main__":
    main()
