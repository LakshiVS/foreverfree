"""Crashed runs are recorded in data/runs.csv as rejected, with Slurm's reason (tools.slurm collect)."""

def test_crashed_run_is_rejected_with_slurm_reason(tmp_path, monkeypatch):
    """A run that died before LAMMPS finished leaves 'submitted' for 'rejected', never 'passed'."""
    import json
    import tools.registry as reg
    from tools import slurm
    run = tmp_path / "S_x_s1"
    run.mkdir()
    (run / "log.lammps").write_text("Step Temp\n13500 303.7\n")
    rec = slurm.crash_record(run, "123_4", "FAILED|1:0|00:38:53|d14-06")
    assert rec["state"] == "FAILED" and not rec["lammps_error"] and abs(rec["gpu_hours"] - 0.648) < 1e-3
    assert slurm.crash_record(run, "123_4", "RUNNING|0:0|01:00:00|d14-06") is None
    assert slurm.crash_record(run, "123_4", "COMPLETED|0:0|01:00:00|d14-06") is None
    (run / "crash.json").write_text(json.dumps(rec))
    monkeypatch.setattr(reg, "_fields_from_run", lambda r: {"candidate_id": "x"})
    rows = {}
    reg.plan(rows, run.name, candidate_id="x")
    reg.advance(rows, run.name, "prechecked")
    reg.advance(rows, run.name, "submitted")
    reg.save(rows, tmp_path / "runs.csv")
    out = reg.ingest([run], tmp_path / "runs.csv")[run.name]
    assert out["status"] == "rejected" and out["slurm_job_id"] == "123_4"
    assert out["reject_reason"].startswith("crashed: Slurm FAILED exit 1:0 after 00:38:53, no LAMMPS error")
    (run / "log.lammps").write_text("Step\nFOREVERFREE_RUN_COMPLETE\n")
    assert slurm.crash_record(run, "123_4", "FAILED|1:0|00:38:53|d14-06") is None
