"""GPU use figures for the README: campaign timeline, where the GPU-hours went, and a scaling summary.

  python -m tools.gpu_figures      # writes results/figures/{gpu_timeline,gpu_hours,scaling_summary}.png
                                   # and results/gpu_usage.json

Inputs: data/slurm_gpu_jobs.csv (sacct export from CARC), data/runs.csv, results/scaling*.json.
"""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES, FIG = ROOT / "results", ROOT / "results" / "figures"
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
BLUE, ORANGE, GREEN, GREY, RED = "#2a78d6", "#eb6834", "#3a9b5c", "#b9b7b1", "#c8463d"
T0 = datetime(2026, 11, 17)
GPU_COLORS = {"p100": "#2a78d6", "v100": "#7fb0ea", "a100": "#3a9b5c", "a40": "#eb6834", "l40s": "#f2a77f"}
GPU_NAMES = {"p100": "Tesla P100", "v100": "Tesla V100", "a100": "A100", "a40": "A40", "l40s": "L40S"}
QOS_GPUS = 36

# job arrays grouped into campaign stages (slurm job id prefix -> stage)
STAGES = [
    ("Model checks", ["14334", "14346", "14348", "14360", "14361"]),
    ("Reference surfaces", ["14470", "14471", "14483"]),
    ("Screening, 20 coatings", ["14834"]),
    ("Repeats and oil references", ["14873", "14874"]),
    ("Finalists and oil", ["14906"]),
    ("Confirmation, fresh seeds", ["14961", "14963", "14982"]),
    ("Live agent round", ["14981"]),
    ("Oil on every coating", ["14984", "15071"]),
    ("Scaling study", ["14908", "14910", "15135", "15138"]),
]


def stage_of(job_id: str) -> str:
    for name, pre in STAGES:
        if any(job_id.startswith(p) for p in pre):
            return name
    return "Other"


