import pytest

from tools import registry as reg


def test_status_flow_and_persistence(tmp_path):
    path = tmp_path / "runs.csv"
    rows = {}
    reg.plan(rows, "r1", candidate_id="ch3", liquid="water", seed=1)
    for s in ("prechecked", "submitted", "finished", "passed"):
        reg.advance(rows, "r1", s)
    reg.save(rows, path)
    back = reg.load(path)
    assert back["r1"]["status"] == "passed" and back["r1"]["candidate_id"] == "ch3"


@pytest.mark.parametrize("path", [["submitted"], ["prechecked", "passed"], ["prechecked", "submitted", "finished", "passed", "rejected"]])
def test_illegal_transitions_raise(path):
    rows = {}
    reg.plan(rows, "r1")
    with pytest.raises(reg.TransitionError):
        for s in path:
            reg.advance(rows, "r1", s)


def test_no_duplicate_runs():
    rows = {}
    reg.plan(rows, "r1")
    with pytest.raises(reg.TransitionError):
        reg.plan(rows, "r1")
