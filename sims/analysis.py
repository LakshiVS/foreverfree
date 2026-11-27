"""Screening statistics and figures (PROTOCOL 0.4, section 7).

  python -m sims.analysis finalists     # top 3 PFAS-free candidates by 3-seed mean -> results/finalists.json
  python -m sims.analysis confirm       # finalist vs F8H2 and vs CH3, Welch 95% CI, Holm -> results/confirmatory.json
  python -m sims.analysis trends        # seed-level linear model (exploratory) -> results/trends.json
  python -m sims.analysis figures       # results/figures/ranking.png, grid_heatmap.png
  python -m sims.analysis all

Inputs: results/screen_table.json (python -m sims.screen table) and the passed runs in data/runs.csv.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
FIG = RES / "figures"
F8H, CH3 = "ref_f8h", "alk_c12_d46"

# chart tokens (validated reference palette, light surface)
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
BLUE, ORANGE = "#2a78d6", "#eb6834"
SEQ = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]


def table() -> dict:
    return json.loads((RES / "screen_table.json").read_text())


def candidates(t: dict) -> dict:
    return {c: v for c, v in t.items() if v["role"] == "candidate" and c.startswith("alk_")}


def finalists(k: int = 3) -> list[str]:
    c = candidates(table())
    if len(c) < 20:
        print(f"warning: only {len(c)} of 20 candidates have passed runs")
    ranked = sorted(c, key=lambda i: (-c[i]["screen_mean"], c[i]["ci95"][1] - c[i]["ci95"][0]))
    out = {"rule": "top 3 PFAS-free candidates by 3-seed mean water angle; ties by narrower 95% CI",
           "finalists": ranked[:k],
           "ranking": [{"candidate_id": i, "screen_mean": c[i]["screen_mean"], "n_screen": c[i]["n_screen"]} for i in ranked]}
    RES.mkdir(exist_ok=True)
    (RES / "finalists.json").write_text(json.dumps(out, indent=2))
    return ranked[:k]


def welch(a, b) -> dict:
    a, b = np.asarray(a, float), np.asarray(b, float)
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    d, se = a.mean() - b.mean(), math.sqrt(va + vb)
    dof = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    half = stats.t.ppf(0.975, dof) * se
    return {"diff": float(d), "ci95": [float(d - half), float(d + half)], "p": float(2 * stats.t.sf(abs(d) / se, dof)),
            "n": [len(a), len(b)], "dof": float(dof)}


def holm(ps: list[float], alpha: float = 0.05) -> list[bool]:
    order = np.argsort(ps)
    reject, m = [False] * len(ps), len(ps)
    for rank, i in enumerate(order):
        if ps[i] <= alpha / (m - rank):
            reject[i] = True
        else:
            break
    return reject


def confirm() -> dict:
    t = table()
    fin = json.loads((RES / "finalists.json").read_text())["finalists"]
    out = {"note": "Confirmatory (PROTOCOL 7). Resolved = Holm-adjusted test rejects at 0.05 and the 95% CI excludes zero; "
                   "otherwise 'the data do not resolve a difference at this precision'.", "comparisons": {}}
    for ref in (F8H, CH3):
        rows = [(c, welch(t[c]["values"], t[ref]["values"])) for c in fin]
        rej = holm([r["p"] for _, r in rows])
        out["comparisons"][f"vs_{ref}"] = {c: {**r, "holm_reject": bool(h),
                                               "resolved": bool(h and (r["ci95"][0] > 0 or r["ci95"][1] < 0))}
                                           for (c, r), h in zip(rows, rej)}
    (RES / "confirmatory.json").write_text(json.dumps(out, indent=2))
    return out



MARGIN_DEG = 2.0  # PROTOCOL 0.4.5 equivalence margin


def classify(a, b, k: int = 3, margin: float = MARGIN_DEG) -> dict:
    """PROTOCOL 0.4.5 item 3: Welch difference a - b, Bonferroni over k comparisons."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    d, se = a.mean() - b.mean(), math.sqrt(va + vb)
    dof = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    alpha = 0.05 / k
    diff_half = stats.t.ppf(1 - alpha / 2, dof) * se    # 98.3% two-sided for k = 3
    eq_half = stats.t.ppf(1 - alpha, dof) * se          # 96.7% two-sided = two one-sided tests at alpha
    ci, eq = [d - diff_half, d + diff_half], [d - eq_half, d + eq_half]
    if ci[1] < 0:
        call = "lower"
    elif ci[0] > 0:
        call = "higher"
    elif -margin < eq[0] and eq[1] < margin:
        call = "equivalent"
    else:
        call = "inconclusive"
    return {"diff": float(d), "ci_diff": [float(x) for x in ci], "ci_equiv": [float(x) for x in eq],
            "conf_diff": 1 - alpha, "conf_equiv": 1 - 2 * alpha, "n": [len(a), len(b)], "dof": float(dof), "call": call}


