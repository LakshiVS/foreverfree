"""Figures made for the README: a title banner, the Stage 2 finalists, model vs experiment, and the agent scorecard.

  python -m tools.readme_figures            # writes results/figures/{banner,finalists_stage2,validation,agents_scorecard}.png

Every number is read from a results/*.json file produced by the analysis scripts; nothing is typed in by hand
except the experimental ranges, which come from docs/literature-table.md. The banner needs a saved video frame
(results/video_frames/, not in git) and is skipped when none is present.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES, FIG = ROOT / "results", ROOT / "results" / "figures"
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
BLUE, ORANGE, GREEN, GREY = "#2a78d6", "#eb6834", "#3a9b5c", "#b9b7b1"
LABEL = {"alk_c14_d35": "C14, 3.5 chains/nm²", "alk_c12_d35": "C12, 3.5 chains/nm²", "alk_c14_d25": "C14, 2.5 chains/nm²"}


def _load(name):
    return json.loads((RES / name).read_text())


def _style(ax, grid="x"):
    ax.set_facecolor(SURFACE)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=10)
    ax.grid(axis=grid, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def finalists() -> None:
    d = _load("confirmatory_stage2.json")
    fin = list(d["finalists"])
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4), facecolor=SURFACE, sharey=True)
    panels = [("vs_ref_f8h", "Finalist minus F8H2 (fluorinated)", ORANGE),
              ("vs_alk_c12_d46", "Finalist minus CH3 (plain hydrocarbon)", BLUE)]
    for ax, (key, title, col) in zip(axes, panels):
        _style(ax)
        ax.axvspan(-2, 2, color=GRID, alpha=0.55, lw=0)
        ax.axvline(0, color=INK2, lw=1)
        for i, f in enumerate(fin):
            c = d["finalists"][f][key]
            y = len(fin) - 1 - i
            lo, hi = c["ci_diff"]
            ax.plot([lo, hi], [y, y], color=col, lw=3, solid_capstyle="round")
            ax.plot(c["diff"], y, "o", ms=9, color=col, mec="white", mew=1.5)
            word = {"lower": "lower", "equivalent": "same", "inconclusive": "unclear", "higher": "higher"}[c["call"]]
            ax.text(6.3, y, word, va="center", ha="right", fontsize=10, color=INK, weight="bold")
        ax.set_xlim(-7, 6.5)
        ax.set_title(title, fontsize=11, color=INK, loc="left")
        ax.set_xlabel("Difference in water contact angle (°)", fontsize=10, color=INK2)
        ax.text(0, len(fin) - 0.45, "±2° counts as\nthe same", ha="center", va="bottom", fontsize=8.5, color=INK2)
    axes[0].set_yticks(range(len(fin)))
    axes[0].set_yticklabels([LABEL[f] for f in reversed(fin)], fontsize=10, color=INK)
    axes[0].set_ylim(-0.6, len(fin) + 0.3)
    fig.suptitle("Stage 2: fresh simulations of the three best fluorine-free coatings", x=0.02, ha="left",
                 fontsize=12.5, color=INK, weight="bold")
    fig.text(0.02, -0.02, "Dots: mean difference. Bars: 98.3% confidence interval (corrected for three comparisons). "
             "8 to 9 new seeds per finalist, 12 per reference.", fontsize=8.5, color=INK2)
    fig.tight_layout()
    fig.savefig(FIG / "finalists_stage2.png", dpi=170, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


def validation() -> None:
    r = json.loads((ROOT / "docs/assets/data/site.json").read_text())
    ref, oil, exp = r["references"], r["oil"], r["experiment"]
    mid = lambda a: sum(a) / len(a)  # noqa: E731
    groups = ["Water", "Oil (hexadecane)\nbefore correction", "Oil (hexadecane)\nafter correction"]
    model = [ref["f8h"]["mean"] - ref["ch3"]["mean"], oil["before"]["f8h"] - oil["before"]["ch3"], oil["f8h"] - oil["ch3"]]
    expt = [mid(exp["water"]["f8h"]) - mid(exp["water"]["ch3"]), mid(exp["oil"]["f8h"]) - mid(exp["oil"]["ch3"]),
            mid(exp["oil"]["f8h"]) - mid(exp["oil"]["ch3"])]
    fig, ax = plt.subplots(figsize=(8, 3.6), facecolor=SURFACE)
    _style(ax, grid="y")
    w = 0.36
    for i, (m, e) in enumerate(zip(model, expt)):
        ax.bar(i - w / 2, m, w, color=BLUE, label="Simulation" if i == 0 else None)
        ax.bar(i + w / 2, e, w, color=GREY, label="Experiment" if i == 0 else None)
        ax.text(i - w / 2, m + (1 if m >= 0 else -1), f"{m:+.1f}°", ha="center", va="bottom" if m >= 0 else "top",
                fontsize=10, color=INK, weight="bold")
        ax.text(i + w / 2, e + 1, f"{e:+.0f}°", ha="center", va="bottom", fontsize=10, color=INK2)
    ax.axhline(0, color=INK2, lw=1)
    ax.set_xticks(range(3))
    ax.set_xticklabels(groups, fontsize=10, color=INK)
    ax.set_ylabel("F8H2 minus CH3 (°)", fontsize=10, color=INK2)
    ax.set_ylim(-18, 38)
    ax.legend(frameon=False, fontsize=10, loc="upper left")
    ax.set_title("Does the model see fluorine's advantage? Contact angle gain of F8H2 over CH3", fontsize=12,
                 color=INK, loc="left", weight="bold")
    fig.tight_layout()
    fig.savefig(FIG / "validation.png", dpi=170, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


def agents() -> None:
    fs = _load("fault_study_v3.json")["metrics"]["setups"]
    s = json.loads((ROOT / "docs/assets/data/site.json").read_text())["agents"]
    frac = lambda t: [int(x) for x in t.split("/")]  # noqa: E731
    full = fs["full"]["primary_repeat_1"]
    chk = fs["checks"]["primary_repeat_1"]
    rows = [("Reviewer agents: planted faults caught", frac(full["faults_caught"]), GREEN),
            ("Automatic checks alone: planted faults caught", frac(chk["faults_caught"]), GREY),
            ("Reviewer agents: good runs wrongly rejected", frac(full["false_rejections"]), ORANGE),
            ("Engineer: safe fix chosen for a failed run", frac(s["engineer"]["acceptable"]), GREEN),
            ("Reporter: summaries passing every rule", frac(s["reporter"]["passing"]), GREEN)]
    fig, (a, b) = plt.subplots(1, 2, figsize=(11.5, 3.6), facecolor=SURFACE, gridspec_kw={"width_ratios": [1.55, 1]})
    _style(a)
    for i, (name, (k, n), col) in enumerate(rows):
        y = len(rows) - 1 - i
        a.barh(y, 100, color=GRID, height=0.6)
        a.barh(y, 100 * k / n, color=col, height=0.6)
        a.text(101.5, y, f"{k}/{n}", va="center", fontsize=10, color=INK, weight="bold")
    a.set_yticks(range(len(rows)))
    a.set_yticklabels([r[0] for r in reversed(rows)], fontsize=10, color=INK)
    a.set_xlim(0, 112)
    a.set_xticks([0, 50, 100])
    a.set_xticklabels(["0%", "50%", "100%"])
    a.set_title("Checking and reporting: tests with known answers", fontsize=11.5, color=INK, loc="left", weight="bold")
    _style(b, grid="y")
    sci = [s["scientist"]["B3"], s["scientist"]["B5"]]
    x = range(2)
    w = 0.36
    for i, v in enumerate(sci):
        b.bar(i - w / 2, 100 * v["agent_top3"], w, color=ORANGE, label="Scientist agent" if i == 0 else None)
        b.bar(i + w / 2, 100 * v["random_top3"], w, color=GREY, label="Random picks" if i == 0 else None)
        b.text(i - w / 2, 100 * v["agent_top3"] + 2, f"{100 * v['agent_top3']:.0f}%", ha="center", fontsize=10,
               color=INK, weight="bold")
        b.text(i + w / 2, 100 * v["random_top3"] + 2, f"{100 * v['random_top3']:.0f}%", ha="center", fontsize=10,
               color=INK2)
    b.set_xticks(list(x))
    b.set_xticklabels([f"{v['budget']} coatings picked" for v in sci], fontsize=10, color=INK)
    b.set_ylim(0, 80)
    b.set_ylabel("Chance of finding a top-3 coating", fontsize=10, color=INK2)
    b.legend(frameon=False, fontsize=10, loc="upper left")
    b.set_title("Choosing what to simulate", fontsize=11.5, color=INK, loc="left", weight="bold")
    fig.tight_layout(w_pad=3)
    fig.savefig(FIG / "agents_scorecard.png", dpi=170, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


def banner() -> None:
    from PIL import Image, ImageDraw, ImageFont
    frame = ROOT / "results" / "video_frames" / "00640.png"
    if not frame.exists():
        print("banner skipped: no saved video frame")
        return
    W, H = 2000, 560
    img = Image.new("RGB", (W, H), (0, 0, 0))
    crop = Image.open(frame).convert("RGB").crop((320, 400, 1700, 840))
    crop = crop.resize((int(crop.width * 0.86), int(crop.height * 0.86)), Image.LANCZOS)
    # fade the left edge of the render into the black background so the text sits on clean black
    ramp = 320
    mask = Image.new("L", crop.size, 255)
    mask.paste(Image.linear_gradient("L").rotate(90).resize((ramp, crop.height)), (0, 0))
    img.paste(crop, (W - crop.width - 10, (H - crop.height) // 2 + 20), mask)
    d = ImageDraw.Draw(img)
    sf = "/System/Library/Fonts/Avenir Next.ttc"
    title = ImageFont.truetype(sf, 112, index=0)
    bold = ImageFont.truetype(sf, 112, index=2)
    sub = ImageFont.truetype(sf, 34, index=0)
    small = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 22)
    x, y = 80, 120
    d.text((x, y), "Forever", font=bold, fill=(244, 246, 250))
    d.text((x + d.textlength("Forever", font=bold), y), "Free", font=bold, fill=(166, 227, 107))
    d.text((x, y + 150), "Can a fluorine-free coating repel water", font=sub, fill=(200, 210, 225))
    d.text((x, y + 196), "as well as a fluorinated one?", font=sub, fill=(200, 210, 225))
    d.text((x, y + 290), "ALL-ATOM MOLECULAR DYNAMICS  ·  AI AGENTS  ·  CSCI 596", font=small, fill=(124, 196, 255))
    del title
    img.save(FIG / "banner.png", optimize=True)


def workflow() -> None:
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
    AGENT, CODE, HW, HUMAN = ("#fde6d8", ORANGE), ("#ecebe7", INK2), ("#dceafb", BLUE), ("#dff1e4", GREEN)
    fig, ax = plt.subplots(figsize=(12, 5.4), facecolor=SURFACE)
    ax.set_xlim(0, 11.7)
    ax.set_ylim(0, 5.4)
    ax.axis("off")
    bw, bh = 2.5, 0.95
    nodes = {
        "sci": (1.35, 4.3, "Scientist", "proposes coatings", AGENT),
        "build": (4.3, 4.3, "Python code", "builds each simulation", CODE),
        "gpu": (7.25, 4.3, "GPU simulations", "Slurm arrays on CARC", HW),
        "chk": (10.35, 4.3, "Automatic checks", "fixed pass or fail rules", CODE),
        "eng": (7.25, 2.6, "Engineer", "diagnoses crashes", AGENT),
        "pro": (10.35, 2.6, "Prosecutor", "raises objections", AGENT),
        "jud": (10.35, 0.9, "Judge", "accept, reject or rerun", AGENT),
        "reg": (7.25, 0.9, "Registry", "every run, kept or not", CODE),
        "rep": (4.3, 0.9, "Reporter", "writes the summary", AGENT),
        "hum": (1.35, 0.9, "Human review", "final sign-off", HUMAN),
    }
    for x, y, t, s, (fc, ec) in nodes.values():
        ax.add_patch(FancyBboxPatch((x - bw / 2, y - bh / 2), bw, bh, boxstyle="round,pad=0.02,rounding_size=0.14",
                                    fc=fc, ec=ec, lw=1.6))
        ax.text(x, y + 0.14, t, ha="center", va="center", fontsize=12.5, weight="bold", color=INK)
        ax.text(x, y - 0.2, s, ha="center", va="center", fontsize=9.5, color=INK2)

    def arrow(a, b, label=None, rad=0.0, side=(0, 0), color=INK2, dy=0.12):
        (x1, y1), (x2, y2) = nodes[a][:2], nodes[b][:2]
        if abs(y1 - y2) < 0.01:
            sx = 1 if x2 > x1 else -1
            p1, p2 = (x1 + sx * bw / 2, y1 + side[0]), (x2 - sx * bw / 2, y2 + side[1])
        else:
            sy = 1 if y2 > y1 else -1
            p1, p2 = (x1 + side[0], y1 + sy * bh / 2), (x2 + side[1], y2 - sy * bh / 2)
        ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=16, lw=1.6, color=color,
                                     connectionstyle=f"arc3,rad={rad}"))
        if label:
            vert = abs(y1 - y2) > 0.01
            left = vert and side[0] < 0
            ax.text((p1[0] + p2[0]) / 2 + ((-0.12 if left else 0.12) if vert else 0), (p1[1] + p2[1]) / 2 + (0 if vert else dy),
                    label, ha=("right" if left else "left") if vert else "center", va="center" if vert else "bottom",
                    fontsize=9.5, color=color, style="italic")
    arrow("sci", "build")
    arrow("build", "gpu")
    arrow("gpu", "chk")
    arrow("gpu", "eng", "crashed", side=(-0.35, -0.35), color=ORANGE)
    arrow("eng", "gpu", "resubmit", side=(0.35, 0.35), color=ORANGE)
    arrow("chk", "pro")
    arrow("pro", "jud")
    arrow("jud", "reg")
    arrow("reg", "rep")
    arrow("rep", "hum")
    arrow("hum", "sci", "approves the next round", color=BLUE)
    ax.add_patch(FancyArrowPatch((nodes["eng"][0] - bw / 2, nodes["eng"][1]), (nodes["hum"][0] + bw / 2, nodes["hum"][1] + 0.25),
                                 arrowstyle="-|>", mutation_scale=16, lw=1.4, color=ORANGE, ls="--",
                                 connectionstyle="arc3,rad=0.15"))
    ax.text(4.6, 2.95, "unclear cause:\nask a human", fontsize=9, color=ORANGE, style="italic", ha="center")
    for i, (lab, (fc, ec)) in enumerate([("AI agent (Claude)", AGENT), ("Plain code", CODE), ("GPU cluster", HW),
                                          ("Human", HUMAN)]):
        x = 0.4 + i * 2.2
        ax.add_patch(FancyBboxPatch((x, 5.08), 0.28, 0.2, boxstyle="round,pad=0.01,rounding_size=0.05", fc=fc, ec=ec, lw=1.2))
        ax.text(x + 0.4, 5.18, lab, va="center", fontsize=10, color=INK)
    fig.savefig(FIG / "workflow.png", dpi=170, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


def main() -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    workflow()
    finalists()
    validation()
    agents()
    banner()


if __name__ == "__main__":
    main()
