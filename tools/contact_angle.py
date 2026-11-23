"""Contact angle of a cylindrical droplet from MD frames (requirements S1-S6).

The droplet's axis runs along y, so every frame collapses to a 2D (x, z)
cross-section. Method:
  S1  bin the water oxygens in (x - droplet centre, z), averaged over frames
  S2  locate the liquid-vapour boundary at half the bulk density
  S3  fit a circle to the boundary points, ignoring the layer within
      `exclude_A` of the surface (density oscillations there are not part of the cap)
  S4  contact angle from where the circle crosses the surface plane:
          cos(theta) = (z_surface - z_centre) / R
      Reported as mean +- block-averaged standard error
  S6  separate angles from the first and second halves of production

The surface plane is the mean height of the outermost coating atoms (the H of
CH3 end groups or the F of CF3 end groups): the same rule for every coating,
so rankings are not biased by the choice.
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares


# --- reading LAMMPS dumps ----------------------------------------------------

def read_dump(path: Path):
    """Yield (timestep, box[3x2], array[N, ncols], column names) for each frame of a text dump."""
    with open(path) as fh:
        while True:
            line = fh.readline()
            if not line:
                return
            if not line.startswith("ITEM: TIMESTEP"):
                continue
            step = int(fh.readline())
            fh.readline()
            n = int(fh.readline())
            fh.readline()
            box = np.array([[float(v) for v in fh.readline().split()[:2]] for _ in range(3)])
            cols = fh.readline().split()[2:]
            data = np.loadtxt(fh, max_rows=n, ndmin=2) if n else np.empty((0, len(cols)))
            yield step, box, data, cols


def load_xz(path: Path):
    """Return per-frame (x, z) arrays, the box, and timesteps from a dump with x and z columns."""
    frames, steps, box = [], [], None
    for step, b, data, cols in read_dump(path):
        ix, iz = cols.index("x"), cols.index("z")
        frames.append(data[:, [ix, iz]])
        steps.append(step)
        box = b
    return frames, box, np.array(steps)


# --- geometry ----------------------------------------------------------------

def centre_periodic(x: np.ndarray, lx: float) -> np.ndarray:
    """Shift x so the droplet's circular-mean centre sits at 0, in (-lx/2, lx/2]."""
    ang = 2 * np.pi * x / lx
    c = math.atan2(np.sin(ang).mean(), np.cos(ang).mean()) * lx / (2 * np.pi)
    return (x - c + lx / 2) % lx - lx / 2


def fit_circle(px: np.ndarray, pz: np.ndarray):
    """Geometric least-squares circle fit, started from the algebraic (Kasa) fit."""
    A = np.column_stack([px, pz, np.ones_like(px)])
    b = px ** 2 + pz ** 2
    c, *_ = np.linalg.lstsq(A, b, rcond=None)
    xc, zc = c[0] / 2, c[1] / 2
    r0 = math.sqrt(max(c[2] + xc ** 2 + zc ** 2, 1e-9))
    res = least_squares(lambda p: np.hypot(px - p[0], pz - p[1]) - p[2], [xc, zc, r0])
    xc, zc, r = res.x
    rms = float(np.sqrt(np.mean(res.fun ** 2)))
    return float(xc), float(zc), float(abs(r)), rms


def angle_from_circle(zc: float, r: float, z_surface: float) -> float:
    c = (z_surface - zc) / r
    if not -1.0 <= c <= 1.0:
        return float("nan")
    return math.degrees(math.acos(c))


# --- density map and boundary -------------------------------------------------

@dataclass
class AngleResult:
    angle_deg: float
    circle_xc: float
    circle_zc: float
    circle_r: float
    fit_rms_A: float
    n_points: int
    bulk_density: float
    z_surface: float


def density_map(frames_x, frames_z, lx, ly, z_surface, bin_A=1.0, zmax_above=80.0):
    half = lx / 2
    xe = np.arange(-half, half + bin_A, bin_A)
    ze = np.arange(z_surface, z_surface + zmax_above + bin_A, bin_A)
    H = np.zeros((len(xe) - 1, len(ze) - 1))
    for x, z in zip(frames_x, frames_z):
        h, _, _ = np.histogram2d(centre_periodic(x, lx), z, bins=[xe, ze])
        H += h
    rho = H / (len(frames_x) * bin_A * bin_A * ly)   # molecules / A^3
    return rho, 0.5 * (xe[1:] + xe[:-1]), 0.5 * (ze[1:] + ze[:-1])


def _crossing(profile, coords, level):
    """Outermost position where a profile, scanned from its centre outward, falls below level."""
    above = np.where(profile >= level)[0]
    if len(above) == 0:
        return None
    k = above[-1]
    if k + 1 >= len(profile):
        return None
    p0, p1 = profile[k], profile[k + 1]
    return coords[k] + (level - p0) / (p1 - p0) * (coords[k + 1] - coords[k])


def boundary_points(rho, xc, zc, z_surface, exclude_A=5.0, smooth_bins=1):
    if smooth_bins > 0:  # light box smoothing to tame shot noise
        k = 2 * smooth_bins + 1
        pad = np.pad(rho, smooth_bins, mode="edge")
        rho = sum(pad[i:i + rho.shape[0], j:j + rho.shape[1]] for i in range(k) for j in range(k)) / k ** 2

    centre_col = rho[np.abs(xc) < 6.0].mean(axis=0)
    core = (zc > z_surface + exclude_A + 3.0)
    top = _crossing(centre_col, zc, 0.5 * centre_col[core].max())
    if top is None:
        raise ValueError("no droplet found in density map")
    plateau = core & (zc < top - 4.0)
    bulk = float(np.median(centre_col[plateau])) if plateau.sum() >= 3 else float(centre_col[core].max())
    level = 0.5 * bulk

    pts = []
    mid = len(xc) // 2
    for j, z in enumerate(zc):           # rows: left and right edges
        if z < z_surface + exclude_A or z > top - 2.0:
            continue
        row = rho[:, j]
        r = _crossing(row[mid:], xc[mid:], level)
        l = _crossing(row[:mid][::-1], xc[:mid][::-1], level)
        if r is not None:
            pts.append((r, z))
        if l is not None:
            pts.append((l, z))
    for i, x in enumerate(xc):           # columns: the top of the cap
        col = rho[i, :]
        if col[core].max() < level:
            continue
        zt = _crossing(col, zc, level)
        if zt is not None and zt > z_surface + exclude_A:
            pts.append((x, zt))
    pts = np.array(pts)
    return pts, bulk


