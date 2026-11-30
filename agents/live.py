"""The live agent round on real cluster jobs (PROTOCOL 0.4, section 8), one step per command.

Agents run here (where the API key is); the cluster only ever runs Python that builds and submits.
Decisions travel through git: commit here, `git pull` on CARC, build and submit there.

  python -m agents.live propose --k 5                 # Scientist -> data/candidates_live.csv
      (CARC) python -m sims.screen build <ids> --round 3 --list runs/S_live.txt
      (CARC) python -m tools.slurm submit runs/S_live.txt
      (CARC) python -m agents.review runs/S_live_* --packets-out data/packets/live_r3.json
  python -m agents.review --from-packets data/packets/live_r3.json --round 3   # Prosecutor -> Judge
  (CARC) python -m agents.live engineer runs/<failed> ... --packets-out data/packets/eng_r3.json
  python -m agents.live engineer --from-packets data/packets/eng_r3.json --tag r3   # Engineer triage
  python -m agents.live report --round 3 --packets data/packets/live_r3.json  # Reporter summary
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from agents import roles
from agents.llm import LLM

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "data" / "candidates_live.csv"
FIELDS = ["candidate_id", "family", "chain_length", "n_ch2", "n_fluoro", "terminal_group",
          "grafting_density_per_nm2", "is_pfas", "role", "proposed_by", "reason"]


def grid_text() -> str:
    table = json.loads((ROOT / "results" / "screen_table.json").read_text())
    rows = sorted(table.items(), key=lambda kv: -kv[1]["mean"])
    return "\n".join(f"{c}: C{v['chain_length']}, {v['grafting_density_per_nm2']}/nm2 -> {v['mean']:.1f} deg "
                     f"(95% CI {v['ci95'][0]:.1f}-{v['ci95'][1]:.1f}, n={v['n']}){'  [fluorinated reference]' if v['is_pfas'] == 'true' else ''}"
                     for c, v in rows)


def propose(k: int) -> list[str]:
    llm = LLM(session="live-propose")
    user = f"MEASURED GRID (all accepted results)\n{grid_text()}\n\nPropose {k} new configurations."
    out = llm.ask("scientist", roles.SCIENTIST_LIVE, user, roles.ScientistProposals,
                  check=lambda p: roles.check_proposals(p, k))
    new = not LIVE.exists()
    ids = []
    with open(LIVE, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            w.writeheader()
        for q in out.proposals:
            d = round(q.grafting_density_per_nm2, 2)
            cid = f"live_c{q.chain_length:02d}_d{int(round(d * 100)):03d}"
            ids.append(cid)
            w.writerow({"candidate_id": cid, "family": "alkyl", "chain_length": q.chain_length,
                        "n_ch2": q.chain_length - 2, "n_fluoro": 0, "terminal_group": "CH3",
                        "grafting_density_per_nm2": d, "is_pfas": "false", "role": "candidate",
                        "proposed_by": "scientist", "reason": q.reason})
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "live_proposals.json").write_text(json.dumps({**out.model_dump(), "ids": ids, "meta": llm.meta()}, indent=2))
    print("hypothesis:", out.hypothesis)
    for cid, q in zip(ids, out.proposals):
        print(f"  {cid}: {q.reason}")
    return ids


def resubmits_left(run_id: str, existing: set[str]) -> int:
    """PROTOCOL 7: one replacement per failed screening run, by seed 100 + s; none for a replacement."""
    if "_s" not in run_id:
        return 0
    base, seed = run_id.rsplit("_s", 1)
    if not seed.isdigit() or int(seed) > 100:
        return 0
    return 0 if f"{base}_s{100 + int(seed)}" in existing else 1


def engineer_packets(runs: list[Path]) -> dict:
    """Evidence for the Engineer (built where the runs are): checks packet, log and stdout tails, GPU,
    and how other runs on the same GPU model fared, so hardware and physics faults can be told apart."""
    import csv
    from agents.review import run_packet
    reg = {r["run_id"]: r for r in csv.DictReader(open(ROOT / "data" / "runs.csv"))}
    gpu_of = lambda d: (d / "gpu.txt").read_text().strip() if (d / "gpu.txt").exists() else "unknown"
    by_gpu: dict[str, dict[str, int]] = {}
    for d in (ROOT / "runs").glob("S_*_s*"):
        if d.is_dir() and d.name in reg:
            g = by_gpu.setdefault(gpu_of(d), {})
            g[reg[d.name]["status"]] = g.get(reg[d.name]["status"], 0) + 1
    packets = {}
    for r in runs:
        p = run_packet(r)
        log, out = r / "log.lammps", r / "stdout.txt"
        p["log_tail"] = log.read_text(errors="replace").splitlines()[-25:] if log.exists() else ["no log.lammps"]
        p["stdout_tail"] = out.read_text(errors="replace").splitlines()[-3:] if out.exists() else ["no stdout.txt"]
        p["gpu"] = gpu_of(r)
        p["grid_runs_by_gpu_and_status"] = by_gpu
        p["resubmits_left"] = resubmits_left(r.name, {q.name for q in r.parent.iterdir()})
        packets[r.name] = p
    return packets


def engineer(packets: dict[str, dict], llm: LLM | None = None, tag: str | None = None) -> dict:
    """Triage failed runs. `tag` (e.g. "r3") gives the output and the call logs their own names, so a
    later triage never overwrites an earlier one; without a tag an existing file is refused."""
    dest = ROOT / "results" / (f"engineer_actions_{tag}.json" if tag else "engineer_actions.json")
    if dest.exists() and llm is None:
        raise SystemExit(f"{dest.relative_to(ROOT)} exists: pass --tag (e.g. r4) so earlier triage is kept")
    left = {k: int(p.get("resubmits_left", 0)) for k, p in packets.items()}
    llm = llm or LLM(session=f"engineer-{tag}" if tag else "engineer")
    rep = llm.ask("engineer", roles.ENGINEER, "FAILED RUNS\n\n" + roles.packet_text(packets), roles.EngineerReport,
                  check=lambda x: roles.check_engineer(x, packets, left))
    out = {"actions": rep.model_dump()["actions"], "resubmits_left": left, "meta": llm.meta()}
    (ROOT / "results").mkdir(exist_ok=True)
    dest.write_text(json.dumps(out, indent=2))
    for a in rep.actions:
        print(f"{a.run_id}: {a.action} - {a.diagnosis}")
    return out


def report(round_no: int, packets: dict[str, dict], llm: LLM | None = None, scope: str = "exploratory") -> dict:
    """Round summary: facts and ranking from code, prose from the Reporter, numbers checked twice."""
    from agents import reporting
    from agents.review import REVIEWS
    verdicts = reporting.round_verdicts(round_no, REVIEWS)
    if not verdicts:
        raise SystemExit(f"no reviews for round {round_no} in {REVIEWS}")
    f = reporting.build_facts(verdicts, packets, reporting.load_refs(), reporting.load_labels(), scope=scope)
    llm = llm or LLM(session=f"report-r{round_no}")
    user = reporting.facts_prompt(f) + "\n\nWrite the headline and caveats for this round."
    prose = llm.ask("reporter", roles.REPORTER, user, roles.RoundProse,
                    check=lambda x: reporting.check_prose([x.headline, *x.caveats], f))
    s = reporting.summary(prose.headline, prose.caveats, f, {"round": round_no, **llm.meta()})
    bad = reporting.verify_summary(s, f)
    if bad:
        raise SystemExit("summary failed number verification: " + "; ".join(bad))
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / f"round_{round_no}_summary.json").write_text(json.dumps(s, indent=2, default=float))
    print(s["headline"])
    for c in s["caveats"]:
        print(" -", c)
    return s


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("propose")
    p.add_argument("--k", type=int, default=5)
    e = sub.add_parser("engineer")
    e.add_argument("runs", nargs="*", type=Path)
    e.add_argument("--packets-out", type=Path, help="(CARC) only write packets with log tails, no API")
    e.add_argument("--from-packets", type=Path, help="triage packets built elsewhere")
    e.add_argument("--tag", help="name for this triage (e.g. r4): results/engineer_actions_<tag>.json, logs engineer-<tag>")
    r = sub.add_parser("report")
    r.add_argument("--round", type=int, required=True)
    r.add_argument("--packets", type=Path, required=True, help="the evidence packets reviewed in this round")
    r.add_argument("--scope", choices=["screening", "exploratory", "confirmatory"], default="exploratory")
    a = ap.parse_args(argv)
    if a.cmd == "propose":
        propose(a.k)
    elif a.cmd == "engineer":
        packets = json.loads(a.from_packets.read_text()) if a.from_packets else engineer_packets([r for r in a.runs if r.is_dir()])
        if a.packets_out:
            a.packets_out.parent.mkdir(parents=True, exist_ok=True)
            a.packets_out.write_text(json.dumps(packets, indent=1, default=float))
            print(f"{len(packets)} packets -> {a.packets_out}")
            return
        engineer(packets, tag=a.tag)
    else:
        report(a.round, json.loads(a.packets.read_text()), scope=a.scope)


if __name__ == "__main__":
    main()
