"""Frozen reference droplets must still give the same angle (see tools/known_answers.py)."""
import json
from pathlib import Path

import pytest

from tools.known_answers import STORE, measure_frozen

FROZEN = sorted(STORE.glob("*.json")) if STORE.exists() else []


@pytest.mark.parametrize("ref", FROZEN, ids=[p.stem for p in FROZEN])
def test_known_answer(ref):
    want = json.loads(ref.read_text())
    got = measure_frozen(ref.with_suffix(".npz"))
    assert abs(got["angle_deg"] - want["angle_deg"]) <= want["tolerance_deg"]


def test_known_answers_present_once_frozen():
    # Until the protocol 0.3 references are frozen this is empty; afterwards every entry needs its data.
    for ref in FROZEN:
        assert ref.with_suffix(".npz").exists(), ref
