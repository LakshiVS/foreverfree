"""OPLS-AA + SPC/E parameters for the all-atom tier, in LAMMPS 'real' units.

Source of every number: the OPLS-AA files distributed with GROMACS
(share/top/oplsaa.ff/ffnonbonded.itp and ffbonded.itp), converted from
GROMACS units (kJ/mol, nm, Ryckaert-Bellemans dihedrals) by the functions
below, so the conversion itself is unit-tested rather than hand-copied.

  alkanes          Jorgensen, Maxwell, Tirado-Rives, JACS 118, 11225 (1996)
  perfluoroalkanes Watkins & Jorgensen, J Phys Chem A 105, 4118 (2001)
                   (nonbonded + charges; the GROMACS file uses the generic
                   hydrocarbon CT-CT-CT-CT torsion for the fluorinated backbone,
                   so the PTFE-style helical twist is not reproduced. This is
                   noted as a limitation; it matters little for which atoms face
                   the water.)
  water            SPC/E, Berendsen, Grigera, Straatsma, J Phys Chem 91, 6269 (1987)
  L-OPLS           Siu, Pluhackova & Boeckmann, J Chem Theory Comput 8, 1459 (2012),
                   Table 2 (read from the article): hydrocarbon charges C(H3) -0.222,
                   C(H2) -0.148, H +0.074; methylene-H epsilon 0.110 kJ/mol; new
                   CT-CT-CT-CT torsion. Everything else is kept from OPLS-AA.

Parameter sets: "lopls" (PROTOCOL 0.3, default) or "opls" (reproduces 0.2 runs);
switch with use("opls"). L-OPLS is applied to hydrocarbon atoms only (coating
chains and hexadecane); perfluoroalkyl atoms and any dihedral that contains a
fluorinated carbon keep their OPLS-AA parameters.

Combining rule: geometric for sigma and epsilon. 1-4 scaling: 0.5 / 0.5.
"""
from __future__ import annotations

KJ = 1.0 / 4.184  # kJ -> kcal


def bond_from_gmx(r0_nm: float, kb_kj_nm2: float) -> tuple[float, float]:
    """GROMACS V = 1/2 kb (r-r0)^2  ->  LAMMPS harmonic E = K (r-r0)^2 (kcal/mol/A^2, A)."""
    return kb_kj_nm2 * KJ / 100.0 / 2.0, r0_nm * 10.0


def angle_from_gmx(theta0_deg: float, k_kj_rad2: float) -> tuple[float, float]:
    """GROMACS V = 1/2 k (th-th0)^2  ->  LAMMPS harmonic E = K (th-th0)^2."""
    return k_kj_rad2 * KJ / 2.0, theta0_deg


def opls_from_rb(c0, c1, c2, c3, c4=0.0, c5=0.0, allow_constant=False) -> tuple[float, float, float, float]:
    """Ryckaert-Bellemans C0..C5 (kJ/mol, psi = phi - 180) -> OPLS Fourier V1..V4 (kcal/mol).

    Inverse of the GROMACS manual relations
      C1 = (-V1 + 3 V3)/2, C2 = -V2 + 4 V4, C3 = -2 V3, C4 = -4 V4,
      C0 = V2 + (V1 + V3)/2.
    """
    if abs(c5) > 1e-9:
        raise ValueError("C5 != 0 has no OPLS Fourier equivalent")
    v4 = -c4 / 4.0
    v3 = -c3 / 2.0
    v2 = -c2 + 4.0 * v4
    v1 = 3.0 * v3 - 2.0 * c1
    # consistency check against C0 (a constant offset V0 changes no force; L-OPLS has one)
    if not allow_constant and abs(c0 - (v2 + (v1 + v3) / 2.0)) > 1e-3:
        raise ValueError("RB coefficients are not a pure OPLS Fourier series")
    return v1 * KJ, v2 * KJ, v3 * KJ, v4 * KJ


