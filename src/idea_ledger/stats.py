"""Poisson tails for non-whole counts, using only the standard library."""

import math


def _lower_gamma(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x)."""
    if x <= 0:
        return 0.0
    front = math.exp(a * math.log(x) - x - math.lgamma(a))
    if x < a + 1:  # series
        term = total = 1.0 / a
        n = a
        for _ in range(100_000):
            n += 1
            term *= x / n
            total += term
            if term < total * 1e-14:
                break
        return min(1.0, front * total)
    tiny = 1e-300  # continued fraction (Lentz)
    b = x + 1 - a
    c = 1 / tiny
    d = 1 / b
    h = d
    for i in range(1, 100_000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1 / (d if abs(d) > tiny else tiny)
        c = b + an / c
        c = c if abs(c) > tiny else tiny
        step = d * c
        h *= step
        if abs(step - 1) < 1e-14:
            break
    return max(0.0, 1 - front * h)


def prob_at_most(n: float, expected: float) -> float:
    """P(X <= n) when X is Poisson with this expected value."""
    if n < 0:
        return 0.0
    return 1 - _lower_gamma(n + 1, expected)


def prob_at_least(n: float, expected: float) -> float:
    """P(X >= n) when X is Poisson with this expected value."""
    if n <= 0:
        return 1.0
    return _lower_gamma(n, expected)


def effective_value(margins: list[float]) -> float:
    """What one customer is worth, counting a few big ones as less evidence. 0 if unknown."""
    total = sum(margins)
    return sum(m * m for m in margins) / total if total > 0 else 0.0