def confirm2() -> dict:
    """PROTOCOL 0.4.5: finalists' fresh seeds 4-12 vs all F8H2 and CH3 seeds."""
    import csv
    rows = {r["run_id"]: r for r in csv.DictReader(open(ROOT / "data" / "runs.csv"))}
    t = table()
    fin = json.loads((RES / "finalists.json").read_text())["finalists"]
    words = {F8H: {"lower": "worse than F8H2", "higher": "better than F8H2", "equivalent": "as good as F8H2",
                   "inconclusive": "inconclusive"},
             CH3: {"lower": "worse than CH3", "higher": "better than CH3", "equivalent": "not better than CH3",
                   "inconclusive": "inconclusive"}}
    out = {"note": "PROTOCOL 0.4.5 stage 2. Finalists: fresh seeds 4-12 only (passed runs; a replacement 100+s "
                   "stands for seed s). References: all passed seeds. Welch, Bonferroni over 3 finalists, margin 2 deg.",
           "finalists": {}}
    for c in fin:
        fresh = [float(r["angle_deg"]) for rid, r in rows.items()
                 if rid.startswith(f"S_{c}_s") and r["status"] == "passed"
                 and (int(rid.rsplit("_s", 1)[1]) % 100) >= 4]
        res = {"fresh_values": fresh, "fresh_mean": float(np.mean(fresh)) if fresh else None}
        for ref in (F8H, CH3):
            r = classify(fresh, t[ref]["values"]) if len(fresh) >= 2 else {"call": "inconclusive"}
            r["answer"] = words[ref][r["call"]]
            res[f"vs_{ref}"] = r
        out["finalists"][c] = res
    out["references"] = {ref: {"n": t[ref]["n"], "mean": t[ref]["mean"]} for ref in (F8H, CH3)}
    (RES / "confirmatory_stage2.json").write_text(json.dumps(out, indent=2))
    return out

def trends() -> dict:
    """Exploratory: angle ~ b0 + b1*(chain-12) + b2*(density-3.5) + b3*product, over every passed grid seed."""
    t = candidates(table()) | {CH3: table()[CH3]}
    X, y = [], []
    for c, v in t.items():
        n, d = float(v["chain_length"]) - 12, float(v["grafting_density_per_nm2"]) - 3.5
        for a in v["values"]:
            X.append([1.0, n, d, n * d])
            y.append(a)
    X, y = np.array(X), np.array(y)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    dof = len(y) - X.shape[1]
    s2 = resid @ resid / dof
    se = np.sqrt(np.diag(s2 * np.linalg.inv(X.T @ X)))
    half = stats.t.ppf(0.975, dof) * se
    names = ["intercept (C12, 3.5/nm2)", "per carbon", "per chain/nm2", "carbon x density"]
    out = {"note": "Exploratory seed-level OLS; not a confirmatory test.", "n_runs": int(len(y)), "dof": int(dof),
           "r2": float(1 - resid @ resid / ((y - y.mean()) @ (y - y.mean()))),
           "terms": {k: {"estimate": float(b), "ci95": [float(b - h), float(b + h)]} for k, b, h in zip(names, beta, half)}}
    (RES / "trends.json").write_text(json.dumps(out, indent=2))
    return out