# --- atom types -------------------------------------------------------------
# name: (mass, charge, sigma_A, epsilon_kcal, bonded_class, description)
# Bonded classes follow GROMACS: every sp3 carbon is "CT".
# CB/HB are the frozen bottom CH3 of each chain (same parameters as CT3/HC,
# separate types only so they can be excluded from SHAKE and integration).
ATOM_TYPES: dict[str, tuple[float, float, float, float, str, str]] = {
    "CT3": (12.011, -0.180, 3.50, 0.276144 * KJ, "CT", "alkane CH3 carbon (opls_135)"),
    "CT2": (12.011, -0.120, 3.50, 0.276144 * KJ, "CT", "alkane CH2 carbon (opls_136)"),
    "HC":  (1.008,   0.060, 2.50, 0.125520 * KJ, "HC", "alkane H (opls_140)"),
    "CB":  (12.011, -0.180, 3.50, 0.276144 * KJ, "CT", "frozen anchor CH3 carbon (opls_135)"),
    "HB":  (1.008,   0.060, 2.50, 0.125520 * KJ, "HC", "frozen anchor H (opls_140)"),
    # HT/FT: outermost atoms of the end group; separate types only so the
    # analysis can find the surface plane. Parameters identical to HC/F.
    "HT":  (1.008,   0.060, 2.50, 0.125520 * KJ, "HC", "terminal CH3 H (opls_140)"),
    "FT":  (18.9984, -0.120, 2.95, 0.221752 * KJ, "F", "terminal CF3 F (opls_965)"),
    "CF3": (12.011,  0.360, 3.50, 0.276144 * KJ, "CT", "perfluoro CF3 carbon (opls_961)"),
    "CF2": (12.011,  0.240, 3.50, 0.276144 * KJ, "CT", "perfluoro CF2 carbon (opls_962)"),
    "F":   (18.9984, -0.120, 2.95, 0.221752 * KJ, "F", "perfluoro F (opls_965)"),
    # liquid hexadecane: same OPLS-AA parameters as the chain atoms, separate types so
    # the analysis can tell the liquid from the coating
    "LC3": (12.011, -0.180, 3.50, 0.276144 * KJ, "CT", "hexadecane CH3 carbon (opls_135)"),
    "LC2": (12.011, -0.120, 3.50, 0.276144 * KJ, "CT", "hexadecane CH2 carbon (opls_136)"),
    "LH3": (1.008,   0.060, 2.50, 0.125520 * KJ, "HC", "hexadecane H on CH3 (opls_140)"),
    "LH2": (1.008,   0.060, 2.50, 0.125520 * KJ, "HC", "hexadecane H on CH2 (opls_140)"),
    "OW":  (15.9994, -0.8476, 3.166, 0.6502 * KJ, "OW", "SPC/E oxygen"),
    "HW":  (1.008,   0.4238, 0.0, 0.0, "HW", "SPC/E hydrogen"),
}

# --- bonded terms (GROMACS values, converted on import) ----------------------
BONDS = {  # sorted class pair -> (K, r0)
    ("CT", "CT"): bond_from_gmx(0.15290, 224262.4),
    ("CT", "HC"): bond_from_gmx(0.10900, 284512.0),
    ("CT", "F"): bond_from_gmx(0.13320, 307105.6),
    ("HW", "OW"): (450.0, 1.0),  # rigid via SHAKE; K only used during minimisation
}

ANGLES = {  # (end, centre, end) with ends sorted -> (K, theta0)
    ("CT", "CT", "CT"): angle_from_gmx(112.700, 488.273),
    ("CT", "CT", "HC"): angle_from_gmx(110.700, 313.800),
    ("HC", "CT", "HC"): angle_from_gmx(107.800, 276.144),
    ("CT", "CT", "F"): angle_from_gmx(109.500, 418.400),
    ("F", "CT", "F"): angle_from_gmx(109.100, 644.336),
    ("F", "CT", "HC"): angle_from_gmx(107.000, 334.720),
    ("HW", "OW", "HW"): (55.0, 109.47),
}

DIHEDRALS = {  # (a, b, c, d) canonical order -> OPLS V1..V4 (kcal/mol)
    ("CT", "CT", "CT", "CT"): opls_from_rb(2.92880, -1.46440, 0.20920, -1.67360),
    ("CT", "CT", "CT", "HC"): opls_from_rb(0.62760, 1.88280, 0.00000, -2.51040),
    ("HC", "CT", "CT", "HC"): opls_from_rb(0.62760, 1.88280, 0.00000, -2.51040),
    ("CT", "CT", "CT", "F"): opls_from_rb(1.46440, 1.88280, 0.00000, -3.34720),
    ("F", "CT", "CT", "F"): opls_from_rb(-5.23000, 5.23000, 0.00000, 0.00000),
    ("F", "CT", "CT", "HC"): opls_from_rb(0.83680, 2.51040, 0.00000, -3.34720),
}

SPCE_GEOMETRY = {"r_OH": 1.0, "theta_HOH": 109.47}

