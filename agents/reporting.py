"""Round summaries in which every number is computed by Python, never by the Reporter.

The Reporter agent only writes prose. Wherever it needs a number it writes a placeholder such as
{n_rejected} or {live_c13_d42.summary}; Python substitutes the value from the facts table built
here. Its text may contain no digits of its own (code rejects any), so it cannot invent, round
or alter a value. Rankings, counts, rejection rates and comparisons with the references are
computed in code and written next to the prose, and `verify_summary` checks every number in the
final summary against the facts again before it is saved.

Sources for a round: data/reviews.csv (the final verdict per item) and the evidence packets that
were reviewed (the measured angle per run). The F8H2 and CH3 references come from
results/screen_table.json (their 5 protocol 0.3 seeds).
"""
from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
REFS = {"f8h": "ref_f8h", "ch3": "alk_c12_d46"}
PLACEHOLDER = re.compile(r"\{([A-Za-z0-9_.]+)\}")
NUMBER = re.compile(r"[-−]?\d+(?:\.\d+)?")
# names that contain digits but are not values: allowed in the Reporter's own words
NAMES = re.compile(r"\b(?:F8H2|CF3|CH3|CH2|CF2|95% CI)\b|95% CI")


def _strip_names(t: str, ids: list[str]) -> str:
    for c in ids:
        t = t.replace(c, "")
    return NAMES.sub("", t)


def _fmt(x: float) -> str:
    return f"{x:.1f}".replace("-", "−")


def _ci_text(ci) -> str:
    return f"95% CI {_fmt(ci[0])} to {_fmt(ci[1])}" if ci else "no CI (one seed)"


def mean_ci(values: list[float]) -> dict:
    a = np.asarray(values, float)
    n = len(a)
    m = float(a.mean())
    if n < 2:
        return {"n": n, "mean": m, "ci95": None}
    half = float(stats.t.ppf(0.975, n - 1) * a.std(ddof=1) / math.sqrt(n))
    return {"n": n, "mean": m, "ci95": [m - half, m + half]}


def welch(a: list[float], b: list[float]) -> dict | None:
    if len(a) < 2 or len(b) < 2:
        return None
    from sims.analysis import welch as _w
    w = _w(a, b)
    w["resolved"] = not (w["ci95"][0] <= 0 <= w["ci95"][1])
    return w


def round_verdicts(round_no: int, reviews: Path) -> dict[str, str]:
    """Final verdict per item for this round; a later row for the same item replaces an earlier one."""
    out: dict[str, str] = {}
    if reviews.exists():
        for r in csv.DictReader(open(reviews, newline="")):
            if r["round"] == str(round_no):
                out[r["item_id"]] = r["final"]
    return out


def candidate_of(run_id: str) -> str:
    """S_<candidate>_s<seed> -> <candidate>."""
    base = run_id[2:] if run_id.startswith("S_") else run_id
    return base.rsplit("_s", 1)[0]


SCOPES = {
    "screening": "screening round: exploratory, comparisons not corrected for multiple testing",
    "exploratory": "exploratory round: comparisons not corrected for multiple testing",
    "confirmatory": "confirmatory comparison: Holm correction over the candidates in this round",
}
NUMBER_WORDS = re.compile(r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|"
                          r"fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|"
                          r"seventy|eighty|ninety|hundred|thousand|dozen|half|quarter|percent|once|twice|thrice|"
                          r"single|double|triple|first|second|third|fourth|fifth)\b", re.I)


def _holm(ps: list[float]) -> list[float]:
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, run = [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - rank) * ps[i]))
        adj[i] = run
    return adj


