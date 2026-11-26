"""Water screening of the candidate catalogue (PROTOCOL 0.4, section 7).

Every candidate is a row of data/candidates.csv; this builds its all-atom water droplets
(same settings as the protocol 0.3 references), one directory per seed, and summarises
the passed runs per candidate. Python builds everything (A10); agents only pick candidate ids.

  python -m sims.screen build alk_c08_d46 alk_c16_d25 --seeds 1 2 3 --round 1 --list runs/S_r1.txt
  python -m sims.screen grid --seeds 1 2 3 --list runs/S_grid.txt     # every candidate not yet built
  python -m sims.screen table                                          # results/screen_table.json
"""
from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "data" / "candidates.csv"
# protocol 0.3 reference runs already measured, under their registry candidate ids
ALIASES = {"ch3": "alk_c12_d46", "f8h": "ref_f8h", "cf3": "ref_cf3"}


LIVE = ROOT / "data" / "candidates_live.csv"   # agent proposals (live round), not locked


def catalogue() -> dict[str, dict]:
    out = {}
    for path in (CATALOGUE, LIVE):
        if path.exists():
            with open(path, newline="") as fh:
                out.update({r["candidate_id"]: r for r in csv.DictReader(fh)})
    return out


def spec_for(cid: str, seed: int):
    from sims.stage_a import replica_spec
    from tools.build_surface import SurfaceSpec
    c = catalogue()[cid]
    base = SurfaceSpec(cid, n_ch2=int(c["n_ch2"]), n_fluoro=int(c["n_fluoro"]),
                       density_per_nm2=float(c["grafting_density_per_nm2"]))
    return replica_spec(base, f"S_{cid}_s{seed}", seed)


def build_runs(cids: list[str], seeds: list[int], round_no: int, list_file: Path) -> list[str]:
    from tools import forcefield as ff
    from tools.build_surface import build, write_data
    from tools.lammps_io import write_input
    from tools.precheck import run_checks
    cat = catalogue()
    names = []
    for cid in cids:
        if cid not in cat:
            raise SystemExit(f"{cid}: not in {CATALOGUE.name}")
        if cat[cid]["role"] != "candidate":
            raise SystemExit(f"{cid}: is a {cat[cid]['role']}, already measured")
        for seed in seeds:
            spec = spec_for(cid, seed)
            d = ROOT / "runs" / spec.name
            if (d / "system.json").exists():
                raise SystemExit(f"{d.name} already built; never rebuild a run in place")
            d.mkdir(parents=True)
            sysm, meta = build(spec)
            meta["lammps"] = write_data(sysm, d / "system.data")
            meta.update(surface=cid, parameter_set=ff.PARAMETER_SET, tier="screen", round=round_no)
            (d / "system.json").write_text(json.dumps(meta, indent=2))
            write_input(d, protocol="production", seed=10_000 + seed)
            pc = run_checks(d)
            (d / "precheck.json").write_text(json.dumps(pc, indent=2))
            print(f"{d.name}: {meta['n_atoms']} atoms, precheck {'PASS' if pc['passed'] else 'FAIL'}")
            names.append(f"runs/{d.name}")
    list_file.write_text("\n".join(names) + "\n")
    from tools.registry import ingest
    ingest([ROOT / n for n in names])
    return names


def replace_runs(run_ids: list[str], list_file: Path) -> list[str]:
    """PROTOCOL 7: a run that failed a check stays rejected and may be replaced ONCE, by seed 100 + s."""
    from tools.registry import load
    reg = load()
    jobs = []
    for rid in run_ids:
        rid = Path(rid).name
        if not rid.startswith("S_"):
            raise SystemExit(f"{rid}: only screening runs are replaced")
        cid, seed = rid[2:].rsplit("_s", 1)
        seed = int(seed)
        if seed > 100:
            raise SystemExit(f"{rid}: already a replacement; no second replacement")
        if rid not in reg or reg[rid]["status"] == "passed":
            raise SystemExit(f"{rid}: not a rejected or failed run")
        log = ROOT / "runs" / rid / "log.lammps"
        if reg[rid]["status"] != "rejected" and log.exists() and "FOREVERFREE_RUN_COMPLETE" in log.read_text():
            raise SystemExit(f"{rid}: completed but not collected; collect it first")
        jobs.append((cid, 100 + seed))
    names = []
    for cid, seed in jobs:
        names += build_runs([cid], [seed], 0, list_file)
    list_file.write_text("\n".join(names) + "\n")
    return names


def table() -> dict:
    """Per-candidate water angle from passed runs; screen_mean leaves out finalist seeds 4 and 5."""
    from scipy import stats
    from tools.registry import load
    cat = catalogue()
    by = {}
    for r in load().values():
        cid = ALIASES.get(r["candidate_id"], r["candidate_id"])
        if r["status"] != "passed" or cid not in cat or r["liquid"] not in ("water", ""):
            continue
        if r["run_id"].startswith(("B_", "S_")):  # protocol 0.3+ runs only
            by.setdefault(cid, []).append((int(r["seed"]), float(r["angle_deg"]), r["run_id"]))
    out = {}
    for cid, vals in sorted(by.items()):
        vals.sort()
        screen = [v for s, v, _ in vals if s not in (4, 5)]  # finalist seeds excluded (PROTOCOL 7)
        allv = [v for _, v, _ in vals]
        n = len(allv)
        se = float(np.std(allv, ddof=1) / math.sqrt(n)) if n > 1 else float("nan")
        half = float(stats.t.ppf(0.975, n - 1) * se) if n > 1 else float("nan")
        out[cid] = {**{k: cat[cid][k] for k in ("family", "chain_length", "grafting_density_per_nm2",
                                                  "is_pfas", "role")},
                    "n": n, "mean": float(np.mean(allv)), "se": se,
                    "ci95": [float(np.mean(allv) - half), float(np.mean(allv) + half)],
                    "screen_mean": float(np.mean(screen)) if screen else None, "n_screen": len(screen),
                    "runs": [rid for _, _, rid in vals], "values": allv}
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "screen_table.json").write_text(json.dumps(out, indent=2))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("cids", nargs="+")
    g = sub.add_parser("grid")
    for p in (b, g):
        p.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 3])
        p.add_argument("--round", type=int, default=0)
        p.add_argument("--list", type=Path, required=True)
    r = sub.add_parser("replace", help="one replacement seed (100 + s) per rejected or failed run")
    r.add_argument("runs", nargs="+")
    r.add_argument("--list", type=Path, required=True)
    sub.add_parser("table")
    a = ap.parse_args(argv)
    if a.cmd == "table":
        for cid, v in table().items():
            print(f"{cid:12s} n={v['n']} {v['mean']:6.1f} [{v['ci95'][0]:.1f}, {v['ci95'][1]:.1f}]")
        return
    if a.cmd == "replace":
        names = replace_runs(a.runs, ROOT / a.list if not a.list.is_absolute() else a.list)
        print(f"{len(names)} replacement runs; python -m tools.slurm submit {a.list}")
        return
    if a.cmd == "grid":
        built = {p.name.rsplit("_s", 1)[0][2:] for p in (ROOT / "runs").glob("S_*_s*")}
        a.cids = [c for c, r in catalogue().items() if r["role"] == "candidate" and r["proposed_by"] == "catalogue" and c not in built]
    names = build_runs(a.cids, a.seeds, a.round, ROOT / a.list if not a.list.is_absolute() else a.list)
    print(f"{len(names)} runs; python -m tools.slurm submit {a.list}")


if __name__ == "__main__":
    main()
