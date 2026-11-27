"""Review packets show each run's replacement history (PROTOCOL 0.4.1 item 1), so the Judge sees it."""
from agents.review import replacement_history
from tools import registry as reg


def test_replacement_history(tmp_path):
    path = tmp_path / "runs.csv"
    rows = {}
    reg.plan(rows, "S_alk_c08_d25_s101")
    for s in ("prechecked", "submitted"):
        reg.advance(rows, "S_alk_c08_d25_s101", s)
    reg.advance(rows, "S_alk_c08_d25_s101", "rejected", reject_reason="crashed: Slurm FAILED")
    reg.save(rows, path)
    h = replacement_history("S_alk_c08_d25_s1", path)
    assert h["replacement_run"] == "S_alk_c08_d25_s101" and h["replacements_left"] == 0
    assert h["replacement_status"].startswith("rejected (crashed")
    assert replacement_history("S_alk_c08_d25_s2", path)["replacements_left"] == 1
    r = replacement_history("S_alk_c08_d25_s101", path)
    assert r["is_replacement"] and r["replaces"] == "S_alk_c08_d25_s1" and r["replacements_left"] == 0
