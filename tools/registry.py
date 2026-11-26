"""Run registry (Stage B step 1, requirement A11): data/runs.csv is the single source of truth.

Every run moves  planned -> prechecked -> submitted -> finished -> passed | rejected,
and only along those arrows (a failed precheck goes straight to rejected, and so does a run
that crashed before finishing: its crash.json, written from sacct, gives the reason). Agents and
humans read and write it only through this module.

  python -m tools.registry ingest runs/B_*     # register built runs, check finished ones
  python -m tools.registry status             # one line per run
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data" / "runs.csv"
COLUMNS = ["run_id", "status", "candidate_id", "liquid", "tier", "seed", "round", "n_molecules",
           "protocol_version", "parameter_set", "input_hash", "git_commit", "lammps_version",
           "slurm_job_id", "gpu_hours", "angle_deg", "angle_err_deg", "angle_first_half",
           "angle_second_half", "skeptic_verdict", "reject_reason"]
NEXT = {"planned": {"prechecked", "rejected"}, "prechecked": {"submitted", "rejected"},
        "submitted": {"finished", "rejected"}, "finished": {"passed", "rejected"},
        "passed": set(), "rejected": set()}


class TransitionError(ValueError):
    pass


def load(path: Path = REGISTRY) -> dict[str, dict]:
    if not path.exists():
        return {}
    with open(path, newline="") as fh:
        return {r["run_id"]: r for r in csv.DictReader(fh)}


def save(rows: dict[str, dict], path: Path = REGISTRY) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for r in rows.values():
            w.writerow({k: r.get(k, "") for k in COLUMNS})
    os.replace(tmp, path)  # atomic: a crash never leaves a half-written registry


def plan(rows: dict, run_id: str, **fields) -> dict:
    if run_id in rows:
        raise TransitionError(f"{run_id} is already registered ({rows[run_id]['status']})")
    rows[run_id] = {"run_id": run_id, "status": "planned", **{k: v for k, v in fields.items() if k in COLUMNS}}
    return rows[run_id]


def advance(rows: dict, run_id: str, status: str, **fields) -> dict:
    r = rows[run_id]
    if status not in NEXT[r["status"]]:
        raise TransitionError(f"{run_id}: {r['status']} -> {status} is not allowed")
    r["status"] = status
    r.update({k: v for k, v in fields.items() if k in COLUMNS})
    return r


def _fields_from_run(run: Path) -> dict:
    meta = json.loads((run / "system.json").read_text())
    prov = meta.get("provenance", {})
    return {"candidate_id": meta.get("surface", meta.get("spec", {}).get("name", "")),
            "liquid": meta.get("liquid", "water"), "tier": meta.get("tier", "reference"),
            "seed": meta.get("spec", {}).get("seed", ""), "round": meta.get("round", 0),
            "n_molecules": meta.get("n_liquid_molecules", meta.get("n_water", "")),
            "protocol_version": prov.get("protocol_version", meta.get("protocol", {}).get("name", "")),
            "parameter_set": meta.get("parameter_set", meta.get("lammps", {}).get("parameter_set", "")),
            "input_hash": meta.get("input_hash", ""), "git_commit": prov.get("git_commit", "")}


def crash_reason(c: dict) -> str:
    """A run that died before LAMMPS finished: Slurm's verdict plus whether LAMMPS said why."""
    why = "LAMMPS ERROR line" if c.get("lammps_error") else "no LAMMPS error"
    return f"crashed: Slurm {c.get('state', '?')} exit {c.get('exit_code', '?')} after {c.get('elapsed', '?')}, {why}"


def ingest(runs: list[Path], path: Path = REGISTRY) -> dict:
    """Register built runs and walk finished ones through the automatic checks."""
    from tools.checks import run_checks
    from tools.provenance import lammps_version
    rows = load(path)
    for run in runs:
        rid = run.name
        if rid not in rows:
            plan(rows, rid, **_fields_from_run(run))
        r = rows[rid]
        pc = run / "precheck.json"
        if r["status"] == "planned" and pc.exists():
            ok = json.loads(pc.read_text()).get("passed")
            advance(rows, rid, "prechecked" if ok else "rejected", **({} if ok else {"reject_reason": "precheck"}))
        timing = run / "timing.json"
        if r["status"] == "prechecked" and (timing.exists() or (run / "log.lammps").exists()):
            advance(rows, rid, "submitted")
        crash = run / "crash.json"
        if r["status"] == "submitted" and not timing.exists() and crash.exists():
            c = json.loads(crash.read_text())   # written by tools.slurm collect from sacct
            advance(rows, rid, "rejected", slurm_job_id=c.get("slurm_job_id", ""),
                    gpu_hours=round(float(c.get("gpu_hours", 0)), 3), reject_reason=crash_reason(c))
        if r["status"] == "submitted" and timing.exists():
            t = json.loads(timing.read_text())
            advance(rows, rid, "finished", slurm_job_id=t.get("slurm_job_id", ""),
                    gpu_hours=round(float(t.get("gpu_hours", 0)), 3), lammps_version=lammps_version(run) or "")
        if r["status"] == "finished":
            out = run_checks(run)
            (run / "checks.json").write_text(json.dumps(out, indent=2, default=float))
            ang = out.get("angle", {})
            advance(rows, rid, "passed" if out["verdict"] == "pass" else "rejected",
                    skeptic_verdict=out["verdict"], reject_reason=";".join(out["reasons"]),
                    **{k: round(float(v), 2) for k, v in ang.items()})
    save(rows, path)
    return rows


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("ingest")
    i.add_argument("runs", nargs="+", type=Path)
    sub.add_parser("status")
    a = p.parse_args(argv)
    rows = ingest([r for r in a.runs if r.is_dir()]) if a.cmd == "ingest" else load()
    for r in rows.values():
        print(f"{r['run_id']:16s} {r['status']:10s} {r.get('angle_deg', ''):>7}  {r.get('reject_reason', '')}")


if __name__ == "__main__":
    main()
