"""PROTOCOL 0.4.4: extended oil runs are judged on the last 3 ns (12 blocks), halves within 5 deg."""
import sims.oil_check as oc
import sims.oil_followup as of


def _run(tmp_path, prod, ext):
    d = tmp_path / "O_x_s1"
    (d / "ext").mkdir(parents=True)
    for f in (d / "log.lammps", d / "ext" / "log.lammps"):
        f.write_text("FOREVERFREE_RUN_COMPLETE\n")
    blocks = {"dump_liquid.lammpstrj": prod}
    return d, lambda dump, surf, dt: {"blocks_deg": ext if dump.parent.name == "ext" else prod}


def test_settled_when_halves_agree(tmp_path, monkeypatch):
    d, fake = _run(tmp_path, [70, 60, 55, 65, 50, 62, 58, 61, 56, 66, 52, 60], [59, 63, 57, 61, 55, 64, 58, 60])
    monkeypatch.setattr(oc, "last_ns_angle", fake)
    r = of.ext_angle(d)
    assert len(r["blocks_deg"]) == 20 and r["status"] == "settled"
    assert abs(r["angle_deg"] - sum(r["blocks_deg"][-12:]) / 12) < 1e-9


def test_unsettled_when_still_drifting(tmp_path, monkeypatch):
    d, fake = _run(tmp_path, [80] * 12, [70, 70, 68, 66, 62, 60, 58, 56])
    monkeypatch.setattr(oc, "last_ns_angle", fake)
    r = of.ext_angle(d)
    assert r["status"] == "unsettled" and r["halves_deg"][0] - r["halves_deg"][1] > 5


def test_not_extended(tmp_path):
    d = tmp_path / "O_y_s1"
    d.mkdir()
    assert of.ext_angle(d)["status"] == "not extended"
