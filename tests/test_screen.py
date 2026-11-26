"""PROTOCOL 0.4: catalogue, H-F cross term, oil-check verdict rule, slurm guards."""
import csv
from pathlib import Path

import pytest

from tools import forcefield as ff

ROOT = Path(__file__).resolve().parents[1]


def test_catalogue_is_the_preregistered_grid():
    rows = list(csv.DictReader(open(ROOT / "data" / "candidates.csv")))
    alkyl = [r for r in rows if r["family"] == "alkyl"]
    assert len(alkyl) == 21
    assert {int(r["chain_length"]) for r in alkyl} == {6, 8, 10, 12, 14, 16, 18}
    assert {float(r["grafting_density_per_nm2"]) for r in alkyl} == {2.5, 3.5, 4.6}
    for r in alkyl:  # chain length = anchor + CH2s + CH3
        assert int(r["n_ch2"]) == int(r["chain_length"]) - 2 and r["is_pfas"] == "false"
    cands = [r for r in rows if r["role"] == "candidate"]
    assert len(cands) == 20 and all(r["is_pfas"] == "false" for r in cands)
    assert {r["candidate_id"] for r in rows if r["is_pfas"] == "true"} == {"ref_f8h", "ref_cf3"}


def test_hf_scale_is_the_published_value_and_only_touches_h_f_pairs():
    assert ff.HF_SCALE_SONG2003 == 0.75
    types = {"CT2": 1, "HC": 2, "LH2": 3, "F": 4, "FT": 5, "OW": 6, "HW": 7}
    pairs = ff.hf_cross_pairs(types, 0.75)
    assert {p[4] for p in pairs} == {"HC-F", "HC-FT", "LH2-F", "LH2-FT"}  # HW has no LJ
    for i, j, eps, sig, name in pairs:
        h, f = name.split("-")
        geo = (ff.ATOM_TYPES[h][3] * ff.ATOM_TYPES[f][3]) ** 0.5
        assert i <= j and eps == pytest.approx(0.75 * geo)
        assert sig == pytest.approx((ff.ATOM_TYPES[h][2] * ff.ATOM_TYPES[f][2]) ** 0.5)


def test_no_override_without_fluorine_or_scale():
    assert "pair_coeff" not in ff.cross_commands({"CT2": 1, "HC": 2, "LH2": 3}, 0.75)
    assert "pair_coeff" not in ff.cross_commands({"HC": 2, "F": 4}, None)
    assert ff.cross_commands({"HC": 2, "F": 4}, 0.75).count("pair_coeff") == 1


def test_slurm_refuses_unbuilt_runs(tmp_path, monkeypatch):
    from tools import slurm
    monkeypatch.setattr(slurm, "ROOT", tmp_path)
    (tmp_path / "list.txt").write_text("runs/nope\n")
    with pytest.raises(SystemExit):
        slurm.submit(Path("list.txt"), dry_run=True)


def test_slurm_never_resubmits_started_runs(tmp_path, monkeypatch):
    from tools import slurm
    monkeypatch.setattr(slurm, "ROOT", tmp_path)
    d = tmp_path / "runs" / "r1"
    d.mkdir(parents=True)
    (d / "in.lammps").write_text("")
    (tmp_path / "list.txt").write_text("runs/r1\n")
    slurm.submit(Path("list.txt"), dry_run=True)  # fine before it starts
    (d / "log.lammps").write_text("")
    with pytest.raises(SystemExit):
        slurm.submit(Path("list.txt"), dry_run=True)


def test_oil_followup_specs_are_corrected_hexadecane():
    from sims.oil_followup import SEED_OFFSET, spec
    for cid, n_f in (("ch3", 0), ("f8h", 8), ("alk_c14_d35", 0)):
        s = spec(cid, 2)
        assert s.name == f"O_{cid}_s2" and s.liquid == "hexadecane" and s.target_lx == 160.0
        assert s.n_fluoro == n_f
    assert SEED_OFFSET == 20_000


def test_replacement_is_seed_100_plus_s_and_never_twice(monkeypatch, tmp_path):
    from sims import screen
    import tools.registry as reg
    rows = {"S_alk_c14_d25_s3": {"status": "rejected"}, "S_alk_c14_d25_s103": {"status": "rejected"},
            "S_alk_c12_d35_s1": {"status": "passed"}}
    monkeypatch.setattr(reg, "load", lambda *a, **k: rows)
    built = []
    monkeypatch.setattr(screen, "build_runs", lambda c, s, r, f: built.append((c[0], s[0])) or [f"runs/S_{c[0]}_s{s[0]}"])
    screen.replace_runs(["runs/S_alk_c14_d25_s3"], tmp_path / "l.txt")
    assert built == [("alk_c14_d25", 103)]
    for bad in ("S_alk_c14_d25_s103", "S_alk_c12_d35_s1", "B_ch3_s1"):
        with pytest.raises(SystemExit):
            screen.replace_runs([bad], tmp_path / "l.txt")
