"""The live agent round on real cluster jobs (PROTOCOL 0.4, section 8), one step per command.

Agents run here (where the API key is); the cluster only ever runs Python that builds and submits.
Decisions travel through git: commit here, `git pull` on CARC, build and submit there.

  python -m agents.live propose --k 5                 # Scientist -> data/candidates_live.csv
      (CARC) python -m sims.screen build <ids> --round 3 --list runs/S_live.txt
      (CARC) python -m tools.slurm submit runs/S_live.txt
  python -m agents.review runs/S_live_* --round 3     # checks -> Prosecutor -> Judge
  python -m agents.live engineer runs/<failed> ...    # Engineer triage of failed runs
  python -m agents.live report --round 3              # Reporter summary of accepted results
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
    (ROOT / "results" / "live_proposals.json").write_text(json.dumps(out.model_dump(), indent=2))
    print("hypothesis:", out.hypothesis)
    for cid, q in zip(ids, out.proposals):
        print(f"  {cid}: {q.reason}")
    return ids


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
        p["log_tail"] = log.read_text().splitlines()[-25:] if log.exists() else ["no log.lammps"]
        p["stdout_tail"] = out.read_text().splitlines()[-3:] if out.exists() else ["no stdout.txt"]
        p["gpu"] = gpu_of(r)
        p["grid_runs_by_gpu_and_status"] = by_gpu
        base, seed = r.name.rsplit("_s", 1)  # PROTOCOL 7: one replacement per failed run, seed 100 + s
        p["resubmits_left"] = 0 if int(seed) >= 101 or (r.parent / f"{base}_s{100 + int(seed)}").exists() else 1
        packets[r.name] = p
    return packets


def engineer(runs: list[Path], packets_out: Path | None = None, from_packets: Path | None = None) -> None:
    if from_packets:
        packets = json.loads(from_packets.read_text())
    else:
        packets = engineer_packets(runs)
    if packets_out:
        packets_out.write_text(json.dumps(packets, indent=1, default=str))
        print(f"{len(packets)} packets -> {packets_out}")
        return
    left = {n: int(p["resubmits_left"]) for n, p in packets.items()}
    llm = LLM(session="engineer")
    rep = llm.ask("engineer", roles.ENGINEER, "FAILED RUNS\n\n" + roles.packet_text(packets), roles.EngineerReport,
                  check=lambda x: roles.check_engineer(x, list(packets), left))
    out = ROOT / "results" / "engineer_actions.json"
    out.write_text(json.dumps(rep.model_dump(), indent=2))
    for a in rep.actions:
        print(f"{a.run_id}: {a.action} - {a.diagnosis}")


def report(round_no: int) -> None:
    from agents.review import REVIEWS
    table = json.loads((ROOT / "results" / "screen_table.json").read_text())
    rows = list(csv.DictReader(open(REVIEWS))) if REVIEWS.exists() else []
    rejected = sum(1 for r in rows if r["round"] == str(round_no) and r["final"] != "accept")
    accepted = sorted(table)
    llm = LLM(session=f"report-r{round_no}")
    user = f"ACCEPTED RESULTS\n{grid_text()}\n\nRejected runs this round: {rejected}"
    s = llm.ask("reporter", roles.REPORTER, user, roles.RoundSummary,
                check=lambda x: roles.check_reporter(x, accepted, rejected))
    (ROOT / "results" / f"round_{round_no}_summary.json").write_text(json.dumps(s.model_dump(), indent=2))
    print(s.headline)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("propose")
    p.add_argument("--k", type=int, default=5)
    e = sub.add_parser("engineer")
    e.add_argument("runs", nargs="*", type=Path)
    e.add_argument("--packets-out", type=Path)
    e.add_argument("--from-packets", type=Path)
    r = sub.add_parser("report")
    r.add_argument("--round", type=int, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "propose":
        propose(a.k)
    elif a.cmd == "engineer":
        engineer(a.runs, a.packets_out, a.from_packets)
    else:
        report(a.round)


if __name__ == "__main__":
    main()