# --- L-OPLS (Siu et al. 2012, Table 2) ----------------------------------------
HYDROCARBON_C = {"CT3", "CT2", "CB", "LC3", "LC2"}
_LOPLS_NONBONDED = {  # type -> (charge, epsilon_kcal); sigma unchanged
    "CT3": (-0.222, 0.276144 * KJ), "CB": (-0.222, 0.276144 * KJ), "LC3": (-0.222, 0.276144 * KJ),
    "CT2": (-0.148, 0.276144 * KJ), "LC2": (-0.148, 0.276144 * KJ),
    "HC": (0.074, 0.110000 * KJ), "LH2": (0.074, 0.110000 * KJ),       # H on CH2
    "HT": (0.074, 0.125520 * KJ), "HB": (0.074, 0.125520 * KJ), "LH3": (0.074, 0.125520 * KJ),  # H on CH3
}
# RB C0..C3 in kJ/mol; the paper's Fourier form is V0 -0.305938, V1 2.697394, V2 -0.896807, V3 0.74567
LOPLS_CCCC = opls_from_rb(0.518787, -0.230192, 0.896807, -1.49134, allow_constant=True)

_OPLS_TYPES = dict(ATOM_TYPES)
PARAMETER_SET = "opls"


def use(name: str) -> None:
    """Switch the active parameter set in place ("lopls" or "opls")."""
    global PARAMETER_SET
    ATOM_TYPES.clear()
    ATOM_TYPES.update(_OPLS_TYPES)
    if name == "lopls":
        for t, (q, eps) in _LOPLS_NONBONDED.items():
            m, _, sig, _, cls, desc = ATOM_TYPES[t]
            ATOM_TYPES[t] = (m, q, sig, eps, cls, desc.replace("opls_", "L-OPLS from opls_"))
    elif name != "opls":
        raise ValueError(name)
    PARAMETER_SET = name


def dihedral_params(types: tuple[str, str, str, str]):
    """OPLS V1..V4 for a dihedral given its four atom TYPE names."""
    if PARAMETER_SET == "lopls" and all(t in HYDROCARBON_C for t in types):
        return LOPLS_CCCC
    cls = tuple(ATOM_TYPES[t][4] for t in types)
    return lookup(DIHEDRALS, dihedral_key(*cls), "dihedral")


use("lopls")  # PROTOCOL 0.3 default


def bond_key(a: str, b: str):
    return tuple(sorted((a, b)))


def angle_key(a: str, b: str, c: str):
    lo, hi = sorted((a, c))
    return (lo, b, hi)


def dihedral_key(a: str, b: str, c: str, d: str):
    fwd, rev = (a, b, c, d), (d, c, b, a)
    return min(fwd, rev)


def lookup(table: dict, key: tuple, kind: str):
    if key in table:
        return table[key]
    raise KeyError(f"no OPLS-AA {kind} parameters for {key}")


# --- hydrocarbon-fluorocarbon cross term (PROTOCOL 0.4, oil check only) -------
# Song, Rossky & Maroncelli, J Chem Phys 119, 9145 (2003): with OPLS-AA and the
# geometric-mean rule, alkane + perfluoroalkane mixtures are systematically too
# attractive (second virial coefficients, gas solubilities, liquid-liquid mixing);
# "a reduction in the strength of cross H+F interactions by ~25% relative to the
# geometric mean is required". Taken from that paper, never fitted to contact angles.
HF_SCALE_SONG2003 = 0.75
HYDROGEN_LJ = {"HC", "HT", "HB", "LH2", "LH3"}   # HW has epsilon 0, so it is unaffected
FLUORINE = {"F", "FT"}


def hf_cross_pairs(atom_types: dict[str, int], scale: float) -> list[tuple[int, int, float, float, str]]:
    """Explicit H-F pair coefficients (i <= j, eps scaled, sigma geometric) for the types present."""
    out = []
    for h in sorted(HYDROGEN_LJ & set(atom_types)):
        for f in sorted(FLUORINE & set(atom_types)):
            _, _, sh, eh, _, _ = ATOM_TYPES[h]
            _, _, sf, ef, _, _ = ATOM_TYPES[f]
            i, j = sorted((atom_types[h], atom_types[f]))
            out.append((i, j, scale * (eh * ef) ** 0.5, (sh * sf) ** 0.5, f"{h}-{f}"))
    return out


def cross_commands(atom_types: dict[str, int], scale: float | None) -> str:
    """LAMMPS pair_coeff lines overriding the geometric mean for H-F pairs (or a comment)."""
    if not scale or scale == 1.0:
        return "# cross terms: geometric mean for every pair (no override)"
    pairs = hf_cross_pairs(atom_types, scale)
    if not pairs:
        return f"# cross terms: H-F scale {scale} requested, but no H-F pairs in this system"
    lines = [f"# cross terms: H-F epsilon x {scale} vs geometric mean (Song, Rossky & Maroncelli 2003)"]
    lines += [f"pair_coeff      {i} {j} {eps:.6f} {sig:.4f}  # {name}" for i, j, eps, sig, name in pairs]
    return "\n".join(lines)
