"""Agent vs random selection on the measured screening table (PROTOCOL 0.4, section 8).

The grid of 20 PFAS-free candidates is measured in full first (seeds 1-3). A selection strategy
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


def landscape() -> dict[str, dict]:
    table = json.loads((ROOT / "results" / "screen_table.json").read_text())
    return {c: v for c, v in table.items() if c.startswith("alk_") and v["role"] == "candidate" and v.get("screen_mean") is not None}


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
                     f"{land[c]['screen_mean']:.1f} deg (mean of {land[c]['n_screen']} seeds, SE {land[c]['se']:.1f})"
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


def run(agent_replays: int, random_n: int = 1000) -> dict:
    land = landscape()
    if len(land) < ROUNDS * PER_ROUND:
        raise SystemExit(f"only {len(land)} candidates measured; need the full grid")
    rand = random_replays(land, random_n)
    out = {"n_candidates": len(land), "budget": ROUNDS * PER_ROUND, "rounds": ROUNDS,
           "random": {"n": random_n, "best_found_mean": float(np.mean([r["best_found"] for r in rand])),
                      "regret_mean": float(np.mean([r["regret"] for r in rand])),
                      "top3_hit_rate": float(np.mean([r["top3_hit"] for r in rand])),
                      "best_found_all": [r["best_found"] for r in rand]}}
    agents = []
    for k in range(agent_replays):
        llm = LLM(session=f"benchmark-{k:02d}")
        rep = agent_replay(land, llm)
        rep["percentile_vs_random"] = percentile(rep["best_found"], out["random"]["best_found_all"])
        rep["usage"] = llm.usage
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
    a = ap.parse_args(argv)
    out = run(a.agent_replays, a.random)
    r = out["random"]
    print(f"random ({r['n']}): best found {r['best_found_mean']:.1f}, regret {r['regret_mean']:.1f}, "
          f"top-3 hit {r['top3_hit_rate']:.0%}")
    if "agent" in out:
        g = out["agent"]
        print(f"agent ({g['n']}): best found {g['best_found_mean']:.1f}, regret {g['regret_mean']:.1f}, "
              f"top-3 hit {g['top3_hit_rate']:.0%}, mean percentile vs random {g['mean_percentile_vs_random']:.2f}")


if __name__ == "__main__":
    main()
