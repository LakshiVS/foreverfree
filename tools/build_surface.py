"""Build an all-atom monolayer + cylindrical water droplet and write a LAMMPS data file.

Model surface: a hexagonal array of all-trans chains whose bottom CH3 (CB + 3 HB)
is frozen in place, so no gold or silica substrate is simulated. The water
never gets near the anchors (the monolayer is ~1.5 nm thick), so the substrate
is irrelevant to the contact angle.

Chain, from the anchor up:  CB(H3) - [CH2] x n_ch2 - [CF2] x (n_fluoro - 1) - CF3
  n_fluoro = 0  ->  CH3-terminated alkyl chain       (e.g. C12: n_ch2 = 10)
  n_fluoro = 1  ->  CF3-terminated hydrocarbon       (only the end group fluorinated)
  n_fluoro = 8  ->  semi-fluorinated F8Hn telomer    (the PFAS-type baseline)

The water starts as a lattice block spanning the periodic y direction, placed
3 A above the monolayer, and relaxes into a cylinder whose axis is along y.
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from tools import forcefield as ff

WATER_NUMBER_DENSITY = 0.03343  # molecules / A^3 at 300 K, 1 bar


@dataclass
class SurfaceSpec:
    name: str
    n_ch2: int = 10            # CH2 units between the anchor and the fluorinated part
    n_fluoro: int = 0          # fluorinated carbons at the top (0 = CH3 end)
    density_per_nm2: float = 4.6
    target_lx: float = 130.0   # A, across the droplet
    target_ly: float = 50.0    # A, along the cylinder axis
    n_water: int = 3000
    vacuum_above: float = 60.0  # A above the initial water block
    seed: int = 1               # water orientations
    droplet_x_shift: float = 0.0  # A; replicas move the initial droplet along x
    liquid: str = "water"         # "water" (SPC/E) or "hexadecane" (L-OPLS)
    n_hexadecane: int = 160       # molecules, if liquid == "hexadecane"


@dataclass
class System:
    types: list = field(default_factory=list)      # per-atom type name
    pos: list = field(default_factory=list)        # per-atom xyz
    mol: list = field(default_factory=list)        # per-atom molecule id
    bonds: list = field(default_factory=list)      # (i, j) 0-based
    box: tuple = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    def add(self, t, xyz, mol):
        self.types.append(t)
        self.pos.append(np.asarray(xyz, float))
        self.mol.append(mol)
        return len(self.types) - 1


def _unit(v):
    return v / np.linalg.norm(v)


def _perp(e):
    trial = np.array([1.0, 0.0, 0.0]) if abs(e[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    p1 = _unit(np.cross(e, trial))
    return p1, np.cross(e, p1)


def _end_substituents(r_i, r_nbr, length, theta_deg):
    """Three substituents on an end carbon, staggered around the C-C bond."""
    e = _unit(r_i - r_nbr)
    p1, p2 = _perp(e)
    a = math.radians(180.0 - theta_deg)
    return [r_i + length * (e * math.cos(a) + math.sin(a) * (p1 * math.cos(phi) + p2 * math.sin(phi)))
            for phi in (0.0, 2 * math.pi / 3, 4 * math.pi / 3)]


def _mid_substituents(r_i, r_a, r_b, length, xcx_deg):
    """Two substituents on a chain carbon with backbone neighbours a and b."""
    u = _unit((r_i - r_a) + (r_i - r_b))
    v = _unit(np.cross(r_a - r_i, r_b - r_i))
    h = math.radians(xcx_deg / 2.0)
    return [r_i + length * (u * math.cos(h) + s * v * math.sin(h)) for s in (1.0, -1.0)]


def chain_template(spec: SurfaceSpec):
    """Atom types and local coordinates of one vertical all-trans chain, anchor at the origin."""
    _, r_cc = ff.BONDS[("CT", "CT")]
    _, th_ccc = ff.ANGLES[("CT", "CT", "CT")]
    _, r_ch = ff.BONDS[("CT", "HC")]
    _, r_cf = ff.BONDS[("CT", "F")]
    half = math.radians(th_ccc / 2.0)
    dz, dx = r_cc * math.sin(half), r_cc * math.cos(half) / 2.0

    if spec.n_fluoro == 0:
        backbone = ["CB"] + ["CT2"] * spec.n_ch2 + ["CT3"]
    else:
        backbone = ["CB"] + ["CT2"] * spec.n_ch2 + ["CF2"] * (spec.n_fluoro - 1) + ["CF3"]
    n = len(backbone)
    cpos = [np.array([dx if k % 2 else -dx, 0.0, k * dz]) for k in range(n)]

    types, pos, bonds = list(backbone), list(cpos), [(k, k + 1) for k in range(n - 1)]
    for k, ct in enumerate(backbone):
        if ct == "CB":
            subs = _end_substituents(cpos[0], cpos[1], r_ch, 110.7)
            stype = "HB"
        elif ct == "CT3":
            subs = _end_substituents(cpos[k], cpos[k - 1], r_ch, 110.7)
            stype = "HT"
        elif ct == "CF3":
            subs = _end_substituents(cpos[k], cpos[k - 1], r_cf, 109.5)
            stype = "FT"
        elif ct == "CT2":
            subs = _mid_substituents(cpos[k], cpos[k - 1], cpos[k + 1], r_ch, 107.8)
            stype = "HC"
        else:  # CF2
            subs = _mid_substituents(cpos[k], cpos[k - 1], cpos[k + 1], r_cf, 109.1)
            stype = "F"
        for s in subs:
            types.append(stype)
            pos.append(s)
            bonds.append((k, len(pos) - 1))
    return types, np.array(pos), bonds


def hex_lattice(density_per_nm2, target_lx, target_ly):
    area = 100.0 / density_per_nm2                  # A^2 per chain
    d = math.sqrt(2.0 * area / math.sqrt(3.0))      # nearest-neighbour spacing
    row = d * math.sqrt(3.0) / 2.0
    nx = max(2, round(target_lx / d))
    ny = max(2, 2 * round(target_ly / (2 * row)))   # even, so y is periodic
    sites = [((i + 0.5 * (j % 2) + 0.25) * d, (j + 0.5) * row) for j in range(ny) for i in range(nx)]
    return np.array(sites), nx * d, ny * row, d


def _water_orientations(rng, n):
    r, th = ff.SPCE_GEOMETRY["r_OH"], math.radians(ff.SPCE_GEOMETRY["theta_HOH"])
    local = np.array([[0, 0, 0],
                      [r * math.sin(th / 2), 0, r * math.cos(th / 2)],
                      [-r * math.sin(th / 2), 0, r * math.cos(th / 2)]])
    out = []
    for _ in range(n):
        q = rng.normal(size=4)
        q /= np.linalg.norm(q)
        w, x, y, z = q
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        out.append(local @ R.T)
    return out


def build(spec: SurfaceSpec) -> tuple[System, dict]:
    rng = np.random.default_rng(spec.seed)
    sites, lx, ly, spacing = hex_lattice(spec.density_per_nm2, spec.target_lx, spec.target_ly)
    ctypes, cpos, cbonds = chain_template(spec)

    sysm = System()
    z_anchor = 2.0
    for m, (x, y) in enumerate(sites, start=1):
        base = len(sysm.types)
        for t, p in zip(ctypes, cpos):
            sysm.add(t, p + np.array([x, y, z_anchor]), m)
        sysm.bonds += [(base + i, base + j) for i, j in cbonds]
    n_chain_atoms = len(sysm.types)
    z_top = max(p[2] for p in sysm.pos)

    if spec.liquid == "hexadecane":
        # block of all-trans molecules along x, spanning y; it melts during equilibration
        from tools.hexadecane import add_block
        ax, nx = 22.0, 2
        ny = max(1, round(ly / 4.8))
        ay, az = ly / ny, 4.8
        nz = math.ceil(spec.n_hexadecane / (nx * ny))
        origin = (lx / 2.0 - nx * ax / 2.0 + spec.droplet_x_shift, 0.0, z_top + 3.0)
        mol_end = add_block(sysm, origin, nx, ny, nz, ax, ay, az, len(sites) + 1, rng,
                            n_max=spec.n_hexadecane)
        n_liquid = mol_end - (len(sites) + 1)
    else:
        # water block: lattice spanning y, roughly square cross-section in x-z
        a = WATER_NUMBER_DENSITY ** (-1.0 / 3.0)
        nyw = max(1, round(ly / a))
        ay = ly / nyw
        per_layer = spec.n_water / nyw
        nxw = max(1, round(math.sqrt(per_layer)))
        nzw = math.ceil(per_layer / nxw)
        x0 = lx / 2.0 - (nxw - 1) * a / 2.0 + spec.droplet_x_shift
        z0 = z_top + 3.0 + 1.0
        sites_w = [(x0 + i * a, (j + 0.5) * ay, z0 + k * a)
                   for k in range(nzw) for j in range(nyw) for i in range(nxw)][: spec.n_water]

        # random orientations, rejecting any that put an H within 1.7 A of another
        # molecule's atom (minimum image in the periodic y direction)
        placed = np.empty((0, 3))
        mol = len(sites) + 1
        for (x, y, z) in sites_w:
            o = np.array([x, y, z])
            near = placed[np.abs(placed[:, 2] - z) < 4.0] if len(placed) else placed
            for orient in _water_orientations(rng, 100):
                hs = orient[1:] + o
                if len(near):
                    d = near[None, :, :] - hs[:, None, :]
                    d[..., 1] -= ly * np.round(d[..., 1] / ly)
                    if np.min(np.linalg.norm(d, axis=-1)) < 1.7:
                        continue
                break
            io = sysm.add("OW", o, mol)
            h1 = sysm.add("HW", hs[0], mol)
            h2 = sysm.add("HW", hs[1], mol)
            sysm.bonds += [(io, h1), (io, h2)]
            placed = np.vstack([placed, o, hs])
            mol += 1
        n_liquid = len(sites_w)

    z_water_top = max(p[2] for p in sysm.pos[n_chain_atoms:])
    sysm.box = (0.0, lx, 0.0, ly, z_anchor - 2.0, z_water_top + spec.vacuum_above)
    # x, y are periodic: atoms a little outside are left unwrapped on purpose, so
    # read_data remaps them and sets image flags that keep each chain whole.
    meta = {
        "spec": asdict(spec),
        "n_chains": len(sites),
        "chain_spacing_A": spacing,
        "actual_density_per_nm2": len(sites) / (lx * ly / 100.0),
        "liquid": spec.liquid,
        "n_liquid_molecules": n_liquid,
        "n_water": n_liquid if spec.liquid == "water" else 0,
        "n_atoms": len(sysm.types),
        "box": sysm.box,
        "initial_monolayer_top_z": z_top,
    }
    return sysm, meta


# --- topology + LAMMPS data file --------------------------------------------

def _topology(sysm: System):
    n = len(sysm.types)
    nbr = [[] for _ in range(n)]
    for i, j in sysm.bonds:
        nbr[i].append(j)
        nbr[j].append(i)
    angles = [(a, b, c) for b in range(n) for ia, a in enumerate(nbr[b]) for c in nbr[b][ia + 1:]]
    dihedrals = []
    for b, c in sysm.bonds:
        for a in nbr[b]:
            if a == c:
                continue
            for d in nbr[c]:
                if d in (b, a):
                    continue
                dihedrals.append((a, b, c, d))
    return angles, dihedrals


def write_data(sysm: System, path: Path) -> dict:
    """Write a LAMMPS 'full' data file. Returns the numeric type maps for the input script."""
    angles, dihedrals = _topology(sysm)
    cls = lambda t: ff.ATOM_TYPES[t][4]
    order = [t for t in ff.ATOM_TYPES if t in set(sysm.types)]
    atype = {t: k + 1 for k, t in enumerate(order)}

    def collect(items, keyf):
        keys = {}
        for it in items:
            k = keyf(*[sysm.types[i] for i in it])
            keys.setdefault(k, len(keys) + 1)
        return keys

    bkey = lambda a, b: tuple(sorted((a, b)))
    akey = lambda a, b, c: (min(a, c), b, max(a, c))
    dkey = lambda a, b, c, d: min((a, b, c, d), (d, c, b, a))
    btypes, at, dt = collect(sysm.bonds, bkey), collect(angles, akey), collect(dihedrals, dkey)

    lo = sysm.box
    L = [f"ForeverFree all-atom system (generated by tools/build_surface.py)", ""]
    L += [f"{len(sysm.types)} atoms", f"{len(sysm.bonds)} bonds", f"{len(angles)} angles",
          f"{len(dihedrals)} dihedrals", "",
          f"{len(atype)} atom types", f"{len(btypes)} bond types", f"{len(at)} angle types",
          f"{len(dt)} dihedral types", "",
          f"{lo[0]:.6f} {lo[1]:.6f} xlo xhi", f"{lo[2]:.6f} {lo[3]:.6f} ylo yhi",
          f"{lo[4]:.6f} {lo[5]:.6f} zlo zhi", "", "Masses", ""]
    L += [f"{atype[t]} {ff.ATOM_TYPES[t][0]:.4f}  # {t}" for t in order]
    L += ["", "Pair Coeffs # lj/cut/coul/long", ""]
    for t in order:
        _, _, sig, eps, _, _ = ff.ATOM_TYPES[t]
        L.append(f"{atype[t]} {eps:.6f} {sig if sig > 0 else 1.0:.4f}  # {t}")
    L += ["", "Bond Coeffs # harmonic", ""]
    for k, i in btypes.items():
        K, r0 = ff.lookup(ff.BONDS, ff.bond_key(cls(k[0]), cls(k[1])), "bond")
        L.append(f"{i} {K:.4f} {r0:.4f}  # {'-'.join(k)}")
    L += ["", "Angle Coeffs # harmonic", ""]
    for k, i in at.items():
        K, t0 = ff.lookup(ff.ANGLES, ff.angle_key(*map(cls, k)), "angle")
        L.append(f"{i} {K:.4f} {t0:.4f}  # {'-'.join(k)}")
    L += ["", "Dihedral Coeffs # opls", ""]
    for k, i in dt.items():
        v = ff.dihedral_params(k)
        L.append(f"{i} {v[0]:.4f} {v[1]:.4f} {v[2]:.4f} {v[3]:.4f}  # {'-'.join(k)}")
    L += ["", "Atoms # full", ""]
    for i, (t, p, m) in enumerate(zip(sysm.types, sysm.pos, sysm.mol), start=1):
        L.append(f"{i} {m} {atype[t]} {ff.ATOM_TYPES[t][1]:.4f} {p[0]:.5f} {p[1]:.5f} {p[2]:.5f}")
    L += ["", "Bonds", ""]
    for n, (i, j) in enumerate(sysm.bonds, start=1):
        L.append(f"{n} {btypes[bkey(sysm.types[i], sysm.types[j])]} {i + 1} {j + 1}")
    L += ["", "Angles", ""]
    for n, (a, b, c) in enumerate(angles, start=1):
        L.append(f"{n} {at[akey(*[sysm.types[x] for x in (a, b, c)])]} {a + 1} {b + 1} {c + 1}")
    L += ["", "Dihedrals", ""]
    for n, q in enumerate(dihedrals, start=1):
        L.append(f"{n} {dt[dkey(*[sysm.types[x] for x in q])]} " + " ".join(str(x + 1) for x in q))
    path.write_text("\n".join(L) + "\n")

    hydrogen = {"HC", "HT", "HW", "LH2", "LH3"}  # HB is frozen, so never SHAKEn
    return {
        "atom_types": atype,
        "bond_types": {"-".join(k): v for k, v in btypes.items()},
        "angle_types": {"-".join(k): v for k, v in at.items()},
        "shake_bond_types": sorted(v for k, v in btypes.items() if hydrogen & set(k) and "HB" not in k),
        "shake_angle_types": sorted(v for k, v in at.items() if k == ("HW", "OW", "HW")),
        "parameter_set": ff.PARAMETER_SET,
        "n_angles": len(angles),
        "n_dihedrals": len(dihedrals),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("out_dir", type=Path)
    p.add_argument("--name", required=True)
    p.add_argument("--n-ch2", type=int, default=10)
    p.add_argument("--n-fluoro", type=int, default=0)
    p.add_argument("--density", type=float, default=4.6, help="chains per nm^2")
    p.add_argument("--n-water", type=int, default=3000)
    p.add_argument("--lx", type=float, default=130.0)
    p.add_argument("--ly", type=float, default=50.0)
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args(argv)
    spec = SurfaceSpec(a.name, a.n_ch2, a.n_fluoro, a.density, a.lx, a.ly, a.n_water, seed=a.seed)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    sysm, meta = build(spec)
    meta["lammps"] = write_data(sysm, a.out_dir / "system.data")
    (a.out_dir / "system.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps({k: meta[k] for k in ("n_chains", "actual_density_per_nm2", "n_water", "n_atoms")}))


if __name__ == "__main__":
    main()
