"""Interfacial density profiles: water and coating atoms versus height at the solid-liquid interface.

From the production render frames (all atoms), for each run:
  * water oxygen number density in the droplet core (|x - centre| < CORE_A), normalised by bulk
    SPC/E water (0.03343 per A^3), in 0.25 A bins of height above the surface plane;
  * coating heavy atoms (C) and fluorine (F) number densities over the whole box, same bins.
Height is measured from the mean height of the outermost coating atoms (the same surface plane
the contact-angle code uses). Seeds of one surface are averaged; the spread is the seed SD.

  (CARC) python -m tools.density_profile runs/B_ch3_s? runs/B_cf3_s? runs/B_f8h_s?   # results/density_profiles.json
  python -m tools.density_profile --plot                                              # results/figures/density_profiles.png
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BULK = 0.03343
CORE_A = 12.0
EDGES = np.arange(-14.0, 20.0 + 1e-9, 0.25)
HEAVY_C = {"CT2", "CT3", "CB", "CF2", "CF3"}
FLUOR = {"F", "FT"}


def profile(run: Path) -> dict:
    from tools.contact_angle import read_dump, surface_height
    meta = json.loads((run / "system.json").read_text())
    names = {v: k for k, v in meta["lammps"]["atom_types"].items()}
    z0 = surface_height(run / "dump_surface.lammpstrj")
    h_w, h_c, h_f, nfr, area_core, area_box = 0, 0, 0, 0, 0.0, 0.0
    for step, box, data, cols in read_dump(run / "dump_render.lammpstrj"):
        if step == 0:
            continue
        lx, ly = box[0, 1] - box[0, 0], box[1, 1] - box[1, 0]
        t = np.array([names[int(v)] for v in data[:, cols.index("type")]])
        x, z = data[:, cols.index("x")], data[:, cols.index("z")] - z0
        o = t == "OW"
        ang = 2 * np.pi * (x[o] - box[0, 0]) / lx
        cx = box[0, 0] + lx * (np.arctan2(np.sin(ang).mean(), np.cos(ang).mean()) % (2 * np.pi)) / (2 * np.pi)
        dx = (x - cx + lx / 2) % lx - lx / 2
        h_w = h_w + np.histogram(z[o & (np.abs(dx) < CORE_A)], EDGES)[0]
        h_c = h_c + np.histogram(z[np.isin(t, list(HEAVY_C))], EDGES)[0]
        h_f = h_f + np.histogram(z[np.isin(t, list(FLUOR))], EDGES)[0]
        area_core, area_box, nfr = area_core + 2 * CORE_A * ly, area_box + lx * ly, nfr + 1
    dz = EDGES[1] - EDGES[0]
    return {"run": run.name, "surface": meta.get("surface"), "frames": nfr,
            "water_rel": (h_w / (area_core * dz) / BULK).tolist(),
            "coating_C": (h_c / (area_box * dz)).tolist(), "coating_F": (h_f / (area_box * dz)).tolist()}


def crossing(z: np.ndarray, w: np.ndarray, level: float = 0.5) -> float | None:
    """Height where water first rises through `level` x bulk, linearly interpolated between bins."""
    idx = np.where((z > -2) & (w >= level))[0]
    if not len(idx):
        return None
    i = idx[0]
    if i == 0 or w[i - 1] >= level:
        return float(z[i])
    return float(z[i - 1] + (level - w[i - 1]) / (w[i] - w[i - 1]) * (z[i] - z[i - 1]))


def summarise(profiles: list[dict]) -> dict:
    z = 0.5 * (EDGES[1:] + EDGES[:-1])
    out = {"z_A": z.tolist(), "core_half_width_A": CORE_A, "bulk_per_A3": BULK, "surfaces": {}}
    for s in sorted({p["surface"] for p in profiles}):
        ps = [p for p in profiles if p["surface"] == s]
        w = np.array([p["water_rel"] for p in ps])
        mean = w.mean(0)
        per_seed = [crossing(z, np.array(p["water_rel"])) for p in ps]
        out["surfaces"][s] = {"n_seeds": len(ps), "runs": [p["run"] for p in ps],
                              "water_rel_mean": mean.tolist(), "water_rel_sd": w.std(0, ddof=1).tolist(),
                              "coating_C": np.mean([p["coating_C"] for p in ps], 0).tolist(),
                              "coating_F": np.mean([p["coating_F"] for p in ps], 0).tolist(),
                              "half_bulk_height_A": crossing(z, mean),
                              "half_bulk_height_per_seed_A": per_seed,
                              "half_bulk_height_seed_mean_sd": [float(np.mean(per_seed)), float(np.std(per_seed, ddof=1))],
                              "first_peak_rel": float(mean[(z > 0) & (z < 8)].max()),
                              "water_rel_per_seed": w.tolist()}
    return out


def plot() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = json.loads((ROOT / "results" / "density_profiles.json").read_text())
    z = np.array(d["z_A"])
    SURF, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
    colors = {"ch3": "#2a78d6", "f8h": "#eb6834", "cf3": "#1baf7a"}
    label = {"ch3": "CH3 (C12 alkyl)", "f8h": "F8H2 (fluorotelomer)", "cf3": "CF3-capped"}
    fig, (ax, bx) = plt.subplots(2, 1, figsize=(7.5, 6.2), sharex=True, facecolor=SURF,
                                 gridspec_kw={"height_ratios": [2.2, 1]})
    for a in (ax, bx):
        a.set_facecolor(SURF)
        for s in ("top", "right"):
            a.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            a.spines[s].set_color(GRID)
        a.tick_params(colors=INK2, labelsize=9)
        a.grid(color=GRID, linewidth=0.8)
        a.set_axisbelow(True)
        a.axvline(0, color=INK2, linewidth=1, linestyle=(0, (3, 3)))
    for s in ("ch3", "cf3", "f8h"):
        if s not in d["surfaces"]:
            continue
        v = d["surfaces"][s]
        m, sd = np.array(v["water_rel_mean"]), np.array(v["water_rel_sd"])
        ax.fill_between(z, m - sd, m + sd, color=colors[s], alpha=0.15, linewidth=0)
        ax.plot(z, m, color=colors[s], linewidth=2, label=f"{label[s]}  (n={v['n_seeds']})")
        bx.plot(z, np.array(v["coating_C"]) + np.array(v["coating_F"]), color=colors[s], linewidth=2)
    ax.axhline(1.0, color=INK2, linewidth=1)
    ax.text(-7.6, 1.03, "bulk water", color=INK2, fontsize=9, ha="left", va="bottom")
    bx.set_xlim(-8, 14)
    ax.set_ylabel("Water density / bulk", color=INK2)
    ax.set_title("Water at the coating surface (droplet core, mean ± seed SD)", color=INK, fontsize=12, loc="left")
    ax.legend(frameon=False, fontsize=9, labelcolor=INK)
    bx.set_ylabel("Coating C + F\n(atoms per Å³)", color=INK2)
    bx.set_xlabel("Height above the outermost coating atoms (Å)", color=INK2)
    fig.tight_layout()
    (ROOT / "results" / "figures").mkdir(parents=True, exist_ok=True)
    fig.savefig(ROOT / "results" / "figures" / "density_profiles.png", dpi=160)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="*", type=Path)
    ap.add_argument("--plot", action="store_true")
    a = ap.parse_args(argv)
    if a.runs:
        out = summarise([profile(r) for r in a.runs if r.is_dir()])
        (ROOT / "results").mkdir(exist_ok=True)
        (ROOT / "results" / "density_profiles.json").write_text(json.dumps(out))
        for s, v in out["surfaces"].items():
            print(f"{s}: water reaches half bulk at {v['half_bulk_height_A']:+.3f} A "
                  f"(seeds {', '.join(f'{x:+.3f}' for x in v['half_bulk_height_per_seed_A'])}), first peak {v['first_peak_rel']:.2f}")
    if a.plot:
        plot()


if __name__ == "__main__":
    main()