def build_facts(verdicts: dict[str, str], packets: dict[str, dict], refs: dict[str, list[float]],
                labels: dict[str, str], scope: str = "exploratory") -> dict:
    """Everything a summary may say with a number, computed here. Keys are placeholder names.

    scope: 'screening' or 'exploratory' (comparisons uncorrected, labelled so) or 'confirmatory'
    (Holm over this round's candidates against each reference). Not-accepted items are split into
    crashed (no check results), failed automatic checks, and rejected or rerun by review."""
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {sorted(SCOPES)}")
    missing = [k for k in verdicts if verdicts[k] == "accept" and k not in packets]
    if missing:
        raise ValueError(f"accepted items with no evidence packet: {missing}")
    by: dict[str, list[float]] = {}
    for rid, v in verdicts.items():
        if v == "accept":
            by.setdefault(candidate_of(rid), []).append(float(packets[rid]["angle"]["angle_deg"]))
    n_items = len(verdicts)
    n_acc = sum(v == "accept" for v in verdicts.values())
    n_rerun = sum(v == "rerun" for v in verdicts.values())
    n_rej = n_items - n_acc   # everything not accepted (reject or rerun) is not used as a result
    not_acc = [k for k, v in verdicts.items() if v != "accept"]
    cv = lambda k: (packets.get(k) or {}).get("checks_verdict", "missing")
    n_crashed = sum(cv(k) == "missing" for k in not_acc)
    n_failed = sum(cv(k) == "reject" for k in not_acc)
    n_review = n_rej - n_crashed - n_failed
    facts: dict[str, dict] = {
        "n_items": {"value": n_items, "text": str(n_items)},
        "n_accepted": {"value": n_acc, "text": str(n_acc)},
        "n_rejected": {"value": n_rej, "text": str(n_rej)},
        "n_rerun": {"value": n_rerun, "text": str(n_rerun)},
        "n_crashed": {"value": n_crashed, "text": str(n_crashed)},
        "n_failed_checks": {"value": n_failed, "text": str(n_failed)},
        "n_review_rejected": {"value": n_review, "text": str(n_review)},
        "scope": {"value": scope, "text": SCOPES[scope]},
        "rejection_rate": {"value": n_rej / n_items if n_items else 0.0,
                           "text": f"{math.floor(100 * n_rej / n_items + 0.5) if n_items else 0}%"},   # 12.5 -> 13
    }
    for key, vals in refs.items():
        s = mean_ci(vals)
        facts[f"ref_{key}.summary"] = {"value": s, "text": f"{_fmt(s['mean'])}° ({_ci_text(s['ci95'])}, n={s['n']})"}
    ranking = sorted(by, key=lambda c: -float(np.mean(by[c])))
    facts["n_candidates"] = {"value": len(ranking), "text": str(len(ranking))}
    tests = {(c, key): welch(by[c], vals) for c in ranking for key, vals in refs.items()}
    if scope == "confirmatory":
        for key in refs:
            cs = [c for c in ranking if tests[(c, key)] is not None]
            for c, pa in zip(cs, _holm([tests[(c, key)]["p"] for c in cs])):
                w = tests[(c, key)]
                w["p_holm"] = pa
                w["resolved"] = bool(w["resolved"] and pa < 0.05)
    word = (lambda r: "resolved after Holm correction" if r else "not resolved") if scope == "confirmatory" else \
           (lambda r: "resolved, uncorrected, exploratory" if r else "not resolved")
    for c in ranking:
        s = mean_ci(by[c])
        facts[f"{c}.label"] = {"value": labels.get(c, c), "text": labels.get(c, c)}
        facts[f"{c}.mean"] = {"value": s["mean"], "text": f"{_fmt(s['mean'])}°"}
        facts[f"{c}.summary"] = {"value": s, "text": f"{labels.get(c, c)}: {_fmt(s['mean'])}° ({_ci_text(s['ci95'])}, n={s['n']})"}
        for key in refs:
            w = tests[(c, key)]
            if w is None:
                facts[f"{c}.vs_{key}"] = {"value": None, "text": "not tested (fewer than two seeds)"}
            else:
                facts[f"{c}.vs_{key}"] = {"value": w, "text": f"{_fmt(w['diff'])}° ({_ci_text(w['ci95'])}; "
                                          + word(w["resolved"]) + ")"}
    if ranking:
        facts["best.summary"] = dict(facts[f"{ranking[0]}.summary"])
    return {"facts": facts, "ranking": ranking, "labels": {c: labels.get(c, c) for c in ranking}}


def facts_prompt(f: dict) -> str:
    rows = [f"{{{k}}} = {v['text']}" for k, v in f["facts"].items()]
    rank = ", ".join(f["ranking"]) or "(no accepted candidates)"
    return "FACTS (write the placeholder on the left wherever you need the value)\n" + "\n".join(rows) \
        + f"\n\nRANKING BY MEAN ANGLE, BEST FIRST (computed): {rank}"