def _style(ax):
    ax.set_facecolor(SURFACE)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def figures() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    t = table()
    c = candidates(t) | ({CH3: t[CH3]} if CH3 in t else {})
    FIG.mkdir(parents=True, exist_ok=True)

    # 1. ranking: every candidate on the same footing, its screening mean (seeds 1-3 and their
    #    replacements, the numbers the finalists were chosen on) with a 95% CI; for the three finalists,
    #    a hollow marker one row-third lower gives the confirmatory 5-seed mean and CI (PROTOCOL 7).
    def screen_stats(v):
        if "runs" not in v:   # a table without run ids: its stored mean and CI
            return v.get("screen_mean") or v["mean"], tuple(v["ci95"])
        vals = [x for x, rid in zip(v["values"], v["runs"]) if int(rid.rsplit("_s", 1)[1]) not in (4, 5)]
        m = float(np.mean(vals))
        if len(vals) < 2:
            return m, (m, m)
        half = float(stats.t.ppf(0.975, len(vals) - 1) * np.std(vals, ddof=1) / math.sqrt(len(vals)))
        return m, (m - half, m + half)
    fin = json.loads((RES / "finalists.json").read_text())["finalists"] if (RES / "finalists.json").exists() else []
    sc = {i: screen_stats(c[i]) for i in c if i != CH3}
    if CH3 in c:   # a reference, measured with 5 seeds from the start (protocol 0.3)
        sc[CH3] = (c[CH3]["mean"], tuple(c[CH3]["ci95"]))
    order = sorted(c, key=lambda i: sc[i][0])
    fig, ax = plt.subplots(figsize=(7.5, 0.32 * len(order) + 1.9), facecolor=SURFACE)
    _style(ax)
    if F8H in t:
        lo, hi = t[F8H]["ci95"]
        ax.axvspan(lo, hi, color=ORANGE, alpha=0.14, linewidth=0)
        ax.axvline(t[F8H]["mean"], color=ORANGE, linewidth=2)
        ax.text(lo, len(order) - 0.3, "F8H2 (fluorinated) ", color=INK2, fontsize=9, va="bottom", ha="right")
    for y, i in enumerate(order):
        m, ci = sc[i]
        ax.plot(ci, [y, y], color=BLUE, linewidth=2, solid_capstyle="round")
        ax.plot(m, y, "o", markersize=7, color=BLUE, markeredgecolor=SURFACE, markeredgewidth=2,
                label="screening, seeds 1–3" if y == 0 else None)
        if i in fin and c[i]["n"] > c[i]["n_screen"]:
            yy = y - 0.33
            ax.plot(c[i]["ci95"], [yy, yy], color=INK, linewidth=1.5, solid_capstyle="round")
            ax.plot(c[i]["mean"], yy, "o", markersize=6, color=SURFACE, markeredgecolor=INK, markeredgewidth=1.6,
                    label="finalist, all 5 seeds" if i == fin[0] else None)
    labels = [f"C{c[i]['chain_length']}, {c[i]['grafting_density_per_nm2']}/nm²" + ("  (CH3 ref.)" if i == CH3 else "")
              for i in order]
    ax.set_yticks(range(len(order)), labels, color=INK)
    ax.set_xlabel("Water contact angle (°), mean and 95% CI over seeds", color=INK2, fontsize=10)
    ax.set_title("PFAS-free alkyl monolayers vs the fluorinated reference", color=INK, fontsize=12, loc="left")
    ax.legend(frameon=False, fontsize=9, loc="lower right", labelcolor=INK)
    fig.tight_layout()
    fig.savefig(FIG / "ranking.png", dpi=160)
    plt.close(fig)

    # 2. grid heat map: chain length x packing density, cell = mean angle (sequential blue)
    lengths, dens = [6, 8, 10, 12, 14, 16, 18], [2.5, 3.5, 4.6]
    M = np.full((len(dens), len(lengths)), np.nan)
    for i, v in c.items():
        M[dens.index(float(v["grafting_density_per_nm2"])), lengths.index(int(v["chain_length"]))] = v["mean"]
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("seq", SEQ).with_extremes(bad=GRID)
    fig, ax = plt.subplots(figsize=(7.5, 3.2), facecolor=SURFACE)
    im = ax.imshow(M, cmap=cmap, aspect="auto", origin="lower")
    ax.set_xticks(range(len(lengths)), [f"C{n}" for n in lengths], color=INK)
    ax.set_yticks(range(len(dens)), [f"{d}" for d in dens], color=INK)
    ax.set_xlabel("Chain length (carbons)", color=INK2)
    ax.set_ylabel("Chains per nm²", color=INK2)
    vmin, vmax = np.nanmin(M), np.nanmax(M)
    for (r, k), val in np.ndenumerate(M):
        if np.isfinite(val):
            dark = (val - vmin) / max(vmax - vmin, 1e-9) > 0.45
            ax.text(k, r, f"{val:.1f}", ha="center", va="center", fontsize=9, color="#ffffff" if dark else INK)
        else:  # no passed run: every seed and its replacement crashed (docs/human-decisions.md)
            ax.text(k, r, "set-up\nfailure", ha="center", va="center", fontsize=8, color=INK2)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xticks(np.arange(-0.5, len(lengths)), minor=True)
    ax.set_yticks(np.arange(-0.5, len(dens)), minor=True)
    ax.grid(which="minor", color=SURFACE, linewidth=2)
    ax.tick_params(which="both", length=0)
    cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    cb.set_label("Mean water contact angle (°)", color=INK2)
    cb.outline.set_visible(False)
    ax.set_title("Water contact angle across the alkyl grid", color=INK, fontsize=12, loc="left")
    fig.tight_layout()
    fig.savefig(FIG / "grid_heatmap.png", dpi=160)
    plt.close(fig)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["finalists", "confirm", "confirm2", "trends", "figures", "all"])
    a = ap.parse_args(argv)
    if a.cmd in ("finalists", "all"):
        print("finalists:", finalists())
    if a.cmd in ("confirm", "all"):
        for ref, rows in confirm()["comparisons"].items():
            for k, r in rows.items():
                print(f"{k} {ref}: {r['diff']:+.1f} [{r['ci95'][0]:+.1f}, {r['ci95'][1]:+.1f}] p={r['p']:.3f} "
                      f"{'RESOLVED' if r['resolved'] else 'not resolved'}")
    if a.cmd == "confirm2":
        for c, v in confirm2()["finalists"].items():
            for ref in (F8H, CH3):
                r = v[f"vs_{ref}"]
                print(f"{c} vs {ref}: {r.get('diff', float('nan')):+.2f} n={r.get('n')} -> {r['answer']}")
    if a.cmd in ("trends", "all"):
        tr = trends()
        for k, v in tr["terms"].items():
            print(f"{k:28s} {v['estimate']:+.2f} [{v['ci95'][0]:+.2f}, {v['ci95'][1]:+.2f}]")
    if a.cmd in ("figures", "all"):
        figures()
        print("figures in", FIG)


if __name__ == "__main__":
    main()
