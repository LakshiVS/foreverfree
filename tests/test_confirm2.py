"""PROTOCOL 0.4.5: the four answers of the stage-2 comparison."""
import numpy as np

from sims.analysis import classify

rng = np.random.default_rng(0)
REF = 134.6 + rng.normal(0, 1.0, 12)


def test_worse():
    assert classify(130 + rng.normal(0, 1.0, 9), REF)["call"] == "lower"


def test_equivalent():
    r = classify(REF.mean() + 0.1 + rng.normal(0, 0.5, 9), REF)
    assert r["call"] == "equivalent" and -2 < r["ci_equiv"][0] and r["ci_equiv"][1] < 2


def test_better():
    assert classify(139 + rng.normal(0, 1.0, 9), REF)["call"] == "higher"


def test_inconclusive_when_noisy():
    assert classify(np.array([125.0, 140.0, 131.0]), REF)["call"] == "inconclusive"


def test_bonferroni_widens():
    a = 133 + rng.normal(0, 1.0, 9)
    assert classify(a, REF, k=3)["ci_diff"][1] - classify(a, REF, k=3)["ci_diff"][0] > \
           classify(a, REF, k=1)["ci_diff"][1] - classify(a, REF, k=1)["ci_diff"][0]
