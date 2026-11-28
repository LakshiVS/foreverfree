"""PROTOCOL 0.4.7: re-measure every passed water run with a second surface-plane convention.

Primary convention (unchanged everywhere else): the plane is the mean height of the outermost
coating atoms. Second convention: the height at which water-oxygen density in the droplet core
(|x - centre| < 12 A, all production frames) first reaches half the bulk value. The circle fit,
frames and boundary rule are the same; only the plane moves. Exploratory; no new MD.

  (CARC, compute node) python -m tools.plane_check --workers 16     # results/plane_check.json
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BULK, CORE_A = 0.03343, 12.0
EDGES = np.arange(-14.0, 20.0 + 1e-9, 0.25)


def core_profile(frames, box, z0: float) -> np.ndarray:
    """Water-O density in the droplet core relative to bulk, in 0.25 A bins of z - z0."""
    lx, ly = box[0, 1] - box[0, 0], box[1, 1] - box[1, 0]
    h = np.zeros(len(EDGES) - 1)
    for f in frames:
        x, z = f[:, 0], f[:, 1] - z0
        ang = 2 * np.pi * (x - box[0, 0]) / lx
        cx = box[0, 0] + lx * (np.arctan2(np.sin(ang).mean(), np.cos(ang).mean()) % (2 * np.pi)) / (2 * np.pi)
        dx = (x - cx + lx / 2) % lx - lx / 2
        h += np.histogram(z[np.abs(dx) < CORE_A], EDGES)[0]
    dz = EDGES[1] - EDGES[0]
    return h / (len(frames) * 2 * CORE_A * ly * dz) / BULK


def one(run_id: str) -> dict:
    from tools.contact_angle import liquid_dump, load_xz, measure, surface_height
    from tools.density_profile import crossing
    run = ROOT / "runs" / run_id
    try:
        frames, box, _ = load_xz(liquid_dump(run))
        lx, ly = box[0, 1] - box[0, 0], box[1, 1] - box[1, 0]
        z0 = surface_height(run / "dump_surface.lammpstrj")
        z = 0.5 * (EDGES[1:] + EDGES[:-1])
        gap = crossing(z, core_profile(frames, box, z0))
        fx, fz = [f[:, 0] for f in frames], [f[:, 1] for f in frames]
        a0 = measure(fx, fz, lx, ly, z0).angle_deg
        a1 = measure(fx, fz, lx, ly, z0 + gap).angle_deg if gap is not None else float("nan")
        return {"run": run_id, "gap_A": gap, "angle_primary_deg": a0, "angle_halfdensity_deg": a1}
    except Exception as e:  # one unreadable run must not stop the rest; it is listed, never dropped silently
        return {"run": run_id, "error": str(e)}


def passed_water_runs() -> dict[str, dict]:
    rows = csv.DictReader(open(ROOT / "data" / "runs.csv"))
    return {r["run_id"]: r for r in rows if r["status"] == "passed" and r["liquid"] in ("water", "")
            and r["run_id"].startswith(("S_", "B_"))}


def _ols(points):
    X = np.array([[1.0, n, d, n * d] for n, d, _ in points])
    y = np.array([a for *_, a in points])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    dof = len(y) - 4
    se = np.sqrt(np.diag(resid @ resid / dof * np.linalg.inv(X.T @ X)))
    from scipy import stats
    half = stats.t.ppf(0.975, dof) * se
    names = ["intercept (C12, 3.5/nm2)", "per carbon", "per chain/nm2", "carbon x density"]
    return {k: {"estimate": float(b), "ci95": [float(b - h), float(b + h)]} for k, b, h in zip(names, beta, half)}


def summarise(res: dict[str, dict]) -> dict:
    from sims.analysis import CH3, F8H, RES, candidates, classify, table, welch
    t = table()
    fin = json.loads((RES / "finalists.json").read_text())["finalists"]
    out = {"note": "PROTOCOL 0.4.7, exploratory. Primary results keep the end-group plane; this repeats them with "
                   "the plane at the water half-density height.", "runs": res, "by_candidate": {}}
    for key in ("angle_primary_deg", "angle_halfdensity_deg"):
        vals = {c: [res[r][key] for r in v["runs"] if r in res and math.isfinite(res[r].get(key, float("nan")))]
                for c, v in t.items()}
        gaps = {c: [res[r]["gap_A"] for r in v["runs"] if r in res and res[r].get("gap_A") is not None] for c, v in t.items()}
        block = {}
        if len(vals.get(F8H, [])) > 1 and len(vals.get(CH3, [])) > 1:
            block["f8h_minus_ch3"] = welch(vals[F8H], vals[CH3])
        pts = []
        for c, v in (candidates(t) | {CH3: t[CH3]}).items():
            n, d = float(v["chain_length"]) - 12, float(v["grafting_density_per_nm2"]) - 3.5
            pts += [(n, d, a) for a in vals[c]]
        block["trend"] = _ols(pts)
        st2 = {}
        for c in fin:
            fresh = [res[r][key] for r in t[c]["runs"] if r in res and int(r.rsplit("_s", 1)[1]) % 100 >= 4
                     and math.isfinite(res[r].get(key, float("nan")))]
            if len(fresh) >= 2:
                st2[c] = {ref: classify(fresh, vals[ref])["call"] for ref in (F8H, CH3)}
        block["stage2_calls"] = st2
        out[key] = block
        for c in t:
            out["by_candidate"].setdefault(c, {})[key] = float(np.mean(vals[c])) if vals[c] else None
            out["by_candidate"][c]["gap_A_mean"] = float(np.mean(gaps[c])) if gaps[c] else None
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(argv)
    ids = sorted(passed_water_runs())
    with Pool(a.workers) as p:
        res = {r["run"]: r for r in p.map(one, ids)}
    bad = [k for k, v in res.items() if "error" in v]
    out = summarise({k: v for k, v in res.items() if "error" not in v})
    out["errors"] = {k: res[k]["error"] for k in bad}
    (ROOT / "results" / "plane_check.json").write_text(json.dumps(out, indent=2, default=float))
    for key in ("angle_primary_deg", "angle_halfdensity_deg"):
        b = out[key]
        print(key, "F8H2-CH3", {k: round(v, 2) if isinstance(v, float) else v for k, v in b.get("f8h_minus_ch3", {}).items() if k in ("diff", "p")},
              "per chain/nm2", b["trend"]["per chain/nm2"], "stage2", b["stage2_calls"])
    print(f"{len(res)} runs, {len(bad)} errors")


if __name__ == "__main__":
    main()
