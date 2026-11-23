"""Stage A analysis: replica statistics (water, all-atom) and the frozen mW held-out test.

Implements PROTOCOL.md v0.2 exactly:
  * unit of evidence = one independent seed; per-surface mean, SE and 95% CI (t);
  * pairwise differences with Welch's t, "resolved" = 95% CI excludes zero;
  * mW test on held-out H1-H4: Spearman >= 0.8 over the 6 surfaces, mean |error|
    <= 3 deg over H1-H4, and ordering preserved for every resolved all-atom pair.

  python -m sims.stage_a_analysis            # protocol 0.2 water: gate_* + A_*, results/stage_a.json
  python -m sims.stage_a_analysis --prefix B # protocol 0.3 water references: results/stage_a_B.json
  python -m sims.stage_a_analysis --prefix H # protocol 0.3 hexadecane droplets: results/stage_a_H.json
"""
from __future__ import annotations

import itertools
import json
import math
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
SURFACES = ["ch3", "f8h", "cf3", "c8", "ch3lo", "f6h"]
HELD_OUT = ["cf3", "c8", "ch3lo", "f6h"]  # H1-H4
LABEL = {"ch3": "CH3", "f8h": "F8H2", "cf3": "CF3-cap (H1)", "c8": "C8 (H2)",
         "ch3lo": "CH3 3.5/nm2 (H3)", "f6h": "F6H2 (H4)"}


def measure_run(d: Path) -> dict | None:
    from tools.contact_angle import analyse, liquid_dump, load_xz, surface_height
    if not (d / "log.lammps").exists() or "FOREVERFREE_RUN_COMPLETE" not in (d / "log.lammps").read_text():
        return None
    cache = d / "contact_angle.json"
    if cache.exists():
        res = json.loads(cache.read_text())
    else:
        frames, box, _ = load_xz(liquid_dump(d))
        lx, ly = box[0, 1] - box[0, 0], box[1, 1] - box[1, 0]
        z0 = surface_height(d / "dump_surface.lammpstrj")
        res = analyse([f[:, 0] for f in frames], [f[:, 1] for f in frames], lx, ly, z0)
        cache.write_text(json.dumps(res, indent=2))
    t = d / "temperature.dat"
    if t.exists():  # last column is the water temperature in both templates
        temps = [float(l.split()[-1]) for l in t.read_text().splitlines() if l and not l.startswith("#")]
        res["mean_T"] = float(np.mean(temps))
    return res


PREFIX = None


def all_atom_runs(surf: str) -> list[Path]:
    if PREFIX:
        return sorted((ROOT / "runs").glob(f"{PREFIX}_{surf}_s*"))
    runs = sorted((ROOT / "runs").glob(f"A_{surf}_s*"))
    gate = ROOT / "runs" / f"gate_{surf}"
    return ([gate] if gate.exists() else []) + runs


def summarise(values: list[float]) -> dict:
    v = np.array(values, float)
    n = len(v)
    se = float(v.std(ddof=1) / math.sqrt(n)) if n > 1 else float("nan")
    half = float(stats.t.ppf(0.975, n - 1) * se) if n > 1 else float("nan")
    return {"n": n, "mean": float(v.mean()), "sd": float(v.std(ddof=1)) if n > 1 else float("nan"),
            "se": se, "ci95": [float(v.mean() - half), float(v.mean() + half)], "values": v.tolist()}


def welch(a: list[float], b: list[float]) -> dict:
    a, b = np.array(a, float), np.array(b, float)
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    diff, se = a.mean() - b.mean(), math.sqrt(va + vb)
    dof = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    half = stats.t.ppf(0.975, dof) * se
    p = 2 * stats.t.sf(abs(diff) / se, dof)
    return {"diff": float(diff), "ci95": [float(diff - half), float(diff + half)], "dof": float(dof),
            "p": float(p), "resolved": bool(diff - half > 0 or diff + half < 0)}


