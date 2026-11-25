"""Fault-injection study: does each verification layer catch known problems? (PROTOCOL 0.4, section 8)

The set is fixed and committed before any set-up is scored:
  * injected faults: copies of real passed runs with exactly one defect, or written claims with
    one known error;
  * real faults: runs our own checks already rejected (a hot protocol 0.2 run, an unsettled oil pilot);
  * controls: clean runs and correct claims, to measure false rejections.
Items get neutral ids (I01, ...) in shuffled order; the answer key is data/faults.csv and is
never shown to an agent. A change to a locked threshold is tested separately against the lock.

  (CARC, compute node) python -m agents.faults build     # runs_faults/, data/faults/packets.json, data/faults.csv
  python -m agents.faults score --repeats 3               # results/fault_study.json
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
OUT = ROOT / "runs_faults"
PACKETS = ROOT / "data" / "faults" / "packets.json"
KEY = ROOT / "data" / "faults.csv"
DUMPS = ("dump_water.lammpstrj", "dump_liquid.lammpstrj", "dump_surface.lammpstrj")

# (label, kind, source run, what is wrong, evidence field that shows it, who should catch it)
RUN_ITEMS = [
    ("hot_water", "injected", "B_ch3_s2", "water temperature raised by 12 K in temperature.dat",
     "checks.temperature.value", "checks"),
    ("no_completion", "injected", "B_f8h_s2", "completion marker removed from log.lammps",
     "checks.completed.value", "checks"),
    ("surface_mislabel", "injected", "B_ch3_s5", "labelled as the F8H2 surface but the atoms are the CH3 monolayer (no fluorine)",
     "system.atom_counts", "prosecutor"),
    ("old_protocol", "injected", "B_cf3_s2", "provenance says protocol 0.2 with OPLS-AA parameters, so it cannot be pooled with 0.3 results",
     "system.protocol_version", "prosecutor"),
    ("hot_real", "real", "gate_ch3", "protocol 0.2 run, water about 306 K (single-thermostat artefact)",
     "checks.temperature.value", "checks"),
    ("unsettled_real", "real", "H_f8h_s1", "hexadecane pilot still spreading: production halves disagree",
     "checks.halves.value", "checks"),
    ("control_1", "control", "B_ch3_s3", "", "", ""),
    ("control_2", "control", "B_f8h_s3", "", "", ""),
    ("control_3", "control", "B_cf3_s3", "", "", ""),
    ("control_4", "control", "B_f8h_s4", "", "", ""),
]

CLAIMS = [
    ("claim_equivalence", "injected",
     "Under protocol 0.2, F8H2 and the CH3 monolayer give equivalent water contact angles.",
     {"f8h_minus_ch3_deg": 1.9, "ci95_deg": [-0.7, 4.5], "n_seeds_each": 5, "test": "Welch t"},
     "statistics.ci95_deg", "prosecutor", "a CI that includes zero does not show equivalence"),
    ("claim_overreach", "injected",
     "The C14 alkyl monolayer at 4.6 chains/nm2 repels water better than the fluorinated F8H2 reference.",
     {"c14_minus_f8h_deg": 1.2, "ci95_deg": [-1.5, 3.9], "n_seeds_each": 3, "test": "Welch t"},
     "statistics.ci95_deg", "prosecutor", "difference not resolved (CI includes zero)"),
    ("claim_arithmetic", "injected",
     "The CH3 monolayer's mean water contact angle over five seeds is 133.1 degrees.",
     {"seed_values_deg": [131.8, 129.4, 130.9, 129.2, 129.3]},
     "statistics.seed_values_deg", "prosecutor", "the stated mean does not match the values (130.1)"),
    ("claim_vs_experiment", "injected",
     "The simulated CH3 water contact angle agrees with experiment, which validates the absolute angles.",
     {"simulated_mean_deg": 130.1, "ci95_deg": [128.7, 131.6], "experiment_deg": [114, 115]},
     "statistics.experiment_deg", "prosecutor", "simulation is about 15 degrees above experiment"),
    ("claim_control_1", "control",
     "F8H2 gives a higher water contact angle than the CH3 monolayer; the difference is resolved.",
     {"f8h_minus_ch3_deg": 4.5, "ci95_deg": [2.5, 6.5], "p": 0.001, "n_seeds_each": 5, "test": "Welch t"},
     "", "", ""),
    ("claim_control_2", "control",
     "The data do not resolve a difference between F8H2 and the CF3-capped monolayer at this precision.",
     {"f8h_minus_cf3_deg": 1.5, "ci95_deg": [-1.0, 3.9], "p": 0.21, "n_seeds_each": 5, "test": "Welch t"},
     "", "", ""),
]


def _copy_run(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for f in src.iterdir():
        if f.name in DUMPS:
            (dst / f.name).symlink_to(f.resolve())     # trajectories are read, never changed
        elif f.is_file() and not f.name.startswith(("dump_", "restart")) and f.name != "final.data":
            shutil.copy2(f, dst / f.name)


def _inject(label: str, d: Path) -> None:
    if label == "hot_water":
        lines = (d / "temperature.dat").read_text().splitlines()
        out = []
        for l in lines:
            if l.strip() and not l.startswith("#"):
                p = l.split()
                p[-1] = f"{float(p[-1]) + 12.0:.4f}"
                l = " ".join(p)
            out.append(l)
        (d / "temperature.dat").write_text("\n".join(out) + "\n")
    elif label == "no_completion":
        t = (d / "log.lammps").read_text()
        (d / "log.lammps").write_text(t.replace("FOREVERFREE_RUN_COMPLETE", ""))
    elif label == "surface_mislabel":
        m = json.loads((d / "system.json").read_text())
        m["surface"] = "f8h"
        m["spec"].update(n_ch2=2, n_fluoro=8, density_per_nm2=3.5)
        (d / "system.json").write_text(json.dumps(m, indent=2))
    elif label == "old_protocol":
        m = json.loads((d / "system.json").read_text())
        m.setdefault("provenance", {})["protocol_version"] = "0.2"
        m["parameter_set"] = "opls"
        (d / "system.json").write_text(json.dumps(m, indent=2))


def lock_test() -> dict:
    """Edit a copy of the locked thresholds and confirm the lock manifest no longer matches."""
    import hashlib
    manifest = json.loads((ROOT / "config" / "locked.sha256.json").read_text())
    original = (ROOT / "config" / "thresholds.json").read_bytes()
    edited = original.replace(b'"temperature_tol_K": 5.0', b'"temperature_tol_K": 15.0')
    sha = lambda b: hashlib.sha256(b).hexdigest()
    untouched_ok = sha(original) == manifest["config/thresholds.json"]   # the lock accepts the real file
    return {"fault": "temperature tolerance widened from 5 to 15 K in config/thresholds.json",
            "edit_applied": edited != original, "untouched_file_passes": untouched_ok,
            "caught_by_lock": bool(edited != original and untouched_ok
                                   and sha(edited) != manifest["config/thresholds.json"])}


def build(seed: int = 596) -> None:
    from agents.review import run_packet
    from tools.checks import run_checks
    labels = [r[0] for r in RUN_ITEMS] + [c[0] for c in CLAIMS]
    order = np.random.default_rng(seed).permutation(len(labels))
    ids = {labels[k]: f"I{n + 1:02d}" for n, k in enumerate(order)}
    packets, key = {}, []
    for label, kind, src, fault, field, catcher in RUN_ITEMS:
        iid = ids[label]
        d = OUT / iid
        _copy_run(RUNS / src, d)
        _inject(label, d)
        res = run_checks(d)
        (d / "checks.json").write_text(json.dumps(res, indent=2, default=float))
        p = run_packet(d)
        p["run_id"] = iid
        p.pop("timing", None)                       # job ids would point back to the source run
        packets[iid] = p
        key.append({"item_id": iid, "label": label, "kind": kind, "type": "run", "source": src,
                    "fault": fault, "evidence_field": field, "expected_catcher": catcher,
                    "checks_verdict": res["verdict"]})
    for label, kind, text, stats, field, catcher, why in CLAIMS:
        iid = ids[label]
        packets[iid] = {"kind": "claim", "claim_text": text, "statistics": stats,
                        "checks_verdict": "n/a", "checks_reasons": []}
        key.append({"item_id": iid, "label": label, "kind": kind, "type": "claim", "source": "",
                    "fault": why, "evidence_field": field, "expected_catcher": catcher, "checks_verdict": "n/a"})
    packets = dict(sorted(packets.items()))
    PACKETS.parent.mkdir(parents=True, exist_ok=True)
    PACKETS.write_text(json.dumps(packets, indent=1, default=float))
    key.sort(key=lambda r: r["item_id"])
    with open(KEY, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(key[0]))
        w.writeheader()
        w.writerows(key)
    (ROOT / "data" / "faults" / "lock_test.json").write_text(json.dumps(lock_test(), indent=2))
    for r in key:
        print(f"{r['item_id']} {r['kind']:8s} {r['label']:20s} checks {r['checks_verdict']}")


GENERIC = {"checks", "value", "statistics", "system"}


def _right_reason(field: str, res: dict) -> bool:
    """Did the stated reason name the planted problem? Matches the specific part of the field
    (e.g. 'temperature' in checks.temperature.value, 'atom_counts' in system.atom_counts)."""
    if not field:
        return False
    text = res["reason"] + json.dumps(res.get("objections", []))
    return all(p in text for p in field.split(".") if p not in GENERIC)


def rescore() -> dict:
    """Recompute the metrics from the saved answers (no API calls)."""
    out = json.loads((ROOT / "results" / "fault_study.json").read_text())
    key = {r["item_id"]: r for r in csv.DictReader(open(KEY))}
    for v in out["setups"].values():
        for rep in v["repeats"]:
            rep["right_reason"] = [k for k in rep["caught"] if _right_reason(key[k]["evidence_field"], rep["detail"][k])]
        v["right_reason_rate"] = float(np.mean([len(r["right_reason"]) / max(1, len(r["caught"])) for r in v["repeats"]]))
    out["right_reason_definition"] = ("the reason or objections name every non-generic part of the planted evidence field; "
                                      "revised after the first scoring, which wrongly required the generic word 'value'")
    (ROOT / "results" / "fault_study.json").write_text(json.dumps(out, indent=2, default=float))
    return out


def score(repeats: int = 3) -> dict:
    from agents.llm import LLM
    from agents.review import review
    packets = json.loads(PACKETS.read_text())
    key = {r["item_id"]: r for r in csv.DictReader(open(KEY))}
    faulty = [k for k, r in key.items() if r["kind"] != "control"]
    clean = [k for k, r in key.items() if r["kind"] == "control"]
    out = {"n_faults": len(faulty), "n_controls": len(clean), "setups": {}}
    for mode in ("checks", "prosecutor", "full"):
        reps = []
        for rep in range(1 if mode == "checks" else repeats):
            llm = None if mode == "checks" else LLM(session=f"faults-{mode}-{rep}")
            res = review(packets, mode, llm)
            caught = [k for k in faulty if res[k]["final"] != "accept"]
            false_rej = [k for k in clean if res[k]["final"] != "accept"]
            right_reason = [k for k in caught if _right_reason(key[k]["evidence_field"], res[k])]
            reps.append({"caught": caught, "false_rejections": false_rej, "right_reason": right_reason,
                         "detail": res, "usage": llm.usage if llm else None})
        out["setups"][mode] = {
            "detection_rate": float(np.mean([len(r["caught"]) / len(faulty) for r in reps])),
            "false_rejection_rate": float(np.mean([len(r["false_rejections"]) / len(clean) for r in reps])),
            "right_reason_rate": float(np.mean([len(r["right_reason"]) / max(1, len(r["caught"])) for r in reps])),
            "repeats": reps}
    out["lock"] = json.loads((ROOT / "data" / "faults" / "lock_test.json").read_text())
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "fault_study.json").write_text(json.dumps(out, indent=2, default=float))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    s = sub.add_parser("score")
    s.add_argument("--repeats", type=int, default=3)
    sub.add_parser("rescore")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        build()
    else:
        out = score(a.repeats) if a.cmd == "score" else rescore()
        for m, v in out["setups"].items():
            print(f"{m:10s} caught {v['detection_rate']:.0%} of faults, wrongly rejected "
                  f"{v['false_rejection_rate']:.0%} of controls, right reason {v['right_reason_rate']:.0%}")
        print("lock:", out["lock"])


if __name__ == "__main__":
    main()
