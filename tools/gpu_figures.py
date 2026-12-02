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
import matplotlib.ticker  # noqa: E402,F401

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
                            label=GPU_NAMES[k])
        base = top
    ax.axhline(QOS_GPUS, color=RED, lw=1.2, ls="--")
    ax.text(T0 + timedelta(days=1.0), QOS_GPUS + 0.8, "Per-user GPU limit on the cluster", color=RED, fontsize=9.5)
    # stage labels at the top of each burst, placed by hand so they never overlap
    label_at = {"Model checks": (1.75, 10.5), "Reference surfaces": (5.9, 20), "Screening, 20 coatings": (8.45, 37.2),
                "Finalists\nand oil": (9.75, 16.8), "Confirmation,\nfresh seeds": (10.15, 29.2),
                "Live agent round\n+ oil on every coating": (11.2, 16.8)}
    for name, (d, y) in label_at.items():
        ax.text(T0 + timedelta(days=d), y, name, ha="center", va="bottom", fontsize=9.5, color=INK, linespacing=1.15)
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
    fig, axs = plt.subplots(2, 2, figsize=(13.5, 9.2), facecolor=SURFACE)
    (a, b), (wk, c) = axs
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
    # (b) strong scaling from the log timings, valid runs only, with Amdahl fits
    bd = json.loads((RES / "scaling_breakdown.json").read_text())["series"]
    am = amdahl(bd)
    _style(b, grid="both")
    xs = [1 + k * 0.05 for k in range(61)]
    b.plot([1, 4], [1, 4], color=GREY, ls="--", lw=1.4, label="Perfect scaling")
    for key, col, lab in (("1x", ORANGE, "One droplet"), ("4x", BLUE, "4× larger system")):
        f = am[key]["serial_fraction"]
        b.plot(xs, [1 / (f + (1 - f) / x) for x in xs], color=col, lw=1.2, alpha=0.6)
        for ser, mk in (("p100", "o"), ("v100", "s"), ("a40", "^")):
            pts = am[key]["points"].get(ser, [])
            if pts:
                b.plot([q[0] for q in pts], [q[1] for q in pts], mk, color=col, ms=7, mec="white", mew=1)
        b.plot([], [], color=col, lw=2, label=f"{lab}, Amdahl serial fraction {f:.2f}")
    for mk, lab in (("o", "P100"), ("s", "V100"), ("^", "A40")):
        b.plot([], [], mk, color=INK2, ms=6, label=lab)
    b.set_xticks([1, 2, 4])
    b.set_xlabel("GPUs working on one simulation", fontsize=10, color=INK2)
    b.set_ylabel("Speed-up over 1 GPU", fontsize=10, color=INK2)
    b.set_ylim(0.8, 4.3)
    b.set_xlim(0.8, 4.3)
    b.legend(frameon=False, fontsize=8.5, loc="upper left", ncol=1)
    b.set_title("Splitting one droplet stops paying off", fontsize=11.5, color=INK, loc="left", weight="bold")
    # (c) throughput with 2 GPUs: one droplet split over both, or one droplet per GPU
    _style(c, grid="y")
    w = 0.4
    names = [("a40", "A40"), ("p100", "P100"), ("v100", "V100")]
    for i, (ser, lab) in enumerate(names):
        sp = bd[ser]["gpu_r1_n1"]["loop_s"] / bd[ser]["gpu_r1_n2"]["loop_s"]
        c.bar(i - w / 2, sp, w, color=ORANGE, label="Both GPUs on one droplet" if i == 0 else None)
        c.bar(i + w / 2, 2, w, color=GREEN, label="One droplet per GPU (independent runs)" if i == 0 else None)
        c.text(i - w / 2, sp + 0.04, f"{sp:.2f}×", ha="center", va="bottom", fontsize=9.5, color=INK, weight="bold")
        c.text(i + w / 2, 1.92, "2×", ha="center", va="top", fontsize=9.5, color="white", weight="bold")
    c.set_xticks(range(3))
    c.set_xticklabels([f"2 × {lab}" for _, lab in names], fontsize=10, color=INK)
    c.set_ylabel("Droplets finished per unit time", fontsize=10, color=INK2)
    c.set_ylim(0, 2.8)
    c.legend(frameon=False, fontsize=9, loc="upper left")
    c.set_title("So every simulation got its own GPU", fontsize=11.5, color=INK, loc="left", weight="bold")
    # (d) weak scaling: the system grows with the number of GPUs (1x on 1, 2x on 2, 4x on 4)
    _style(wk, grid="y")
    ser = [("p100", "P100", BLUE, p), ("v100", "V100", "#7fb0ea", v), ("a40", "A40", ORANGE, a40)]
    w3 = 0.26
    for j, (key, lab, col, d) in enumerate(ser):
        vals = [(1, 1.0), (2, d.get("gpu_r2_n2", {}).get("weak_efficiency")), (4, d.get("gpu_r4_n4", {}).get("weak_efficiency"))]
        for i, (n, e) in enumerate(vals):
            if e is None:
                continue
            x = i + (j - 1) * w3
            wk.bar(x, 100 * e, w3, color=col, label=lab if i == 0 else None)
            if n > 1:
                wk.text(x, 100 * e + 1.5, f"{100 * e:.0f}%", ha="center", fontsize=9.5, color=INK, weight="bold")
    wk.axhline(100, color=GREY, ls="--", lw=1.2)
    wk.set_xticks(range(3))
    wk.set_xticklabels(["1 GPU\n20,856 atoms", "2 GPUs\n41,712 atoms", "4 GPUs (2 nodes)\n83,424 atoms"], fontsize=10, color=INK)
    wk.set_ylabel("Weak-scaling efficiency", fontsize=10, color=INK2)
    wk.set_ylim(0, 118)
    wk.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter())
    wk.legend(frameon=False, fontsize=9.5, loc="upper right", ncol=3)
    wk.set_title("Weak scaling: more atoms on more GPUs", fontsize=11.5, color=INK, loc="left", weight="bold")
    fig.tight_layout(w_pad=3, h_pad=3)
    fig.savefig(FIG / "scaling_summary.png", dpi=170, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


def amdahl(bd) -> dict:
    """Amdahl fit 1/S = f + (1 - f)/N by least squares on the valid P100 and V100 runs (speed-up from loop times).
    The A40 points are kept for display; that series has no 4-GPU runs and its 1-GPU run is unusually fast."""
    out = {}
    for key, cases in (("1x", ("gpu_r1_n1", "gpu_r1_n2", "gpu_r1_n4")), ("4x", ("gpu_r4_n1", "gpu_r4_n2", "gpu_r4_n4"))):
        pts, num, den = {}, 0.0, 0.0
        for ser in ("p100", "v100", "a40"):
            d = bd.get(ser, {})
            if cases[0] not in d:
                continue
            fit = ser in ("p100", "v100")
            t1 = d[cases[0]]["loop_s"]
            for c in cases:
                if c in d and d[c]["valid"]:
                    n = d[c]["ranks"]
                    sp = t1 / d[c]["loop_s"]
                    pts.setdefault(ser, []).append((n, round(sp, 3)))
                    if n > 1 and fit:
                        x, y = 1 - 1 / n, 1 / sp - 1 / n
                        num += x * y
                        den += x * x
        out[key] = {"serial_fraction": round(num / den, 3), "points": pts}
    return out


SECTIONS = [("Short-range forces (GPU)", ["Pair"], "#2a78d6"), ("Bonded forces (CPU)", ["Bond"], "#eb6834"),
            ("Long-range electrostatics", ["Kspace"], "#f2a77f"), ("Thermostat and constraints", ["Modify"], "#b9b7b1"),
            ("Communication and other", ["Comm", "Neigh", "Other"], "#52514e")]


def breakdown() -> dict:
    bd = json.loads((RES / "scaling_breakdown.json").read_text())["series"]["p100"]
    bars = [("One droplet\n1 GPU", "gpu_r1_n1"), ("One droplet\n2 GPUs", "gpu_r1_n2"),
            ("4× system\n1 GPU", "gpu_r4_n1"), ("4× system\n2 GPUs", "gpu_r4_n2"), ("4× system\n4 GPUs", "gpu_r4_n4")]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), facecolor=SURFACE, gridspec_kw={"width_ratios": [2, 3]})
    shares = {}
    groups = [(axes[0], bars[:2], "One droplet, 20,856 atoms"), (axes[1], bars[2:], "4× system, 83,424 atoms")]
    for ax, sel, title in groups:
        _style(ax, grid="y")
        top = 0
        for i, (lab, c) in enumerate(sel):
            d = bd[c]
            tot = sum(d["sections"].values())
            bottom = 0
            for name, keys, col in SECTIONS:
                v = sum(d["sections"][k] for k in keys) / 2  # ms per step (seconds per 2000 steps)
                ax.bar(i, v, 0.6, bottom=bottom, color=col, label=name if (ax is axes[0] and i == 0) else None)
                if v / (tot / 2) > 0.09:
                    ax.text(i, bottom + v / 2, f"{100 * v / (tot / 2):.0f}%", ha="center", va="center", fontsize=9.5,
                            color="white" if col in ("#2a78d6", "#eb6834", "#52514e") else INK)
                bottom += v
            shares[c] = {name: round(100 * sum(d["sections"][k] for k in keys) / tot, 1) for name, keys, _ in SECTIONS}
            ax.text(i, bottom * 1.02, f"{bottom:.1f} ms", ha="center", va="bottom", fontsize=10, color=INK, weight="bold")
            top = max(top, bottom)
        ax.set_xticks(range(len(sel)))
        ax.set_xticklabels([b[0].split("\n")[1] for b in sel], fontsize=10.5, color=INK)
        ax.set_ylim(0, top * 1.15)
        ax.set_title(title, fontsize=11, color=INK, loc="left")
    axes[0].set_ylabel("Time per MD step (ms)", fontsize=10, color=INK2)
    fig.legend(frameon=False, fontsize=9.5, loc="upper left", ncol=5, bbox_to_anchor=(0.01, 0.93))
    fig.suptitle("Where the time goes in one simulation step (Tesla P100, LAMMPS timing breakdown)", x=0.01, ha="left",
                 fontsize=12.5, color=INK, weight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.86))
    fig.savefig(FIG / "time_breakdown.png", dpi=170, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return shares


def main() -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    js = jobs()
    out = {"timeline": timeline(js), "gpu_hours": hours()}
    scaling()
    bd = json.loads((RES / "scaling_breakdown.json").read_text())["series"]
    out["amdahl"] = amdahl(bd)
    out["time_breakdown_p100_percent"] = breakdown()
    (RES / "gpu_usage.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
