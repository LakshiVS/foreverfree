"""Automatic run checks (Stage B step 3). Plain code, no AI: an agent can add doubt
but can never overturn a failed check (testing plan, section 1).

Every finished run gets the same checks; the angle is re-measured here from the raw
trajectory, never read from another tool's output (requirement: the Skeptic must not
trust the Engineer's number). Thresholds live in config/thresholds.json (locked).

  python -m tools.checks runs/B_ch3_s1        # prints the verdict, writes checks.json
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
THRESHOLDS = ROOT / "config" / "thresholds.json"


def thresholds() -> dict:
    return json.loads(THRESHOLDS.read_text())


def _result(passed: bool, value, limit, detail: str = "") -> dict:
    return {"passed": bool(passed), "value": value, "limit": limit, "detail": detail}


def check_completed(run: Path) -> dict:
    log = run / "log.lammps"
    text = log.read_text(errors="replace") if log.exists() else ""
    missing = [f for f in ("log.lammps", "temperature.dat", "dump_surface.lammpstrj") if not (run / f).exists()]
    if not ((run / "dump_liquid.lammpstrj").exists() or (run / "dump_water.lammpstrj").exists()):
        missing.append("liquid dump")
    errors = [w for w in ("ERROR", "Lost atoms", "nan", "NaN") if w in text]
    ok = "FOREVERFREE_RUN_COMPLETE" in text and not missing and not errors
    return _result(ok, {"missing": missing, "errors": errors}, "complete, no errors",
                   "LAMMPS finished and all outputs exist")


def check_temperature(run: Path, th: dict) -> dict:
    rows = np.array([[float(v) for v in l.split()] for l in (run / "temperature.dat").read_text().splitlines()
                     if l.strip() and not l.startswith("#")])
    liquid = float(rows[:, -1].mean())
    coating = float(rows[:, -2].mean()) if rows.shape[1] >= 4 else None  # protocol 0.3 layout
    target, tol = th["temperature_K"], th["temperature_tol_K"]
    ok = abs(liquid - target) <= tol and (coating is None or abs(coating - target) <= tol)
    return _result(ok, {"liquid_K": liquid, "coating_K": coating}, f"{target} +/- {tol} K",
                   "production means of the separately thermostatted groups")


def production_thermo(run: Path) -> tuple[list[str], np.ndarray]:
    """Columns and rows of the last thermo block (the production run) in log.lammps."""
    lines = (run / "log.lammps").read_text(errors="replace").splitlines()
    starts = [i for i, l in enumerate(lines) if l.split()[:2] == ["Step", "Time"]]
    if not starts:
        return [], np.empty((0, 0))
    head = lines[starts[-1]].split()
    rows = []
    for l in lines[starts[-1] + 1:]:
        parts = l.split()
        if len(parts) != len(head):
            break
        try:
            rows.append([float(v) for v in parts])
        except ValueError:
            break
    return head, np.array(rows)


def check_energy(run: Path, th: dict) -> dict:
    head, rows = production_thermo(run)
    if "PotEng" not in head or len(rows) < 4:
        return _result(False, None, th["energy_max_rel_change"], "no production thermo found")
    pe = rows[:, head.index("PotEng")]
    if not np.all(np.isfinite(pe)):
        return _result(False, "non-finite", th["energy_max_rel_change"], "potential energy is NaN/inf")
    h = len(pe) // 2
    rel = float(abs(pe[h:].mean() - pe[:h].mean()) / abs(pe.mean()))
    return _result(rel <= th["energy_max_rel_change"], rel, th["energy_max_rel_change"],
                   "relative change of mean potential energy, first vs second half of production")


def measure(run: Path) -> tuple[dict, list, list, float, float, float]:
    from tools.contact_angle import analyse, liquid_dump, load_xz, surface_height
    frames, box, _ = load_xz(liquid_dump(run))
    lx, ly = box[0, 1] - box[0, 0], box[1, 1] - box[1, 0]
    z0 = surface_height(run / "dump_surface.lammpstrj")
    fx, fz = [f[:, 0] for f in frames], [f[:, 1] for f in frames]
    return analyse(fx, fz, lx, ly, z0), fx, fz, lx, ly, z0


def check_angle(res: dict, th: dict) -> dict:
    a, rms = res["angle_deg"], res["fit"]["fit_rms_A"]
    ok = math.isfinite(a) and 0.0 < a < 180.0 and rms <= th["fit_rms_max_A"]
    return _result(ok, {"angle_deg": a, "fit_rms_A": rms}, f"0-180 deg, fit rms <= {th['fit_rms_max_A']} A",
                   "circle fit to the liquid boundary")


def check_halves(res: dict, th: dict) -> dict:
    d = abs(res["angle_first_half"] - res["angle_second_half"])
    return _result(math.isfinite(d) and d < th["halves_max_diff_deg"], d, th["halves_max_diff_deg"],
                   "|first half - second half| of production")


def check_droplet(res: dict, fx, fz, lx, th: dict) -> dict:
    """Fraction of probe atoms (O or C) outside the fitted circle by more than a margin, last 20% of frames."""
    from tools.contact_angle import centre_periodic
    fit, m = res["fit"], th["detached_margin_A"]
    n = max(1, len(fx) // 5)
    fr = []
    for x, z in zip(fx[-n:], fz[-n:]):
        xc = centre_periodic(x, lx)
        r = np.hypot(xc - fit["circle_xc"], z - fit["circle_zc"])
        fr.append(float(np.mean(r > fit["circle_r"] + m)))
    f = float(np.mean(fr))
    return _result(f <= th["detached_max_fraction"], f, th["detached_max_fraction"],
                   f"fraction of liquid farther than {m} A outside the fitted droplet")


def check_surface(run: Path, th: dict) -> dict:
    from tools.contact_angle import read_dump
    zs = [data[:, cols.index("z")].mean() for _, _, data, cols in read_dump(run / "dump_surface.lammpstrj")]
    drift = float(abs(zs[-1] - zs[0])) if zs else float("nan")
    return _result(math.isfinite(drift) and drift <= th["surface_max_drift_A"], drift, th["surface_max_drift_A"],
                   "change in mean height of the outermost coating atoms over production")


def run_checks(run: Path) -> dict:
    th = thresholds()
    out = {"run": run.name, "protocol_version": th["protocol_version"], "checks": {}}
    c = out["checks"]
    c["completed"] = check_completed(run)
    if not c["completed"]["passed"]:
        out.update(verdict="reject", reasons=["completed"])
        return out
    c["temperature"] = check_temperature(run, th)
    c["energy"] = check_energy(run, th)
    res, fx, fz, lx, _, _ = measure(run)
    out["angle"] = {k: res[k] for k in ("angle_deg", "angle_err_deg", "angle_first_half", "angle_second_half")}
    c["angle"] = check_angle(res, th)
    c["halves"] = check_halves(res, th)
    c["droplet_intact"] = check_droplet(res, fx, fz, lx, th)
    c["surface_intact"] = check_surface(run, th)
    failed = [k for k, v in c.items() if not v["passed"]]
    out.update(verdict="pass" if not failed else "reject", reasons=failed)
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("runs", nargs="+", type=Path)
    a = p.parse_args(argv)
    for run in a.runs:
        out = run_checks(run)
        (run / "checks.json").write_text(json.dumps(out, indent=2, default=float))
        print(f"{run.name}: {out['verdict'].upper()}  {', '.join(out['reasons']) or ''}  "
              f"angle {out.get('angle', {}).get('angle_deg', float('nan')):.1f}")


if __name__ == "__main__":
    main()
