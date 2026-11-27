"""Verification of finished runs and of claims: automatic checks, then Prosecutor, then Judge.

Each item (a run or a written claim) becomes an evidence packet: plain numbers from the run's
files and check results, nothing interpreted. Three set-ups can review the same items, for the
fault-injection study (PROTOCOL 0.4, section 8):

  checks      accept iff every automatic check passed (claims have no checks: accepted)
  prosecutor  checks, and reject on any major objection
  full        checks, Prosecutor, then the Judge decides; code never lets a failed check through
  judge       checks, then the Judge alone (no Prosecutor): the ablation set-up of PROTOCOL 9.2

  python -m agents.review runs/S_alk_c08_d46_s1 runs/...     # full review, data/reviews.csv
  (CARC) python -m agents.review runs/B_* --packets-out data/packets/B.json   # packets only, no agents
  python -m agents.review --from-packets data/packets/B.json --round 0        # review here
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEWS = ROOT / "data" / "reviews.csv"


def atom_counts(run: Path, type_ids: dict[str, int]) -> dict[str, int]:
    names = {v: k for k, v in type_ids.items()}
    counts: Counter = Counter()
    section = None
    with open(run / "system.data") as fh:
        for line in fh:
            s = line.split("#")[0].strip()
            if not s:
                continue
            if s[0].isalpha():
                section = s.split()[0]
                continue
            if section == "Atoms":
                counts[names[int(s.split()[2])]] += 1
    return dict(sorted(counts.items()))


def run_packet(run: Path) -> dict:
    meta = json.loads((run / "system.json").read_text())
    checks = json.loads((run / "checks.json").read_text()) if (run / "checks.json").exists() else None
    spec = meta.get("spec", {})
    p = {"kind": "simulation run", "run_id": run.name,
         "checks_verdict": checks["verdict"] if checks else "missing",
         "checks_reasons": checks["reasons"] if checks else ["no check results"],
         "checks": {k: {"passed": v["passed"], "value": v["value"], "limit": v["limit"]}
                    for k, v in (checks or {}).get("checks", {}).items()},
         "angle": (checks or {}).get("angle", {}),
         "system": {"surface": meta.get("surface"), "liquid": meta.get("liquid", "water"),
                    "spec": {k: spec.get(k) for k in ("n_ch2", "n_fluoro", "density_per_nm2", "seed")},
                    "n_chains": meta.get("n_chains"), "actual_density_per_nm2": meta.get("actual_density_per_nm2"),
                    "atom_counts": atom_counts(run, meta["lammps"]["atom_types"]),
                    "parameter_set": meta.get("parameter_set"),
                    "protocol_version": meta.get("provenance", {}).get("protocol_version"),
                    "hf_scale": meta.get("hf_scale", 1.0)}}
    if (run / "timing.json").exists():
        p["timing"] = json.loads((run / "timing.json").read_text())
    p["replacement"] = replacement_history(run.name)
    return p


def replacement_history(run_id: str, runs_csv: Path | None = None) -> dict:
    """PROTOCOL 0.4.1 item 1, from data/runs.csv: is this run a replacement (seed 100 + s), and if not,
    has its one replacement already been made and how did it end. A replacement is never replaced."""
    from tools.registry import REGISTRY, load
    rows = load(runs_csv or REGISTRY)
    base, _, seed = run_id.rpartition("_s")
    if not seed.isdigit():
        return {"is_replacement": False, "replacement_run": None, "replacement_status": "n/a",
                "replacements_left": 0}
    if int(seed) > 100:
        return {"is_replacement": True, "replaces": f"{base}_s{int(seed) - 100}", "replacements_left": 0}
    rid = f"{base}_s{100 + int(seed)}"
    r = rows.get(rid)
    return {"is_replacement": False, "replacement_run": rid if r else None,
            "replacement_status": (r["status"] + (f" ({r['reject_reason']})" if r.get("reject_reason") else "")) if r else "none",
            "replacements_left": 0 if r else 1}


def review(packets: dict[str, dict], mode: str, llm=None) -> dict[str, dict]:
    from agents import roles   # agent code is imported only when an agent runs (not needed on CARC)
    out = {}
    for k, p in packets.items():
        ok = p.get("checks_verdict") in ("pass", "n/a")
        out[k] = {"checks": p.get("checks_verdict"), "final": "accept" if ok else "reject",
                  "reason": "automatic checks" + ("" if ok else ": " + ",".join(p.get("checks_reasons", [])))}
    if mode == "checks":
        return out
    text = roles.packet_text(packets)
    if mode == "judge":
        user = ("EVIDENCE PACKETS\n\n" + text + "\n\nPROSECUTOR'S OBJECTIONS\n"
                "(none: no Prosecutor reviewed these items; decide from the evidence and the checks)")
        return _judge(out, packets, user, llm)
    brief = llm.ask("prosecutor", roles.PROSECUTOR, "EVIDENCE PACKETS\n\n" + text, roles.ProsecutorBrief,
                    check=lambda b: roles.check_prosecutor(b, packets))
    by_item: dict[str, list] = {k: [] for k in packets}
    for o in brief.objections:
        by_item[o.item_id].append(o.model_dump())
    for k in packets:
        out[k]["objections"] = by_item[k]
    if mode == "prosecutor":
        for k in packets:
            major = [o for o in by_item[k] if o["severity"] == "major"]
            if out[k]["final"] == "accept" and major:
                out[k].update(final="reject", reason="prosecutor: " + major[0]["claim"])
        return out
    user = ("EVIDENCE PACKETS\n\n" + text + "\n\nPROSECUTOR'S OBJECTIONS\n"
            + json.dumps(by_item, indent=1))
    return _judge(out, packets, user, llm)


def _judge(out: dict, packets: dict, user: str, llm) -> dict:
    from agents import roles
    ruling = llm.ask("judge", roles.JUDGE, user, roles.JudgeRuling, check=lambda r: roles.check_judge(r, packets))
    for v in ruling.verdicts:
        o = out[v.item_id]
        # check_judge already refuses an accept of a failed run; this keeps code as the last word
        final = "reject" if v.verdict == "accept" and o["final"] == "reject" else v.verdict
        o.update(judge=v.verdict, final=final, reason=f"judge: {v.reason} [{', '.join(v.deciding_evidence)}]")
    return out


def save(results: dict[str, dict], round_no: int, mode: str) -> None:
    new = not REVIEWS.exists()
    with open(REVIEWS, "a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["item_id", "round", "mode", "checks", "n_objections", "n_major", "judge", "final", "reason"])
        for k, r in results.items():
            obj = r.get("objections", [])
            w.writerow([k, round_no, mode, r["checks"], len(obj), sum(o["severity"] == "major" for o in obj),
                        r.get("judge", ""), r["final"], r["reason"]])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="*", type=Path)
    ap.add_argument("--packets-out", type=Path, help="only write evidence packets (no API needed)")
    ap.add_argument("--from-packets", type=Path, help="review packets built elsewhere")
    ap.add_argument("--mode", choices=["checks", "prosecutor", "judge", "full"], default="full")
    ap.add_argument("--round", type=int, default=0)
    a = ap.parse_args(argv)
    if a.from_packets:
        packets = json.loads(a.from_packets.read_text())
    else:
        packets = {r.name: run_packet(r) for r in a.runs if r.is_dir()}
    if a.packets_out:
        a.packets_out.parent.mkdir(parents=True, exist_ok=True)
        a.packets_out.write_text(json.dumps(packets, indent=1, default=float))
        print(f"{len(packets)} packets -> {a.packets_out}")
        return
    from agents.llm import LLM
    llm = None if a.mode == "checks" else LLM(session=f"review-r{a.round}")
    res = review(packets, a.mode, llm)
    save(res, a.round, a.mode)
    for k, r in res.items():
        print(f"{k:26s} checks {r['checks']:7s} objections {len(r.get('objections', []))}  -> {r['final']}: {r['reason'][:90]}")


if __name__ == "__main__":
    main()