def main(argv=None):
    import argparse
    global PREFIX
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--prefix", help="run-name prefix (B, H, ...); default: gate_* + A_*")
    PREFIX = ap.parse_args(argv).prefix
    out = {"protocol": "0.2", "all_atom": {}, "runs": {}, "mw": {}}
    aa = {}
    for s in SURFACES:
        vals = []
        for d in all_atom_runs(s):
            r = measure_run(d)
            if r is None:
                continue
            out["runs"][d.name] = {k: r.get(k) for k in ("angle_deg", "angle_err_deg", "angle_first_half",
                                                          "angle_second_half", "mean_T")}
            vals.append(r["angle_deg"])
        aa[s] = vals
        if vals:
            out["all_atom"][s] = summarise(vals)
    pairs = {}
    for a, b in itertools.combinations(SURFACES, 2):
        if len(aa[a]) >= 2 and len(aa[b]) >= 2:
            pairs[f"{a}-{b}"] = welch(aa[a], aa[b])
    out["all_atom_pairs"] = pairs

    # mW at the fitted eps_scale, 3 seeds per surface
    mw = {}
    for s in SURFACES:
        vals = []
        for d in ([] if PREFIX else sorted((ROOT / "runs").glob(f"v4h_{s}_s*"))):
            r = measure_run(d)
            if r is None:
                continue
            out["runs"][d.name] = {k: r.get(k) for k in ("angle_deg", "angle_err_deg", "angle_first_half",
                                                          "angle_second_half", "mean_T")}
            vals.append(r["angle_deg"])
        mw[s] = vals
        if vals:
            out["mw"][s] = summarise(vals)

    have = [s for s in SURFACES if aa[s] and mw[s]]
    test = {"surfaces_used": have}
    if all(s in have for s in HELD_OUT) and len(have) == 6:
        x = [out["all_atom"][s]["mean"] for s in have]
        y = [out["mw"][s]["mean"] for s in have]
        rho = float(stats.spearmanr(x, y).statistic)
        mae = float(np.mean([abs(out["mw"][s]["mean"] - out["all_atom"][s]["mean"]) for s in HELD_OUT]))
        order = {}
        for key, p in pairs.items():
            if not p["resolved"]:
                continue
            a, b = key.split("-")
            mw_diff = out["mw"][a]["mean"] - out["mw"][b]["mean"]
            order[key] = {"all_atom_diff": p["diff"], "mw_diff": mw_diff,
                          "preserved": bool(np.sign(mw_diff) == np.sign(p["diff"]))}
        test.update(spearman=rho, spearman_pass=rho >= 0.8, mae_heldout_deg=mae, mae_pass=mae <= 3.0,
                    ordering=order, ordering_pass=all(v["preserved"] for v in order.values()),
                    f8h_ch3_resolved=pairs.get("ch3-f8h", {}).get("resolved"))
        test["mw_validated"] = bool(test["spearman_pass"] and test["mae_pass"] and test["ordering_pass"])
    else:
        test["mw_validated"] = None
        test["note"] = "held-out set incomplete; not evaluated"
    out["mw_test"] = test

    dens = ROOT / "runs" / "hex_bulk"
    if (dens / "density.dat").exists():
        from tools.hexadecane import density_result
        out["hexadecane_bulk"] = density_result(dens)

    (ROOT / "results").mkdir(exist_ok=True)
    out["prefix"] = PREFIX
    name = f"stage_a_{PREFIX}.json" if PREFIX else "stage_a.json"
    (ROOT / "results" / name).write_text(json.dumps(out, indent=2))

    print("ALL-ATOM WATER (seeds; mean, 95% CI)")
    for s, v in out["all_atom"].items():
        print(f"  {LABEL[s]:18s} n={v['n']}  {v['mean']:6.1f}  [{v['ci95'][0]:.1f}, {v['ci95'][1]:.1f}]  "
              f"sd {v['sd']:.1f}  vals {', '.join(f'{x:.1f}' for x in v['values'])}")
    print("PAIRS (a - b, Welch 95% CI)")
    for k, p in pairs.items():
        print(f"  {k:12s} {p['diff']:+6.1f}  [{p['ci95'][0]:+.1f}, {p['ci95'][1]:+.1f}]  p={p['p']:.3f}"
              f"  {'RESOLVED' if p['resolved'] else ''}")
    print("mW at fitted eps_scale")
    for s, v in out["mw"].items():
        print(f"  {LABEL[s]:18s} n={v['n']}  {v['mean']:6.1f}  sd {v['sd']:.1f}")
    print("mW TEST", json.dumps({k: v for k, v in test.items() if k != "ordering"}))
    for k, v in test.get("ordering", {}).items():
        print(f"  order {k}: AA {v['all_atom_diff']:+.1f} mW {v['mw_diff']:+.1f} {'ok' if v['preserved'] else 'FLIPPED'}")
    if "hexadecane_bulk" in out:
        print("HEXADECANE", json.dumps(out["hexadecane_bulk"]))
    bad = {k: v for k, v in out["runs"].items()
           if v.get("mean_T") and abs(v["mean_T"] - 300) > 5
           or abs((v.get("angle_first_half") or 0) - (v.get("angle_second_half") or 0)) >= 5}
    print("RUN CHECKS (T within 5 K, halves within 5 deg): ", "all pass" if not bad else bad)


if __name__ == "__main__":
    main()
