"""A9 pre-check: validate a built system before any GPU time is spent.

Checks atom counts against the header, net charge, that every atom is in the
box, and that no two atoms more than two bonds apart sit closer than a limit.
The 1,000-step smoke run (protocol 'smoke' in lammps_io.py) is the second half
of A9 and is run by the caller.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree


def read_data(path: Path):
    lines = path.read_text().splitlines()
    header, sections, cur = {}, {}, None
    for ln in lines[1:]:
        s = ln.split("#")[0].strip()
        if not s:
            continue
        parts = s.split()
        if parts[0][0].isalpha():
            cur = s.split()[0]
            sections[cur] = []
            continue
        if cur is None:
            if parts[-1] in ("xhi", "yhi", "zhi"):
                header[" ".join(parts[2:])] = (float(parts[0]), float(parts[1]))
            else:
                header[" ".join(parts[1:])] = int(parts[0])
        else:
            sections[cur].append(parts)
    atoms = np.array(sections["Atoms"], float)
    bonds = np.array(sections.get("Bonds", []), int)
    return header, atoms, bonds


def run_checks(run_dir: Path, min_dist: float = 1.2) -> dict:
    header, atoms, bonds = read_data(run_dir / "system.data")
    res = {}
    res["atom_count"] = {"ok": bool(len(atoms) == header["atoms"]), "value": len(atoms)}
    q = atoms[:, 3].sum()
    res["net_charge"] = {"ok": bool(abs(q) < 1e-3), "value": round(float(q), 6)}

    (xlo, xhi), (ylo, yhi), (zlo, zhi) = header["xlo xhi"], header["ylo yhi"], header["zlo zhi"]
    xyz = atoms[:, 4:7]
    # x and y are periodic (LAMMPS remaps them on read); z is a fixed boundary
    inside = (xyz[:, 2] > zlo) & (xyz[:, 2] < zhi)
    res["inside_box"] = {"ok": bool(inside.all()), "value": int((~inside).sum())}

    # neighbours within two bonds are excluded from the overlap test
    n = len(atoms)
    nbr = [set() for _ in range(n)]
    for _, _, i, j in bonds:
        nbr[i - 1].add(j - 1)
        nbr[j - 1].add(i - 1)
    excl = [set(s) | {k for m in s for k in nbr[m]} for s in nbr]
    span = np.array([xhi - xlo, yhi - ylo, 10 * (zhi - zlo)])
    wrapped = xyz - np.array([xlo, ylo, zlo])
    wrapped[:, :2] %= span[:2]
    tree = cKDTree(wrapped, boxsize=span)
    pairs = tree.query_pairs(min_dist, output_type="ndarray")
    bad = [(int(i), int(j)) for i, j in pairs if j not in excl[i]]
    res["no_overlaps"] = {"ok": not bad, "value": len(bad), "limit_A": min_dist,
                          "examples": [[i + 1, j + 1, round(float(np.linalg.norm(wrapped[i] - wrapped[j])), 3)]
                                       for i, j in bad[:5]]}

    lx, ly = xhi - xlo, yhi - ylo
    res["box_size"] = {"ok": bool(lx > 24.0 and ly > 24.0), "value": [lx, ly, zhi - zlo]}
    res["passed"] = bool(all(v["ok"] for v in res.values() if isinstance(v, dict)))
    return res


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("run_dir", type=Path)
    a = p.parse_args(argv)
    res = run_checks(a.run_dir)
    (a.run_dir / "precheck.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["passed"] else 1)


if __name__ == "__main__":
    main()
