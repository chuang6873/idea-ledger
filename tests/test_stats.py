import math
import random

import pytest

from idea_ledger.stats import effective_value, is_better, is_worse, log_evidence_better, log_evidence_worse


def integrate(f, low, high, steps=200_000):
    width = (high - low) / steps
    return sum(f(low + (i + 0.5) * width) for i in range(steps)) * width


@pytest.mark.parametrize("seen,expected", [(0, 2.0), (3, 8.5), (2.5, 6.0), (12, 9.0)])
def test_evidence_matches_its_definition(seen, expected):
    ratio = lambda r: r**seen * math.exp(-(r - 1) * expected)
    assert math.exp(log_evidence_worse(seen, expected)) == pytest.approx(integrate(ratio, 0, 1), rel=1e-4)
    better = integrate(lambda r: ratio(r) * math.exp(1 - r), 1, 40)
    assert math.exp(log_evidence_better(seen, expected)) == pytest.approx(better, rel=1e-4)


def test_error_rate_holds_over_many_looks():
    rng, runs, worse, better = random.Random(3), 2000, 0, 0
    for _ in range(runs):
        n, low, high = 0, False, False
        for look in range(1, 41):
            n += rng.random() < 0.5  # half a customer per look, exactly break-even
            low |= is_worse(n, look * 0.5, 0.1)
            high |= is_better(n, look * 0.5, 0.1)
        worse, better = worse + low, better + high
    assert worse / runs < 0.1 and better / runs < 0.1


def test_extremes_do_not_crash():
    assert is_worse(0, 500_000, 0.1) and is_better(300_000, 1, 0.1)
    assert not is_worse(0, 0, 0.1) and not is_worse(0, 1e-9, 0.1)


def test_one_big_customer_is_less_evidence_than_many():
    assert effective_value([10] * 10) == 10
    assert effective_value([91] + [1] * 9) == pytest.approx(82.9)
    assert effective_value([]) == 0 and effective_value([-5, 2]) == 0