def check_prose(texts: list[str], f: dict) -> list[str]:
    """No digits outside placeholders and candidate ids; every placeholder must exist; the
    rejected count must be stated."""
    out = []
    ids = sorted(f["labels"], key=len, reverse=True)
    for t in texts:
        for name in PLACEHOLDER.findall(t):
            if name not in f["facts"]:
                out.append(f"unknown placeholder {{{name}}}")
        bare = _strip_names(PLACEHOLDER.sub("", t), ids)
        if re.search(r"\d", bare):
            out.append(f"write no numbers yourself, use placeholders: {t!r}")
        words = NUMBER_WORDS.findall(bare)
        if words:
            out.append(f"write no numbers in words either ({', '.join(sorted(set(w.lower() for w in words)))}); use placeholders: {t!r}")
    if not any("{n_rejected}" in t for t in texts):
        out.append("state the number of rejected runs with {n_rejected}")
    if "scope" in f["facts"] and not any("{scope}" in t for t in texts):
        out.append("state the scope of this round with {scope}")
    return out


def render(text: str, f: dict) -> str:
    return PLACEHOLDER.sub(lambda m: f["facts"][m.group(1)]["text"], text)


def summary(prose_headline: str, prose_caveats: list[str], f: dict, meta: dict) -> dict:
    """The saved summary: rendered prose plus the computed table and comparisons."""
    facts = f["facts"]
    return {
        "headline": render(prose_headline, f),
        "caveats": [render(c, f) for c in prose_caveats],
        "ranking": f["ranking"],
        "table": [facts[f"{c}.summary"]["text"] for c in f["ranking"]],
        "comparisons": {c: {k[len(c) + 1:]: facts[k]["text"] for k in facts if k.startswith(c + ".vs_")}
                        for c in f["ranking"]},
        "counts": {k: facts[k]["value"] for k in ("n_items", "n_accepted", "n_rejected", "n_rerun", "rejection_rate",
                                                   "n_crashed", "n_failed_checks", "n_review_rejected") if k in facts},
        "round_scope": facts["scope"]["value"] if "scope" in facts else None,
        "references": {k: facts[k]["text"] for k in facts if k.startswith("ref_")},
        "prose_template": {"headline": prose_headline, "caveats": prose_caveats},
        "scope": ("Only the runs reviewed and accepted in this round are used (n per candidate as shown). "
                  "This is not a pre-registered test unless PROTOCOL says so; the pre-registered finalist "
                  "result is results/confirmatory.json (sims/analysis.py)."),
        "numbers_source": "every number was computed in agents/reporting.py; the Reporter wrote only placeholders",
        "meta": meta,
    }


def verify_summary(s: dict, f: dict) -> list[str]:
    """Independent check: every number in the rendered text appears in some fact's text."""
    allowed = set()
    for v in f["facts"].values():
        allowed.update(NUMBER.findall(v["text"]))
    allowed.add("95")
    ids = sorted(f["labels"], key=len, reverse=True)
    out = []
    for t in [s["headline"], *s["caveats"], *s["table"]]:
        for num in NUMBER.findall(_strip_names(t, ids)):
            if num not in allowed:
                out.append(f"number {num} in {t!r} is not in the facts")
    for k, v in s["counts"].items():
        if k in f["facts"] and v != f["facts"][k]["value"]:
            out.append(f"count {k} differs from the facts")
    if s["ranking"] != f["ranking"]:
        out.append("ranking differs from the computed ranking")
    # the saved text must be exactly the template rendered from the facts (catches swapped CI ends,
    # edited words or numbers moved between places, which a number-by-number check cannot)
    tpl = s.get("prose_template", {})
    if render(tpl.get("headline", ""), f) != s["headline"]:
        out.append("headline is not the rendered template")
    if [render(c, f) for c in tpl.get("caveats", [])] != s["caveats"]:
        out.append("caveats are not the rendered template")
    if s["table"] != [f["facts"][f"{c}.summary"]["text"] for c in f["ranking"]]:
        out.append("table differs from the computed summaries")
    return out


def load_refs() -> dict[str, list[float]]:
    t = json.loads((ROOT / "results" / "screen_table.json").read_text())
    return {k: t[cid]["values"] for k, cid in REFS.items()}


def load_labels() -> dict[str, str]:
    from sims.screen import catalogue
    return {c: f"C{r['chain_length']} at {r['grafting_density_per_nm2']} chains/nm²" for c, r in catalogue().items()}
