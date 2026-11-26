"""PROTOCOL 0.4, section 4b item 6: the oil follow-up, run because the oil check recovered.

Hexadecane droplets with the pre-registered H-F correction (epsilon x 0.75, never changed),
3 ns equilibration + 2 ns production (`production_hex_long`), 160 molecules, 160 A box,
3 seeds each, on CH3, F8H2 and the 3 water finalists. Reported as the SECONDARY comparison;
water stays primary. The oil-check runs (HX_*) are not reused as seeds: they are the check.

  python -m sims.oil_followup build ch3 f8h --list runs/O_refs.txt            # CARC, login node: light
  python -m sims.oil_followup build alk_c14_d35 ... --list runs/O_fin.txt
  sbatch --time=16:00:00 --array=0-N sims/slurm/aa_array.slurm runs/O_refs.txt
  python -m sims.oil_followup table        # results/oil_followup.json

Angle of each run = mean of 0.25 ns blocks over the last 1 ns (the oil-check rule). A run counts
only if it completed and its last 1 ns blocks span <= SETTLED_SPAN_DEG (otherwise "unsettled",
kept in the table and never averaged). Differences: Welch 95% CI vs F8H2 and vs CH3.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
SETTLED_SPAN_DEG = 8.0      # max - min of the last four 0.25 ns blocks
SEED_OFFSET = 20_000         # velocity seeds; distinct from water (10_000 + s)
ALIASES = {"ch3": "alk_c12_d46", "f8h": "ref_f8h"}


def spec(cid: str, seed: int):
    from sims.stage_a import SURFACES, replica_spec
    name = f"O_{cid}_s{seed}"
    if cid in ("ch3", "f8h"):
        s = replica_spec(SURFACES[cid], name, seed)
    else:
        from sims.screen import spec_for
        s = dataclasses.replace(spec_for(cid, seed), name=name)
    return dataclasses.replace(s, liquid="hexadecane", target_lx=160.0)


def build_runs(cids: list[str], seeds: list[int], list_file: Path) -> list[str]:
    from tools import forcefield as ff
    from tools.build_surface import build, write_data
    from tools.lammps_io import write_input
    from tools.precheck import run_checks
    from tools.registry import ingest
    names = []
    for cid in cids:
        for seed in seeds:
            sp = spec(cid, seed)
            d = RUNS / sp.name
            if (d / "system.json").exists():
                raise SystemExit(f"{d.name} already built; never rebuild a run in place")
            d.mkdir(parents=True)
            sysm, meta = build(sp)
            meta["lammps"] = write_data(sysm, d / "system.data")
            meta.update(surface=cid, parameter_set=ff.PARAMETER_SET, hf_scale=ff.HF_SCALE_SONG2003,
                        tier="oil_followup", round=0)
            (d / "system.json").write_text(json.dumps(meta, indent=2))
            write_input(d, protocol="production_hex_long", seed=SEED_OFFSET + seed, hf_scale=ff.HF_SCALE_SONG2003)
            pc = run_checks(d)
            (d / "precheck.json").write_text(json.dumps(pc, indent=2))
            print(f"{d.name}: {meta['n_atoms']} atoms, precheck {'PASS' if pc['passed'] else 'FAIL'}")
            if not pc["passed"]:
                raise SystemExit(f"precheck failed for {d.name}")
            names.append(f"runs/{d.name}")
    list_file.write_text("\n".join(names) + "\n")
    ingest([ROOT / n for n in names])
    return names


def run_angle(d: Path) -> dict:
    from sims.oil_check import last_ns_angle
    log = d / "log.lammps"
    if not log.exists() or "FOREVERFREE_RUN_COMPLETE" not in log.read_text():
        return {"run": d.name, "status": "incomplete"}
    r = last_ns_angle(d / "dump_liquid.lammpstrj", d / "dump_surface.lammpstrj", 2.0e-6)
    last = r["blocks_deg"][-4:]
    span = float(max(last) - min(last)) if len(last) == 4 else float("nan")
    return {"run": d.name, "blocks_deg": r["blocks_deg"], "angle_deg": r["last_1ns_deg"],
            "last_1ns_span_deg": span, "status": "settled" if span <= SETTLED_SPAN_DEG else "unsettled"}


def table() -> dict:
    from sims.analysis import welch
    by: dict[str, list[dict]] = {}
    for d in sorted(RUNS.glob("O_*_s*")):
        if d.is_dir():
            by.setdefault(d.name[2:].rsplit("_s", 1)[0], []).append(run_angle(d))
    surf = {}
    for cid, rows in by.items():
        v = [r["angle_deg"] for r in rows if r["status"] == "settled"]
        surf[ALIASES.get(cid, cid)] = {"runs": rows, "values": v, "n": len(v),
                                        "mean": float(np.mean(v)) if v else None}
    comps = {}
    for ref in ("ref_f8h", "alk_c12_d46"):
        if ref in surf and surf[ref]["n"] >= 2:
            comps[f"vs_{ref}"] = {c: welch(s["values"], surf[ref]["values"])
                                  for c, s in surf.items() if c != ref and s["n"] >= 2}
    out = {"note": "Secondary comparison (PROTOCOL 4b item 6): corrected hexadecane, H-F eps x 0.75, "
                   "3 + 2 ns; angle = mean of 0.25 ns blocks over the last 1 ns.",
           "settled_span_deg": SETTLED_SPAN_DEG, "experiment": {"alk_c12_d46": "48-50", "ref_f8h": "about 80"},
           "surfaces": surf, "comparisons": comps}
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "oil_followup.json").write_text(json.dumps(out, indent=2))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("cids", nargs="+")
    b.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 3])
    b.add_argument("--list", type=Path, required=True)
    sub.add_parser("table")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        names = build_runs(a.cids, a.seeds, ROOT / a.list if not a.list.is_absolute() else a.list)
        print(f"{len(names)} runs; sbatch --time=16:00:00 --array=0-{len(names) - 1} sims/slurm/aa_array.slurm {a.list}")
    else:
        out = table()
        for c, s in out["surfaces"].items():
            print(f"{c:14s} n={s['n']} mean={s['mean']}  " + "  ".join(f"{r['run']}:{r['status']}" for r in s["runs"]))
        for ref, rows in out["comparisons"].items():
            for c, r in rows.items():
                print(f"{c} {ref}: {r['diff']:+.1f} [{r['ci95'][0]:+.1f}, {r['ci95'][1]:+.1f}] p={r['p']:.3f}")


if __name__ == "__main__":
    main()
