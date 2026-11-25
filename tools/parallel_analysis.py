"""Parallel analysis speed-up: contact-angle measurement of many runs on 1..N CPU processes.

Each run's angle is re-measured from its raw trajectory (the same code as the checks), so the
work is independent per run and spreads across processes (multiprocessing, one run per task).
Run on a compute node:  python -m tools.parallel_analysis runs/S_*_s1 runs/B_* --procs 1 2 4 8 16
Writes results/analysis_speedup.json (plotted with the scaling study).
"""
from __future__ import annotations

import argparse
import json
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def angle_of(run: str) -> float:
    from tools.checks import measure
    res, *_ = measure(Path(run))
    return float(res["angle_deg"])


def timed(runs: list[str], procs: int) -> tuple[float, list[float]]:
    t0 = time.perf_counter()
    if procs == 1:
        out = [angle_of(r) for r in runs]
    else:
        with Pool(procs) as pool:
            out = pool.map(angle_of, runs, chunksize=1)
    return time.perf_counter() - t0, out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--procs", nargs="+", type=int, default=[1, 2, 4, 8, 16])
    a = ap.parse_args(argv)
    runs = [r for r in a.runs if (Path(r) / "dump_surface.lammpstrj").exists()]
    rows, ref = [], None
    for p in a.procs:
        wall, angles = timed(runs, p)
        ref = ref or angles
        same = max(abs(x - y) for x, y in zip(angles, ref)) < 1e-9   # parallel gives identical numbers
        rows.append({"procs": p, "wall_s": wall, "identical_results": bool(same)})
        print(f"{p:3d} processes: {wall:7.1f} s  identical={same}")
    for r in rows:
        r["speedup"] = rows[0]["wall_s"] / r["wall_s"]
        r["efficiency"] = r["speedup"] / r["procs"]
    out = {"n_runs": len(runs), "task": "contact-angle measurement from raw trajectories", "rows": rows}
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "analysis_speedup.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