def _style(ax, grid="y"):
    ax.set_facecolor(SURFACE)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=10)
    if grid:
        ax.grid(axis=grid, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def jobs():
    with open(ROOT / "data" / "slurm_gpu_jobs.csv") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


def timeline(js) -> dict:
    events = defaultdict(lambda: defaultdict(int))
    for j in js:
        s, e, g = int(j["start_min"]), int(j["end_min"]), int(j["gpus"])
        if e <= s:
            continue
        events[s][j["gpu_type"]] += g
        events[e][j["gpu_type"]] -= g
    types = ["p100", "v100", "a100", "a40", "l40s"]
    cur = {t: 0 for t in types}
    ts, ys = [], {t: [] for t in types}
    peak = 0
    for t in sorted(events):
        for k, d in events[t].items():
            cur[k] += d
        ts.append(t)
        for k in types:
            ys[k].append(cur[k])
        peak = max(peak, sum(cur.values()))
    gpu_h = sum((int(j["end_min"]) - int(j["start_min"])) * int(j["gpus"]) for j in js) / 60
    scr = [j for j in js if j["job_id"].startswith("14834250_")]
    span = (max(int(j["end_min"]) for j in scr) - min(int(j["start_min"]) for j in scr)) / 60
    serial = sum(int(j["end_min"]) - int(j["start_min"]) for j in scr) / 60
    stats = {"gpu_jobs": len(js), "gpu_hours": round(gpu_h), "peak_gpus": peak, "qos_gpus": QOS_GPUS,
             "screening": {"runs": len(scr), "wall_hours": round(span, 1), "serial_gpu_hours": round(serial),
                           "speedup": round(serial / span, 1)},
             "gpu_hours_by_type": {k: round(sum((int(j["end_min"]) - int(j["start_min"])) * int(j["gpus"])
                                                for j in js if j["gpu_type"] == k) / 60) for k in types}}

    fig, ax = plt.subplots(figsize=(12, 4.3), facecolor=SURFACE)
    _style(ax)
    x = [T0 + timedelta(minutes=t) for t in ts]
    base = [0] * len(ts)
    for k in types:
        top = [b + y for b, y in zip(base, ys[k])]
        if stats["gpu_hours_by_type"][k] >= 1:
            ax.fill_between(x, base, top, step="post", color=GPU_COLORS[k], lw=0,
                            label=f"{GPU_NAMES[k]}  ({stats['gpu_hours_by_type'][k]} GPU-h)")
        base = top
    ax.axhline(QOS_GPUS, color=RED, lw=1.2, ls="--")
    ax.text(T0 + timedelta(days=1.0), QOS_GPUS + 0.8, f"Cluster limit per user: {QOS_GPUS} GPUs", color=RED, fontsize=9.5)
    # stage labels at the top of each burst, placed by hand so they never overlap
    label_at = {"Model checks": (1.75, 10.5), "Reference surfaces": (5.9, 20), "Screening, 20 coatings": (8.45, 37.2),
                "Finalists\nand oil": (9.75, 16.8), "Confirmation,\nfresh seeds": (10.15, 29.2),
                "Live agent round\n+ oil on every coating": (11.2, 16.8)}
    for name, (d, y) in label_at.items():
        ax.text(T0 + timedelta(days=d), y, name, ha="center", va="bottom", fontsize=9.5, color=INK, linespacing=1.15)
    sc = stats["screening"]
    ax.text(0.07, 0.62, f"{stats['gpu_jobs']} GPU jobs  ·  {stats['gpu_hours']} GPU-hours  ·  up to {peak} GPUs at once\n"
            f"Screening: {sc['runs']} droplets in {sc['wall_hours']} h instead of {sc['serial_gpu_hours']} h on one GPU "
            f"({sc['speedup']:.0f}× faster)", transform=ax.transAxes, ha="left", va="top", fontsize=10, color=INK,
            linespacing=1.6, bbox=dict(boxstyle="round,pad=0.5", fc="white", ec=GRID))
    ax.set_ylim(0, 44)
    ax.set_xlim(T0 + timedelta(days=0.9), T0 + timedelta(days=12.2))
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.set_ylabel("GPUs running at once", fontsize=10.5, color=INK2)
    ax.legend(frameon=False, fontsize=9.5, loc="upper left", ncol=3, bbox_to_anchor=(0, 1.13))
    ax.set_title("GPU use over the campaign on USC CARC Discovery", fontsize=13, color=INK, loc="left",
                 weight="bold", pad=30)
    plt.setp(ax.get_xticklabels(), fontsize=9)
    fig.tight_layout()
    fig.savefig(FIG / "gpu_timeline.png", dpi=170, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return stats


def hours() -> dict:
    with open(ROOT / "data" / "runs.csv") as f:
        runs = list(csv.DictReader(f))
    order = ["Model checks", "Reference surfaces", "Screening, 20 coatings", "Repeats and oil references",
             "Finalists and oil", "Confirmation, fresh seeds", "Live agent round", "Oil on every coating"]
    agg = {s: Counter() for s in order}
    for r in runs:
        st = stage_of(r["slurm_job_id"])
        if st not in agg:
            continue
        kind = "accepted" if r["status"] == "passed" else ("crashed" if "crash" in r["reject_reason"] else "rejected")
        agg[st][kind] += float(r["gpu_hours"] or 0)
    tot = Counter()
    for c in agg.values():
        tot.update(c)
    total = sum(tot.values())
    fig, ax = plt.subplots(figsize=(10, 4.2), facecolor=SURFACE)
    _style(ax, grid="x")
    cols = {"accepted": GREEN, "rejected": ORANGE, "crashed": GREY}
    labels = {"accepted": "Accepted into the results", "rejected": "Rejected by the checks", "crashed": "Crashed"}
    for i, s in enumerate(order):
        y = len(order) - 1 - i
        left = 0
        for k in ("accepted", "rejected", "crashed"):
            v = agg[s][k]
            ax.barh(y, v, left=left, color=cols[k], height=0.62, label=labels[k] if i == 0 else None)
            left += v
        ax.text(left + 2, y, f"{left:.0f} GPU-h", va="center", fontsize=9.5, color=INK2)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels(list(reversed(order)), fontsize=10, color=INK)
    ax.set_xlabel("GPU-hours", fontsize=10, color=INK2)
    ax.legend(frameon=False, fontsize=9.5, loc="upper left", ncol=3, bbox_to_anchor=(0, 1.1))
    share = tot["accepted"] / total
    ax.set_title(f"Where the {total:.0f} simulation GPU-hours went: {100 * share:.0f}% ended in accepted results",
                 fontsize=12.5, color=INK, loc="left", weight="bold", pad=26)
    fig.tight_layout()
    fig.savefig(FIG / "gpu_hours.png", dpi=170, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return {"total": round(total), "accepted": round(tot["accepted"]), "rejected": round(tot["rejected"]),
            "crashed": round(tot["crashed"]), "accepted_share": round(share, 3),
            "by_stage": {s: {k: round(v, 1) for k, v in c.items()} for s, c in agg.items()}}


def scaling() -> None:
    a40 = json.loads((RES / "scaling.json").read_text())
    p = json.loads((RES / "scaling_p100.json").read_text())
    v = json.loads((RES / "scaling_v100.json").read_text())
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(15, 4.4), facecolor=SURFACE, gridspec_kw={"width_ratios": [1.15, 1, 1]})
    # (a) one droplet: CPU cores vs one GPU
    items = [("1 CPU core", a40["cpu_r1_n1"]["ns_per_day"], GREY), ("8 CPU cores", a40["cpu_r1_n8"]["ns_per_day"], GREY),
             ("32 CPU cores", a40["cpu_r1_n32"]["ns_per_day"], GREY), ("1 P100 GPU", p["gpu_r1_n1"]["ns_per_day"], BLUE),
             ("1 V100 GPU", v["gpu_r1_n1"]["ns_per_day"], BLUE), ("1 A40 GPU", a40["gpu_r1_n1"]["ns_per_day"], ORANGE)]
    _style(a, grid="x")
    for i, (n, val, col) in enumerate(items):
        y = len(items) - 1 - i
        a.barh(y, val, color=col, height=0.62)
        a.text(val + 0.3, y, f"{val:.1f}", va="center", fontsize=10, color=INK, weight="bold")
    a.set_yticks(range(len(items)))
    a.set_yticklabels([n for n, *_ in reversed(items)], fontsize=10, color=INK)
    a.set_xlim(0, 19.5)
    a.set_xlabel("Simulated nanoseconds per day", fontsize=10, color=INK2)
    a.set_title("One droplet: a single GPU beats a full CPU node", fontsize=11.5, color=INK, loc="left", weight="bold")
    # (b) strong scaling 1, 2, 4 GPUs
    _style(b, grid="both")
    n = [1, 2, 4]
    b.plot(n, n, color=GREY, ls="--", lw=1.4, label="Perfect scaling")
    for d, name, mk in ((p, "P100", "o"), (v, "V100", "s")):
        b.plot(n, [1, d["gpu_r1_n2"]["speedup"], d["gpu_r1_n4"]["speedup"]], marker=mk, color=ORANGE, lw=2,
               label=f"One droplet, 20,856 atoms ({name})")
        b.plot(n, [1, d["gpu_r4_n2"]["speedup"], d["gpu_r4_n4"]["speedup"]], marker=mk, color=BLUE, lw=2,
               label=f"4× larger system ({name})")
    b.set_xticks(n)
    b.set_xlabel("GPUs working on one simulation", fontsize=10, color=INK2)
    b.set_ylabel("Speed-up over 1 GPU", fontsize=10, color=INK2)
    b.set_ylim(0.8, 4.3)
    b.legend(frameon=False, fontsize=8.5, loc="upper left")
    b.text(4.05, p["gpu_r1_n4"]["speedup"], f"{100 * p['gpu_r1_n4']['efficiency']:.0f}%", fontsize=9.5, color=ORANGE, va="center")
    b.text(4.05, p["gpu_r4_n4"]["speedup"], f"{100 * p['gpu_r4_n4']['efficiency']:.0f}%", fontsize=9.5, color=BLUE, va="center")
    b.set_xlim(0.8, 4.5)
    b.set_title("Splitting one droplet stops paying off", fontsize=11.5, color=INK, loc="left", weight="bold")
    # (c) throughput: N GPUs on one droplet vs N separate droplets
    _style(c, grid="y")
    w = 0.36
    for i, k in enumerate([2, 4]):
        split = p["gpu_r1_n2"]["speedup"] if k == 2 else p["gpu_r1_n4"]["speedup"]
        c.bar(i - w / 2, split, w, color=ORANGE, label="All GPUs on one droplet" if i == 0 else None)
        c.bar(i + w / 2, k, w, color=GREEN, label="One droplet per GPU (independent runs)" if i == 0 else None)
        c.text(i - w / 2, split + 0.08, f"{split:.1f}×", ha="center", fontsize=10, color=INK, weight="bold")
        c.text(i + w / 2, k + 0.08, f"{k:.0f}×", ha="center", fontsize=10, color=INK, weight="bold")
    c.set_xticks([0, 1])
    c.set_xticklabels(["2 GPUs", "4 GPUs"], fontsize=10, color=INK)
    c.set_ylabel("Droplets finished per unit time", fontsize=10, color=INK2)
    c.set_ylim(0, 4.8)
    c.legend(frameon=False, fontsize=9, loc="upper left")
    c.set_title("So every simulation got its own GPU", fontsize=11.5, color=INK, loc="left", weight="bold")
    fig.tight_layout(w_pad=2.5)
    fig.savefig(FIG / "scaling_summary.png", dpi=170, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


def main() -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    js = jobs()
    out = {"timeline": timeline(js), "gpu_hours": hours()}
    scaling()
    (RES / "gpu_usage.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