def measure(frames_x, frames_z, lx, ly, z_surface, exclude_A=5.0, bin_A=1.0) -> AngleResult:
    rho, xc, zc = density_map(frames_x, frames_z, lx, ly, z_surface, bin_A)
    pts, bulk = boundary_points(rho, xc, zc, z_surface, exclude_A)
    if len(pts) < 8:
        raise ValueError("too few boundary points for a circle fit")
    cx, cz, r, rms = fit_circle(pts[:, 0], pts[:, 1])
    return AngleResult(angle_from_circle(cz, r, z_surface), cx, cz, r, rms, len(pts), bulk, z_surface)


def analyse(frames_x, frames_z, lx, ly, z_surface, n_blocks=5, exclude_A=5.0) -> dict:
    """Full S4/S6 analysis: overall angle, block standard error, first/second half."""
    n = len(frames_x)
    overall = measure(frames_x, frames_z, lx, ly, z_surface, exclude_A)
    edges = np.linspace(0, n, n_blocks + 1).astype(int)
    blocks = []
    for a, b in zip(edges[:-1], edges[1:]):
        try:
            blocks.append(measure(frames_x[a:b], frames_z[a:b], lx, ly, z_surface, exclude_A).angle_deg)
        except ValueError:
            blocks.append(float("nan"))
    blocks = np.array(blocks)
    good = blocks[np.isfinite(blocks)]
    se = float(good.std(ddof=1) / math.sqrt(len(good))) if len(good) > 1 else float("nan")
    h = n // 2
    first = measure(frames_x[:h], frames_z[:h], lx, ly, z_surface, exclude_A).angle_deg
    second = measure(frames_x[h:], frames_z[h:], lx, ly, z_surface, exclude_A).angle_deg
    return {
        "angle_deg": overall.angle_deg,
        "angle_err_deg": se,
        "angle_first_half": first,
        "angle_second_half": second,
        "block_angles": blocks.tolist(),
        "n_frames": n,
        "fit": asdict(overall),
    }


def liquid_dump(run_dir: Path) -> Path:
    """dump_liquid.lammpstrj (hexadecane carbons) if present, else dump_water.lammpstrj (O)."""
    p = run_dir / "dump_liquid.lammpstrj"
    return p if p.exists() else run_dir / "dump_water.lammpstrj"


def surface_height(path: Path) -> float:
    """Mean z of the outermost coating atoms over all frames of the surface dump."""
    zs = [data[:, cols.index("z")].mean() for _, _, data, cols in read_dump(path)]
    return float(np.mean(zs))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("run_dir", type=Path)
    p.add_argument("--blocks", type=int, default=5)
    p.add_argument("--exclude", type=float, default=5.0, help="A above the surface to ignore")
    p.add_argument("--plot", action="store_true")
    a = p.parse_args(argv)
    frames, box, _ = load_xz(liquid_dump(a.run_dir))
    lx, ly = box[0, 1] - box[0, 0], box[1, 1] - box[1, 0]
    z0 = surface_height(a.run_dir / "dump_surface.lammpstrj")
    res = analyse([f[:, 0] for f in frames], [f[:, 1] for f in frames], lx, ly, z0, a.blocks, a.exclude)
    (a.run_dir / "contact_angle.json").write_text(json.dumps(res, indent=2))
    print(json.dumps({k: res[k] for k in ("angle_deg", "angle_err_deg", "angle_first_half",
                                         "angle_second_half", "n_frames")}, indent=2))
    if a.plot:
        plot(a.run_dir, [f[:, 0] for f in frames], [f[:, 1] for f in frames], lx, ly, z0, res)


def plot(run_dir, fx, fz, lx, ly, z0, res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rho, xc, zc = density_map(fx, fz, lx, ly, z0)
    pts, bulk = boundary_points(rho, xc, zc, z0)
    f = res["fit"]
    fig, ax = plt.subplots(figsize=(6, 3.6), dpi=150)
    ax.pcolormesh(xc, zc - z0, rho.T / bulk, cmap="Blues", vmin=0, vmax=1.4, shading="auto")
    ax.plot(pts[:, 0], pts[:, 1] - z0, ".", ms=2, color="#d9480f")
    t = np.linspace(0, 2 * np.pi, 400)
    ax.plot(f["circle_xc"] + f["circle_r"] * np.cos(t), f["circle_zc"] - z0 + f["circle_r"] * np.sin(t),
            color="#212529", lw=1)
    ax.axhline(0, color="#495057", lw=1)
    ax.set(xlim=(-lx / 2, lx / 2), ylim=(-3, max(60, f["circle_zc"] - z0 + f["circle_r"] + 8)),
           xlabel="x (Å)", ylabel="z above surface (Å)", aspect="equal",
           title=f"{run_dir.name}: θ = {res['angle_deg']:.1f} ± {res['angle_err_deg']:.1f}°")
    fig.tight_layout()
    fig.savefig(run_dir / "contact_angle.png")


if __name__ == "__main__":
    main()
