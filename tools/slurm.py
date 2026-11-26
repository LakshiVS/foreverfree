"""Submit, poll and collect Slurm job arrays on CARC (Stage B, requirement A10).

Light commands only, safe on a login node: sbatch, sacct and the run checks.
Every submission is logged in data/jobs.csv; every run's state lives in data/runs.csv.

  python -m tools.slurm submit runs/S_grid.txt --time 08:00:00   # one array task per line
  python -m tools.slurm poll 14512345                             # counts by state
  python -m tools.slurm collect runs/S_grid.txt                   # checks + registry; crashes from sacct
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import json
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JOBS = ROOT / "data" / "jobs.csv"
ARRAY_SCRIPT = "sims/slurm/aa_array.slurm"
MAX_CONCURRENT = 33  # CARC QOS allows 36 GPUs per user; leave 3 for other jobs


def read_list(list_file: Path) -> list[str]:
    lines = [l.strip() for l in (ROOT / list_file).read_text().splitlines() if l.strip()]
    missing = [l for l in lines if not (ROOT / l / "in.lammps").exists()]
    if missing:
        raise SystemExit(f"not built: {missing}")
    return lines


def submit(list_file: Path, time: str = "08:00:00", dry_run: bool = False, gpu_type: str | None = None) -> str:
    runs = read_list(list_file)
    done = [r for r in runs if (ROOT / r / "log.lammps").exists()]
    if done:
        raise SystemExit(f"already started, never resubmit in place: {done}")
    cmd = ["sbatch", "--parsable", f"--time={time}", f"--array=0-{len(runs) - 1}%{MAX_CONCURRENT}"]
    if gpu_type:  # overrides the script's --gres=gpu:1, e.g. to keep runs off a suspect GPU model
        cmd.append(f"--gres=gpu:{gpu_type}:1")
    cmd += [ARRAY_SCRIPT, str(list_file)]
    if dry_run:
        print(" ".join(cmd))
        return ""
    job = subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip().split(";")[0]
    new = not JOBS.exists()
    with open(JOBS, "a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["job_id", "list", "n_runs", "time_limit", "submitted_utc"])
        w.writerow([job, str(list_file), len(runs), time,
                    _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")])
    print(f"submitted {job}: {len(runs)} runs from {list_file}")
    return job


def poll(job: str) -> Counter:
    out = subprocess.run(["sacct", "-j", job, "-X", "-n", "-P", "--format=JobID,State,Elapsed"],
                         check=True, capture_output=True, text=True).stdout
    states = Counter(l.split("|")[1].split()[0] for l in out.splitlines() if l.strip())
    print(job, dict(states))
    return states


FAILED_STATES = {"FAILED", "TIMEOUT", "CANCELLED", "OUT_OF_MEMORY", "NODE_FAIL", "PREEMPTED", "BOOT_FAIL", "DEADLINE"}


def job_for(list_file: Path) -> str | None:
    """The most recent array job submitted for this list (data/jobs.csv)."""
    if not JOBS.exists():
        return None
    with open(JOBS, newline="") as fh:
        jobs = [r["job_id"] for r in csv.DictReader(fh) if r["list"] == str(list_file)]
    return jobs[-1] if jobs else None


def _hours(elapsed: str) -> float:
    days, _, hms = elapsed.rpartition("-")
    h, m, s = (int(x) for x in hms.split(":"))
    return (int(days or 0) * 24 + h) + m / 60 + s / 3600


def crash_record(run: Path, task_id: str, sacct_line: str) -> dict | None:
    """crash.json content for a run whose array task ended badly before LAMMPS finished, else None."""
    log = run / "log.lammps"
    text = log.read_text(errors="replace") if log.exists() else ""
    if (run / "timing.json").exists() or "FOREVERFREE_RUN_COMPLETE" in text:
        return None
    state, exit_code, elapsed, node = (sacct_line.split("|") + ["", "", "", ""])[:4]
    state = state.split()[0] if state else ""
    if state not in FAILED_STATES:
        return None
    return {"slurm_job_id": task_id, "state": state, "exit_code": exit_code, "elapsed": elapsed,
            "node": node, "gpu_hours": _hours(elapsed) if elapsed else 0.0,
            "lammps_error": any(l.startswith("ERROR") for l in text.splitlines())}


def mark_crashes(list_file: Path, runs: list[Path]) -> int:
    """Ask sacct about every run that has not finished; write crash.json for the ones that died."""
    job = job_for(list_file)
    if not job:
        return 0
    n = 0
    for i, run in enumerate(runs):
        if (run / "crash.json").exists() or (run / "timing.json").exists():
            continue
        task = f"{job}_{i}"
        out = subprocess.run(["sacct", "-j", task, "-X", "-n", "-P", "--format=State,ExitCode,Elapsed,NodeList"],
                             capture_output=True, text=True).stdout.strip().splitlines()
        rec = crash_record(run, task, out[0]) if out else None
        if rec:
            (run / "crash.json").write_text(json.dumps(rec, indent=2))
            n += 1
    return n


def collect(list_file: Path) -> None:
    from tools.registry import ingest
    runs = [ROOT / r for r in read_list(list_file)]
    n = mark_crashes(list_file, runs)
    if n:
        print(f"{n} crashed runs recorded from sacct")
    rows = ingest(runs)
    for r in runs:
        row = rows[r.name]
        print(f"{r.name:24s} {row['status']:10s} {row.get('angle_deg', ''):>7}  {row.get('reject_reason', '')}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("submit")
    s.add_argument("list_file", type=Path)
    s.add_argument("--time", default="08:00:00")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--gpu-type", help="request one GPU model, e.g. v100")
    p = sub.add_parser("poll")
    p.add_argument("job")
    c = sub.add_parser("collect")
    c.add_argument("list_file", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "submit":
        submit(a.list_file, a.time, a.dry_run, a.gpu_type)
    elif a.cmd == "poll":
        poll(a.job)
    else:
        collect(a.list_file)


if __name__ == "__main__":
    main()
