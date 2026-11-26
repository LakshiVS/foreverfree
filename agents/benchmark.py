"""Agent vs random selection on the measured screening table (PROTOCOL 0.4, section 8).

The grid of 20 PFAS-free candidates is measured in full first (seeds 1-3; 19 have a result, C6 at
2.5 chains/nm2 is a set-up failure and is left out). A selection strategy
then picks 10 of them in 2 rounds of 5 and sees results only for what it has picked. The
landscape is the measured table, so replays cost no GPU time and can be repeated: random
selection 1,000 times, the Scientist agent 10 times. Equal budgets always.

  python -m agents.benchmark --agent-replays 10        # results/agent_benchmark.json
  python -m agents.benchmark --agent-replays 0         # random only (no API calls)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from agents import roles
from agents.llm import LLM

ROOT = Path(__file__).resolve().parents[1]
ROUNDS, PER_ROUND = 2, 5


def _candidates() -> dict[str, dict]:
    table = json.loads((ROOT / "results" / "screen_table.json").read_text())
    return {c: v for c, v in table.items() if c.startswith("alk_") and v["role"] == "candidate"}


def landscape() -> dict[str, dict]:
    """Candidates with a screening mean, each with a screening-only SE (seeds 1-3 and their replacements;
    finalist seeds 4-5 are left out so the SE matches screen_mean)."""
    land = {}
    for c, v in _candidates().items():
        if v.get("screen_mean") is None:
            continue
        v = dict(v)
        vals = [x for r, x in zip(v.get("runs", []), v.get("values", []))
                if r.rsplit("_s", 1)[-1].isdigit() and (int(r.rsplit("_s", 1)[-1]) <= 3 or int(r.rsplit("_s", 1)[-1]) > 100)]
        v["screen_se"] = float(np.std(vals, ddof=1) / np.sqrt(len(vals))) if len(vals) >= 2 else v.get("se", float("nan"))
        land[c] = v
    return land


def excluded() -> list[str]:
    """Catalogue candidates with no screening mean at all (every seed and replacement failed)."""
    from sims.screen import catalogue
    have = landscape()
    return sorted(c for c, r in catalogue().items() if r["role"] == "candidate" and c not in have)


def short_but_final(land: dict[str, dict], runs_csv: Path | None = None) -> tuple[list[str], list[str]]:
    """Candidates with fewer than 3 passed screening seeds, split into final (every failed seed 1-3
    already had its one replacement, PROTOCOL 7) and still waiting for a replacement."""
    import csv
    runs_csv = runs_csv or ROOT / "data" / "runs.csv"
    rows = list(csv.DictReader(open(runs_csv, newline=""))) if runs_csv.exists() else []
    ids = {r["run_id"] for r in rows}
    passed = {r["run_id"] for r in rows if r["status"] == "passed"}
    final, waiting = [], []
    for c in sorted(land):
        if land[c]["n_screen"] >= 3:
            continue
        failed = [s for s in (1, 2, 3) if f"S_{c}_s{s}" not in passed]
        done = all(f"S_{c}_s{100 + s}" in ids for s in failed)
        (final if done else waiting).append(c)
    return final, waiting


def score(picks: list[str], land: dict[str, dict]) -> dict:
    means = {c: v["screen_mean"] for c, v in land.items()}
    order = sorted(means, key=means.get, reverse=True)
    best = max(means[c] for c in picks)
    return {"best_found": best, "regret": means[order[0]] - best,
            "top3_hit": any(c in order[:3] for c in picks), "picks": picks}


def random_replays(land: dict, n: int, seed: int = 0) -> list[dict]:
    rng = np.random.default_rng(seed)
    ids = sorted(land)
    return [score(list(rng.choice(ids, ROUNDS * PER_ROUND, replace=False)), land) for _ in range(n)]


def _catalogue_text(land: dict, available: list[str]) -> str:
    rows = [f"{c}: C{land[c]['chain_length']} chains, {land[c]['grafting_density_per_nm2']} chains/nm2"
            for c in available]
    return "\n".join(rows)


def _results_text(land: dict, seen: list[str]) -> str:
    if not seen:
        return "No results yet."
    return "\n".join(f"{c}: C{land[c]['chain_length']}, {land[c]['grafting_density_per_nm2']}/nm2 -> "
                     f"{land[c]['screen_mean']:.1f} deg (mean of {land[c]['n_screen']} seeds, SE {land[c].get('screen_se', land[c]['se']):.1f})"
                     for c in seen)


def agent_replay(land: dict, llm: LLM) -> dict:
    seen: list[str] = []
    rounds = []
    for r in range(ROUNDS):
        available = sorted(c for c in land if c not in seen)
        user = (f"Round {r + 1} of {ROUNDS}. Choose {PER_ROUND} candidates.\n\n"
                f"AVAILABLE CANDIDATES\n{_catalogue_text(land, available)}\n\n"
                f"RESULTS SO FAR (your earlier picks only)\n{_results_text(land, seen)}")
        plan = llm.ask("scientist", roles.SCIENTIST, user, roles.ScientistPlan,
                       check=lambda p: roles.check_scientist(p, available, PER_ROUND))
        picks = [p.candidate_id for p in plan.picks]
        rounds.append({"hypothesis": plan.hypothesis, "picks": [p.model_dump() for p in plan.picks]})
        seen += picks
    return {**score(seen, land), "rounds": rounds}


def percentile(x: float, dist: list[float]) -> float:
    d = np.asarray(dist)
    return float((np.sum(d < x) + 0.5 * np.sum(d == x)) / len(d))


def information(n: int, excl: list[str]) -> str:
    gone = (f" {', '.join(excl)} is excluded: a set-up failure with no passed seed (docs/human-decisions.md)."
            if excl else "")
    return (f"Equal budgets: both strategies pick 10 of the {n} measured candidates in 2 rounds of 5 and are scored "
            "on the same measured table." + gone + INFORMATION)


INFORMATION = (" Not equal information: the Scientist's prompt states the measured F8H2 "
               "reference (134.6 deg) and the C12 CH3 reference at 4.6 chains/nm2 (130.1 deg), describes the "
               "physics, and the model brings its own prior knowledge of monolayers; random selection uses none "
               "of this. The C12 CH3 reference is not one of the candidates.")


def run(agent_replays: int, random_n: int = 1000, allow_incomplete: bool = False) -> dict:
    land = landscape()
    if len(land) < ROUNDS * PER_ROUND:
        raise SystemExit(f"only {len(land)} candidates measured; need the full grid")
    final_short, short = short_but_final(land)
    if short and not allow_incomplete:
        raise SystemExit(f"PROTOCOL 8 scores on seed 1-3 means; {len(short)} candidates have fewer than 3 passed "
                         f"seeds and a replacement still to run ({', '.join(short)}). Wait for it, or pass "
                         "--allow-incomplete for a provisional run that is labelled as such.")
    rand = random_replays(land, random_n)
    excl = excluded()
    out = {"provisional": bool(short), "candidates_waiting_for_replacement": short,
           "final_below_3_seeds": final_short, "excluded": excl, "information": information(len(land), excl),
           "n_candidates": len(land), "budget": ROUNDS * PER_ROUND, "rounds": ROUNDS,
           "random": {"n": random_n, "best_found_mean": float(np.mean([r["best_found"] for r in rand])),
                      "regret_mean": float(np.mean([r["regret"] for r in rand])),
                      "top3_hit_rate": float(np.mean([r["top3_hit"] for r in rand])),
                      "best_found_all": [r["best_found"] for r in rand]}}
    agents = []
    for k in range(agent_replays):
        llm = LLM(session=f"benchmark-{k:02d}")
        rep = agent_replay(land, llm)
        rep["percentile_vs_random"] = percentile(rep["best_found"], out["random"]["best_found_all"])
        rep["meta"] = llm.meta()
        agents.append(rep)
        print(f"agent replay {k}: best {rep['best_found']:.1f}, regret {rep['regret']:.1f}, "
              f"top-3 {'yes' if rep['top3_hit'] else 'no'}, percentile {rep['percentile_vs_random']:.2f}")
    if agents:
        out["agent"] = {"n": len(agents), "best_found_mean": float(np.mean([a["best_found"] for a in agents])),
                        "regret_mean": float(np.mean([a["regret"] for a in agents])),
                        "top3_hit_rate": float(np.mean([a["top3_hit"] for a in agents])),
                        "mean_percentile_vs_random": float(np.mean([a["percentile_vs_random"] for a in agents])),
                        "replays": agents}
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "agent_benchmark.json").write_text(json.dumps(out, indent=2))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--agent-replays", type=int, default=10)
    ap.add_argument("--random", type=int, default=1000)
    ap.add_argument("--allow-incomplete", action="store_true", help="provisional run before all seeds 1-3 passed")
    a = ap.parse_args(argv)
    out = run(a.agent_replays, a.random, a.allow_incomplete)
    r = out["random"]
    print(f"random ({r['n']}): best found {r['best_found_mean']:.1f}, regret {r['regret_mean']:.1f}, "
          f"top-3 hit {r['top3_hit_rate']:.0%}")
    if "agent" in out:
        g = out["agent"]
        print(f"agent ({g['n']}): best found {g['best_found_mean']:.1f}, regret {g['regret_mean']:.1f}, "
              f"top-3 hit {g['top3_hit_rate']:.0%}, mean percentile vs random {g['mean_percentile_vs_random']:.2f}")


if __name__ == "__main__":
    main()
