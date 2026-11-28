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
EXT_NS = 2.0                 # PROTOCOL 0.4.4: every completed run continued for 2 ns (<run>/ext/)
EXT_WINDOW_BLOCKS = 12       # angle = mean of the last 3 ns of 0.25 ns blocks
EXT_HALVES_MAX_DEG = 5.0     # settled: first and second 1.5 ns of that window within 5 deg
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


def _complete(d: Path) -> bool:
    log = d / "log.lammps"
    return log.exists() and "FOREVERFREE_RUN_COMPLETE" in log.read_text(errors="replace")


def extend_runs(list_file: Path, only: Path | None = None) -> list[str]:
    """PROTOCOL 0.4.4 item 1: continue every completed O_ run for 2 ns from its final state.
    Runs that already have an extension are left alone (never rebuilt); `only` limits it to a run list."""
    from sims.extend import build
    from tools import forcefield as ff
    names = []
    keep = {Path(l.strip()).name for l in only.read_text().split()} if only else None
    for d in sorted(RUNS.glob("O_*_s*")):
        if not d.is_dir() or not _complete(d) or (keep is not None and d.name not in keep):
            continue
        if (d / "ext").exists():
            print(f"{d.name}: ext exists, left as is")
            continue
        build(d, EXT_NS, hf_scale=ff.HF_SCALE_SONG2003)
        names.append(f"runs/{d.name}/ext")
        print(f"{d.name}: +{EXT_NS} ns -> {d.name}/ext")
    list_file.write_text("\n".join(names) + "\n")
    return names


def ext_angle(d: Path) -> dict:
    """PROTOCOL 0.4.4 item 2: blocks over production + extension, angle over the last 3 ns."""
    from sims.oil_check import last_ns_angle
    if not _complete(d / "ext"):
        return {"run": d.name, "status": "incomplete" if (d / "ext").exists() else "not extended"}
    surf = d / "dump_surface.lammpstrj"
    prod = last_ns_angle(d / "dump_liquid.lammpstrj", surf, 2.0e-6)["blocks_deg"]
    ext = last_ns_angle(d / "ext" / "dump_liquid.lammpstrj", surf, 2.0e-6)["blocks_deg"]
    blocks = prod + ext
    win = blocks[-EXT_WINDOW_BLOCKS:]
    if len(win) < EXT_WINDOW_BLOCKS:
        return {"run": d.name, "status": "too few blocks", "blocks_deg": blocks}
    h = EXT_WINDOW_BLOCKS // 2
    halves = [float(np.mean(win[:h])), float(np.mean(win[h:]))]
    return {"run": d.name, "blocks_deg": blocks, "angle_deg": float(np.mean(win)),
            "block_sd_deg": float(np.std(win, ddof=1)), "halves_deg": halves,
            "status": "settled" if abs(halves[1] - halves[0]) <= EXT_HALVES_MAX_DEG else "unsettled"}


def _summarise(rows_by: dict, key: str) -> tuple[dict, dict]:
    from sims.analysis import welch
    surf = {}
    for cid, rows in rows_by.items():
        v = [r["angle_deg"] for r in rows if r.get("status") == "settled"]
        surf[ALIASES.get(cid, cid)] = {"runs": rows, "values": v, "n": len(v),
                                        "mean": float(np.mean(v)) if v else None}
    comps = {}
    for ref in ("ref_f8h", "alk_c12_d46"):
        if ref in surf and surf[ref]["n"] >= 2:
            comps[f"vs_{ref}"] = {c: welch(s["values"], surf[ref]["values"])
                                  for c, s in surf.items() if c != ref and s["n"] >= 2}
    return surf, comps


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
    ext_by = {cid: [ext_angle(RUNS / r["run"]) for r in rows if r["status"] != "incomplete"] for cid, rows in by.items()}
    ext_surf, ext_comps = _summarise(ext_by, "ext")
    out_ext = {"note": "PROTOCOL 0.4.4: runs extended by 2 ns; angle = mean of 0.25 ns blocks over the last 3 ns; "
                       "settled if the two 1.5 ns halves differ by <= 5 deg. Reported next to the 0.4.1 rule, not in place of it.",
               "surfaces": ext_surf, "comparisons": ext_comps}
    out = {"note": "Secondary comparison (PROTOCOL 4b item 6): corrected hexadecane, H-F eps x 0.75, "
                   "3 + 2 ns; angle = mean of 0.25 ns blocks over the last 1 ns.",
           "settled_span_deg": SETTLED_SPAN_DEG, "experiment": {"alk_c12_d46": "48-50", "ref_f8h": "about 80"},
           "surfaces": surf, "comparisons": comps, "extended_0_4_4": out_ext}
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
    e = sub.add_parser("extend")
    e.add_argument("--list", type=Path, required=True)
    e.add_argument("--only", type=Path, help="run list to restrict to (e.g. runs/O_grid.txt)")
    sub.add_parser("table")
    a = ap.parse_args(argv)
    if a.cmd == "extend":
        names = extend_runs(ROOT / a.list if not a.list.is_absolute() else a.list, (ROOT / a.only) if a.only else None)
        print(f"{len(names)} extensions; python -m tools.slurm submit {a.list} --time 08:00:00")
        return
    if a.cmd == "build":
        names = build_runs(a.cids, a.seeds, ROOT / a.list if not a.list.is_absolute() else a.list)
        print(f"{len(names)} runs; sbatch --time=16:00:00 --array=0-{len(names) - 1} sims/slurm/aa_array.slurm {a.list}")
    else:
        out = table()
        for c, s in out["surfaces"].items():
            print(f"{c:14s} n={s['n']} mean={s['mean']}  " + "  ".join(f"{r['run']}:{r['status']}" for r in s["runs"]))
        for c, v in out["extended_0_4_4"]["surfaces"].items():
            print(f"[0.4.4] {c:14s} n={v['n']} mean={v['mean']}  " + "  ".join(f"{r['run']}:{r['status']}" for r in v["runs"]))
        for ref, rows in out["extended_0_4_4"]["comparisons"].items():
            for c, r in rows.items():
                print(f"[0.4.4] {c} {ref}: {r['diff']:+.1f} [{r['ci95'][0]:+.1f}, {r['ci95'][1]:+.1f}] p={r['p']:.3f}")
        for ref, rows in out["comparisons"].items():
            for c, r in rows.items():
                print(f"{c} {ref}: {r['diff']:+.1f} [{r['ci95'][0]:+.1f}, {r['ci95'][1]:+.1f}] p={r['p']:.3f}")


if __name__ == "__main__":
    main()
