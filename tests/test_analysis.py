"""Screening statistics on a synthetic grid with a known answer."""
import json

import numpy as np
import pytest

from sims import analysis


def synthetic(tmp_path, slope_n=0.4, slope_d=1.5):
    rng = np.random.default_rng(1)
    t = {}
    for n in (6, 8, 10, 12, 14, 16, 18):
        for d in (2.5, 3.5, 4.6):
            cid = f"alk_c{n:02d}_d{int(round(d * 10)):02d}"
            vals = list(125 + slope_n * (n - 12) + slope_d * (d - 3.5) + rng.normal(0, 1.0, 3))
            t[cid] = {"chain_length": str(n), "grafting_density_per_nm2": str(d), "is_pfas": "false",
                      "role": "reference" if cid == "alk_c12_d46" else "candidate", "values": vals,
                      "mean": float(np.mean(vals)), "screen_mean": float(np.mean(vals)), "n_screen": 3,
                      "ci95": [float(np.mean(vals)) - 2, float(np.mean(vals)) + 2], "se": 0.6, "n": 3, "family": "alkyl"}
    f = [134.0, 135.1, 133.7, 136.0, 134.9]
    t["ref_f8h"] = {"chain_length": "11", "grafting_density_per_nm2": "3.5", "is_pfas": "true", "role": "reference",
                    "values": f, "mean": float(np.mean(f)), "ci95": [133.0, 136.0], "n": 5, "se": 0.4, "family": "fluorotelomer"}
    (tmp_path / "screen_table.json").write_text(json.dumps(t))
    return t


def test_holm_is_step_down():
    assert analysis.holm([0.01, 0.04, 0.03]) == [True, False, False]      # 0.01 <= .05/3; 0.03 > .05/2
    assert analysis.holm([0.001, 0.02, 0.04]) == [True, True, True]


def test_pipeline_on_a_known_grid(tmp_path, monkeypatch):
    synthetic(tmp_path)
    monkeypatch.setattr(analysis, "RES", tmp_path)
    monkeypatch.setattr(analysis, "FIG", tmp_path / "figures")
    fin = analysis.finalists()
    assert len(fin) == 3 and all(f.startswith("alk_c1") for f in fin)   # long chains win in this grid
    conf = analysis.confirm()
    for r in conf["comparisons"]["vs_ref_f8h"].values():
        assert r["diff"] < 0 and r["resolved"]                           # all well below F8H2 here
    tr = analysis.trends()["terms"]
    assert tr["per carbon"]["ci95"][0] < 0.4 < tr["per carbon"]["ci95"][1]
    assert tr["per chain/nm2"]["ci95"][0] < 1.5 < tr["per chain/nm2"]["ci95"][1]
    analysis.figures()
    assert (tmp_path / "figures" / "ranking.png").stat().st_size > 10_000
    assert (tmp_path / "figures" / "grid_heatmap.png").stat().st_size > 10_000
