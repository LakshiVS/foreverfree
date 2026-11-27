"""Build the data behind the project website (docs/index.html).

Three jobs, all reading real outputs and never altering positions or numbers:

  python -m tools.site_export results
      docs/assets/data/site.json: every number the site shows, read from results/*.json,
      data/candidates.csv and docs/literature-table.md values (experiment column).

  python -m tools.site_export traj
      Lighter copies of the viewer trajectories (docs/viewer/data/*) for the web:
      hydrogens dropped, every frame kept -> docs/assets/data/traj/.

  python -m tools.site_export carc [--settle-every 4]
      On CARC, where the dump files live: one full trajectory (settling + production,
      heavy atoms only) per surface -> docs/assets/data/traj/<liquid>_<surface>.{json,bin}.
      Water: the first seed of every screened candidate (runs/S_*) and the references
      (runs/B_*_s1); oil: the finalists (runs/O_alk_*) and references (runs/O_*, else the
      corrected runs/HX_*). Runs still in progress are skipped. Then rewrites site.json.
"""
from __future__ import annotations

import argparse
import base64
import csv
import json
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets" / "data"
HEAVY = (0, 2, 4, 5)  # water O, coating C, F, oil C  (see tools/viewer_export.KIND_NAMES)

# Experimental advancing angles (docs/literature-table.md; Graupe 1999, Colorado & Lee 2003)
EXPERIMENT = {
    "water": {"ch3": [114, 115], "cf3": [108, 110], "f8h": [126, 126]},
    "oil": {"ch3": [48, 50], "cf3": [61, 66], "f8h": [80, 80]},
}


def _load(name):
    p = ROOT / "results" / f"{name}.json"
    return json.loads(p.read_text()) if p.exists() else None


def _r(x, n=2):
    return None if x is None else round(float(x), n)


def compact(src_json: Path, src_bin: Path, out: Path, name: str, last: int | None = None) -> dict:
    info = json.loads(src_json.read_text())
    kinds = np.frombuffer(base64.b64decode(info["kinds"]), np.uint8)
    n, nf = info["n_atoms"], info["n_frames"]
    xyz = np.frombuffer(src_bin.read_bytes(), "<i2").reshape(nf, n, 3)
    keep = np.isin(kinds, HEAVY)
    frames = range(nf) if last is None else range(max(0, nf - last), nf)
    frames = list(frames)
    data = xyz[frames][:, keep, :]
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.bin").write_bytes(np.ascontiguousarray(data).astype("<i2").tobytes())
    meta = {k: info[k] for k in ("run", "surface", "liquid", "scale", "origin", "box", "t_equil_ps", "angle")}
    meta.update(name=name, n_atoms=int(keep.sum()), n_frames=len(frames),
                times_ps=[info["times_ps"][i] for i in frames],
                kinds=base64.b64encode(kinds[keep].tobytes()).decode())
    (out / f"{name}.json").write_text(json.dumps(meta))
    # last frame only, for the gallery card pictures
    thumb = out.parent / "thumb"
    thumb.mkdir(parents=True, exist_ok=True)
    (thumb / f"{name}.bin").write_bytes(np.ascontiguousarray(data[-1:]).astype("<i2").tobytes())
    (thumb / f"{name}.json").write_text(json.dumps({**meta, "n_frames": 1, "times_ps": meta["times_ps"][-1:]}))
    return meta


def cmd_traj(_):
    src = ROOT / "docs" / "viewer" / "data"
    # the oil files there come from the uncorrected 1-ns pilot (protocol 0.3); the site labels
    # them as such until `carc` replaces them with the corrected runs
    for j in sorted(src.glob("*.json")):
        m = compact(j, j.with_suffix(".bin"), OUT / "traj", j.stem)
        size = (OUT / "traj" / f"{j.stem}.bin").stat().st_size / 1e6
        print(f"{j.stem}: {m['n_atoms']} atoms x {m['n_frames']} frames, {size:.1f} MB")


