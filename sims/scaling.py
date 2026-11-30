"""Parallel performance of the droplet simulations (CSCI 596: scaling study).

Starts from an equilibrated protocol 0.3 water droplet (runs/B_ch3_s1, about 20k atoms) and
times production MD under three designs, all with LAMMPS spatial (domain) decomposition:

  strong scaling, GPU   same system on 1, 2, 4 GPUs (1 MPI rank per GPU), base and 4x system
  weak scaling, GPU     1x / 2x / 4x system (replicated in x, y) on 1 / 2 / 4 GPUs
  strong scaling, CPU   base system on 1, 2, 4, 8, 16, 32 MPI ranks, CPU styles only

  python -m sims.scaling build                         # runs/scaling/<case>/in.lammps
  python -m sims.scaling submit --gpu-type a40 --partition debug --gpus-per-node 2 --time 00:50:00
  python -m sims.scaling analyse                       # results/scaling.json + figure
  # a second, self-contained series on one 4-GPU L40S node (all 1/2/4-GPU cases on one node type):
  python -m sims.scaling submit --gpu-type l40s --gpus-per-node 4 --series l40s --only gpu_r1_n1 ... --time 00:10:00
  python -m sims.scaling analyse --series l40s           # results/scaling_l40s.json + figure
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "scaling"
SOURCE = ROOT / "runs" / "B_ch3_s1"
# name: (replicate x, replicate y, mode, ranks)
CASES = {
    "gpu_r1_n1": (1, 1, "gpu", 1), "gpu_r1_n2": (1, 1, "gpu", 2), "gpu_r1_n4": (1, 1, "gpu", 4),
    "gpu_r2_n2": (2, 1, "gpu", 2),
    "gpu_r4_n1": (2, 2, "gpu", 1), "gpu_r4_n2": (2, 2, "gpu", 2), "gpu_r4_n4": (2, 2, "gpu", 4),
    **{f"cpu_r1_n{n}": (1, 1, "cpu", n) for n in (1, 2, 4, 8, 16, 32)},
}
STEPS = {"gpu": (200, 2000), "cpu": (50, 500)}  # (warm-up, timed) steps of 2 fs
PERF = re.compile(r"Performance: ([\d.]+) ns/day, ([\d.]+) hours/ns, ([\d.]+) timesteps/s")


def build() -> list[str]:
    from sims.extend import coeff_commands
    meta = json.loads((SOURCE / "system.json").read_text())
    if not (SOURCE / "final.data").exists():
        raise SystemExit(f"{SOURCE}/final.data missing")
    t = meta["lammps"]["atom_types"]
    ids = lambda names: " ".join(str(t[n]) for n in names if n in t)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "coeffs.in").write_text(coeff_commands(SOURCE / "system.data"))
    tmpl = Template((ROOT / "sims" / "templates" / "bench_water.in").read_text())
    for name, (rx, ry, mode, n) in CASES.items():
        d = OUT / name
        d.mkdir(exist_ok=True)
        warm, steps = STEPS[mode]
        text = tmpl.substitute(
            start_data=os.path.relpath(SOURCE / "final.data", d), coeffs="../coeffs.in",
            rep_x=rx, rep_y=ry, n_warm=warm, n_steps=steps,
            frozen_types=ids(["CB", "HB"]), water_types=ids(["OW", "HW"]),
            shake_bonds=" ".join(map(str, meta["lammps"]["shake_bond_types"])),
            shake_angles=" ".join(map(str, meta["lammps"]["shake_angle_types"])))
        (d / "in.lammps").write_text(text)
    return list(CASES)


def use_series(series: str | None) -> str:
    """Point OUT at runs/scaling_<series> (a copy of the built cases), so a second hardware series never
    overwrites the first. Returns the suffix for result file names."""
    global OUT
    if not series:
        return ""
    base, OUT = OUT, ROOT / "runs" / f"scaling_{series}"
    if not OUT.exists():
        import shutil
        OUT.mkdir(parents=True)
        shutil.copy(base / "coeffs.in", OUT / "coeffs.in")
        for name in CASES:
            (OUT / name).mkdir()
            shutil.copy(base / name / "in.lammps", OUT / name / "in.lammps")
    return f"_{series}"


def submit(gpu_type: str, only: list[str] | None = None, partition: str = "gpu",
           gpus_per_node: int = 4, time: str = "02:00:00") -> None:
    """One sbatch per case. Cases needing more GPUs than a node has span several nodes
    (e.g. 4 GPUs as 2 nodes x 2 on A40/P100 nodes), one MPI rank per GPU, domain decomposition across nodes."""
    for name, (rx, ry, mode, n) in CASES.items():
        if only and name not in only:
            continue
        if mode == "gpu":
            nodes = max(1, -(-n // gpus_per_node))
            gpn = n // nodes
            res = [f"--nodes={nodes}", f"--ntasks-per-node={gpn}", f"--gres=gpu:{gpu_type}:{gpn}"]
        else:  # CPU styles; lmp_gpu still needs a GPU node, so one GPU is held but not used
            nodes, gpn = 1, 1
            res = ["--nodes=1", f"--ntasks={n}", f"--gres=gpu:{gpu_type}:1"]
        cmd = ["sbatch", "--parsable", f"--partition={partition}", f"--time={time}", *res,
               "sims/slurm/scale.slurm", str((OUT / name).relative_to(ROOT)), mode, str(n), str(gpn)]
        job = subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()
        print(name, job, f"{nodes} node(s)")


def analyse(suffix: str = "") -> dict:
    res = {}
    n0 = None
    for name, (rx, ry, mode, n) in CASES.items():
        log = OUT / name / "log.lammps"
        if not log.exists():
            continue
        text = log.read_text()
        if "FOREVERFREE_RUN_COMPLETE" not in text:
            continue
        timed = text.split("FOREVERFREE_TIMED_RUN_START", 1)[1]
        m = PERF.search(timed)
        after = text.split("Replication is creating", 1)[-1] if "Replication is creating" in text else text
        atoms = re.search(r"^\s+(\d+) atoms$", after, re.M)
        cj = OUT / name / "case.json"
        nodes = json.loads(cj.read_text()).get("nodes", 1) if cj.exists() else 1
        res[name] = {"mode": mode, "ranks": n, "nodes": nodes, "replicas": rx * ry, "ns_per_day": float(m.group(1)),
                     "steps_per_s": float(m.group(3)),
                     "atoms": int(atoms.group(1)) if atoms else None,
                     "hardware": (OUT / name / ("gpu.txt" if mode == "gpu" else "cpu.txt")).read_text().strip()
                     if (OUT / name / ("gpu.txt" if mode == "gpu" else "cpu.txt")).exists() else ""}
    # speed-up and efficiency against the 1-rank case of the same system size and mode
    for name, r in res.items():
        base = res.get(f"{r['mode']}_r{r['replicas']}_n1")
        if base:
            r["speedup"] = r["ns_per_day"] / base["ns_per_day"]
            r["efficiency"] = r["speedup"] / r["ranks"]
    _weak(res)
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / f"scaling{suffix}.json").write_text(json.dumps(res, indent=2))
    _plot(res, suffix)
    return res


def _weak(res: dict) -> None:
    """Weak-scaling efficiency for every GPU weak case that ran (ideal keeps steps/s constant)."""
    if "gpu_r1_n1" in res:
        for k in ("gpu_r1_n1", "gpu_r2_n2", "gpu_r4_n4"):
            if k in res:
                res[k]["weak_efficiency"] = res[k]["steps_per_s"] / res["gpu_r1_n1"]["steps_per_s"]


def _plot(res: dict, suffix: str = "") -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    for (mode, reps, label), ax in zip([("gpu", 1, "GPU, base"), ("gpu", 4, "GPU, 4x system"),
                                        ("cpu", 1, "CPU, base")], [axes[0], axes[0], axes[1]]):
        pts = sorted((r["ranks"], r["speedup"]) for r in res.values()
                     if r["mode"] == mode and r["replicas"] == reps and "speedup" in r)
        if pts:
            x, y = zip(*pts)
            ax.plot(x, y, "o-", label=label)
            ax.plot(x, x, ":", color="grey")
    for ax, title in zip(axes[:2], ["Strong scaling, GPUs", "Strong scaling, CPU cores"]):
        ax.set(xlabel="MPI ranks", ylabel="speed-up", title=title, xscale="log", yscale="log")
        if ax.get_legend_handles_labels()[0]:
            ax.legend()
    w = [(res[k]["ranks"], res[k]["weak_efficiency"]) for k in ("gpu_r1_n1", "gpu_r2_n2", "gpu_r4_n4")
         if k in res and "weak_efficiency" in res[k]]
    if w:
        x, y = zip(*w)
        axes[2].plot(x, y, "o-")
        axes[2].axhline(1.0, ls=":", color="grey")
        axes[2].set(xlabel="GPUs (system grows with them)", ylabel="weak-scaling efficiency",
                    title="Weak scaling, GPUs", ylim=(0, 1.1), xticks=[1, 2, 4])
    missing = [k for k in ("gpu_r4_n4", "gpu_r1_n4") if k not in res]
    if missing:
        fig.text(0.5, 0.005, "4-GPU cases not run: still queued on CARC at the deadline",
                 ha="center", fontsize=8, color="0.35")
    hw = sorted({r["hardware"] for r in res.values() if r["mode"] == "gpu"})
    if hw:
        fig.suptitle("GPU: " + ", ".join(hw), fontsize=9, y=1.0)
    fig.tight_layout()
    (ROOT / "results" / "figures").mkdir(parents=True, exist_ok=True)
    fig.savefig(ROOT / "results" / "figures" / f"scaling{suffix}.png", dpi=150)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    s = sub.add_parser("submit")
    s.add_argument("--gpu-type", required=True)
    s.add_argument("--only", nargs="*")
    s.add_argument("--partition", default="gpu", help="e.g. debug (1 h, 4 GPUs, fast start)")
    s.add_argument("--gpus-per-node", type=int, default=4, help="2 on A40/P100/V100/A100 nodes")
    s.add_argument("--time", default="02:00:00")
    s.add_argument("--series", help="separate output folder runs/scaling_<series> (another GPU type)")
    an = sub.add_parser("analyse")
    an.add_argument("--series")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        print(len(build()), "cases in", OUT)
    elif a.cmd == "submit":
        use_series(a.series)
        submit(a.gpu_type, a.only, a.partition, a.gpus_per_node, a.time)
    else:
        for k, v in analyse(use_series(a.series)).items():
            print(f"{k:12s} {v['ns_per_day']:8.2f} ns/day  speed-up {v.get('speedup', float('nan')):.2f}"
                  f"  eff {v.get('efficiency', float('nan')):.2f}")


if __name__ == "__main__":
    main()