def _status():
    return {r["run_id"]: r for r in csv.DictReader((ROOT / "data" / "runs.csv").open())}


def _has_dumps(run):
    return (run / "dump_render.lammpstrj").exists() and (run / "dump_settle.lammpstrj").exists()


def _completed(run):
    """Finished normally: LAMMPS printed its final timing line and no crash was recorded."""
    log = run / "log.lammps"
    return log.exists() and not (run / "crash.json").exists() and "Total wall time" in log.read_text(errors="ignore")[-4000:]


def _pick_run(patterns, status, allow_completed=False):
    """Lowest-seed run that passed the checks (data/runs.csv). Oil runs not yet collected may
    fall back to a run that completed normally; crashed or rejected runs are never shown."""
    for pattern in patterns:
        runs = sorted((ROOT / "runs").glob(pattern), key=lambda r: int(r.name.rsplit("_s", 1)[1].rstrip("c") or 0))
        passed = [r for r in runs if status.get(r.name, {}).get("status") == "passed" and _has_dumps(r)]
        if passed:
            return passed[0]
        if allow_completed:
            done = [r for r in runs if status.get(r.name, {}).get("status") not in ("rejected", "crashed")
                    and _has_dumps(r) and _completed(r)]
            if done:
                return done[0]
    return None


def cmd_carc(a):
    from tools.viewer_export import export
    cands = [r["candidate_id"] for r in csv.DictReader((ROOT / "data" / "candidates.csv").open())]
    jobs = [("water", c, [f"S_{c}_s*"]) for c in cands if c.startswith("alk_")]
    jobs += [("oil", c, [f"O_{c}_s*"]) for c in cands if c.startswith("alk_")]  # finalists only
    jobs += [("water", "ch3", ["B_ch3_s1"]), ("water", "f8h", ["B_f8h_s1"]), ("water", "cf3", ["B_cf3_s1"]),
             ("oil", "ch3", ["O_ch3_s*", "HX_ch3_s1*"]), ("oil", "f8h", ["O_f8h_s*", "HX_f8h_s1*"])]
    status = _status()
    for liquid, key, patterns in jobs:
        run = _pick_run(patterns, status, allow_completed=liquid == "oil")
        pattern = " or ".join(patterns)
        if run is None and liquid == "oil" and key.startswith("alk_"):
            continue  # no oil run planned for this candidate
        name = f"{liquid}_{key}"
        if run is None:
            print(f"{name}: no run with dump files for {pattern}")
            continue
        try:
            with tempfile.TemporaryDirectory() as tmp:
                export(run, name, Path(tmp), settle_every=a.settle_every)
                m = compact(Path(tmp) / f"{name}.json", Path(tmp) / f"{name}.bin", OUT / "traj", name)
        except (SystemExit, Exception) as e:  # one bad run must not stop the rest
            print(f"{name}: skipped ({e})")
            continue
        size = (OUT / "traj" / f"{name}.bin").stat().st_size / 1e6
        print(f"{name}: {run.name}, {m['n_atoms']} atoms x {m['n_frames']} frames, {size:.1f} MB, "
              f"angle {m['angle']['deg']:.1f}")
    cmd_results(a)


def cmd_results(_):
    cands = {r["candidate_id"]: r for r in csv.DictReader((ROOT / "data" / "candidates.csv").open())}
    screen = _load("screen_table") or {}
    stage = _load("stage_a_B") or {}
    fin = _load("finalists") or {}
    finalists = fin.get("finalists", [])
    rank = {r["candidate_id"]: i + 1 for i, r in enumerate(fin.get("ranking", []))}

    aa = stage.get("all_atom", {})
    refs = {"ref_f8h": aa.get("f8h"), "ref_cf3": aa.get("cf3"), "alk_c12_d46": aa.get("ch3")}
    surfaces = []
    for cid, c in cands.items():
        s = screen.get(cid) or refs.get(cid)
        if cid in refs and refs[cid]:
            s = {**(screen.get(cid) or {}), **refs[cid]}
        row = {"id": cid, "family": c["family"], "chain": int(c["chain_length"]),
               "density": float(c["grafting_density_per_nm2"]), "pfas": c["is_pfas"] == "true",
               "role": c["role"], "n_fluoro": int(c["n_fluoro"]), "terminal": c["terminal_group"],
               "finalist": cid in finalists, "rank": rank.get(cid)}
        if s and s.get("n"):
            row.update(mean=_r(s["mean"]), ci=[_r(v) for v in s.get("ci95", [None, None])],
                       n=s["n"], values=[_r(v) for v in s.get("values", [])])
        surfaces.append(row)

    oil = _load("oil_check") or {}
    dens = _load("density_profiles") or {}
    prof = {}
    if dens:
        z = np.array(dens["z_A"])
        sel = (z > -6) & (z < 14)
        for k, v in dens["surfaces"].items():
            prof[k] = {"water": [_r(x, 3) for x in np.array(v["water_rel_mean"])[sel]],
                       "half_bulk_A": _r(v["half_bulk_height_seed_mean_sd"][0], 3), "first_peak": _r(v.get("first_peak_rel"))}
        prof["z"] = [_r(x) for x in z[sel]]
    fault = _load("fault_study") or {}
    conf = (_load("confirmatory") or {}).get("comparisons", {})
    for row in surfaces:
        c = {k.removeprefix("vs_"): v[row["id"]] for k, v in conf.items() if row["id"] in v}
        if c:
            row["confirm"] = {k: {"diff": _r(v["diff"]), "ci": [_r(x) for x in v["ci95"]], "p": _r(v["p"], 4),
                                  "resolved": v["resolved"]} for k, v in c.items()}
    site = {
        "references": {k: {"mean": _r(v["mean"]), "ci": [_r(x) for x in v["ci95"]], "n": v["n"],
                           "values": [_r(x) for x in v["values"]]} for k, v in aa.items()},
        "pairs": {k: {"diff": _r(v["diff"]), "ci": [_r(x) for x in v["ci95"]], "p": _r(v["p"], 4),
                      "resolved": v["resolved"]} for k, v in stage.get("all_atom_pairs", {}).items()},
        "surfaces": surfaces,
        "finalists": finalists,
        "trends": (_load("trends") or {}).get("terms"),
        "oil": {"recovered": oil.get("recovered"), "ch3": _r(oil.get("ch3_deg")),
                "f8h": _r(oil.get("f8h_mean_deg")), "hf_scale": oil.get("hf_scale"),
                "before": {"ch3": 66.7, "f8h": 54.0}},  # results/hex_settling.json, protocol 0.3
        "experiment": EXPERIMENT,
        "density": prof,
        "verification": {"n_faults": fault.get("n_faults"), "n_controls": fault.get("n_controls"),
                         "setups": {k: {m: v[m] for m in ("detection_rate", "false_rejection_rate")}
                                    for k, v in fault.get("setups", {}).items()}},
        "trajectories": {p.stem: {"run": json.loads(p.read_text())["run"],
                                  "pilot": json.loads(p.read_text())["run"].startswith("H_")}
                         for p in sorted((OUT / "traj").glob("*.json"))},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "site.json").write_text(json.dumps(site, separators=(",", ":")))
    n_data = sum(1 for s in surfaces if "mean" in s)
    print(f"site.json: {len(surfaces)} surfaces ({n_data} with results), "
          f"{len(site['trajectories'])} trajectories")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("results").set_defaults(f=cmd_results)
    sub.add_parser("traj").set_defaults(f=cmd_traj)
    sp = sub.add_parser("carc")
    sp.add_argument("--settle-every", type=int, default=4)
    sp.set_defaults(f=cmd_carc)
    a = ap.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
