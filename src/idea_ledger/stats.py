"""Evidence that stays valid however often you look, using only the standard library.

Each function weighs "this idea brings customers at a different rate" against "it exactly breaks even".
`expected` is the number of customers that would break even, `seen` is the number that came. The answer is
a likelihood ratio averaged over all possible better (or worse) rates. If the idea does break even, the
chance that this ever climbs above 1/doubt is at most `doubt`, over all looks together (Ville's inequality).
A plain "is p below 10%?" test loses that promise as soon as you check it every week.
"""

import math


def _log_gamma_tails(a: float, x: float) -> tuple[float, float]:
    """Logs of the regularized lower and upper incomplete gamma functions."""
    front = a * math.log(x) - x - math.lgamma(a)
    if x < a + 1:  # series for the lower tail
        term = total = 1.0 / a
        n = a
        while term > total * 1e-15:
            n += 1
            term *= x / n
            total += term
        lower = min(front + math.log(total), -1e-300)
        return lower, math.log(-math.expm1(lower))
    tiny = 1e-300  # continued fraction for the upper tail
    b = x + 1 - a
    c, d = 1 / tiny, 1 / b
    h, i, step = d, 0, 0.0
    while abs(step - 1) > 1e-14:
        i += 1
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1 / (d if abs(d) > tiny else tiny)
        c = b + an / c
        c = c if abs(c) > tiny else tiny
        step = d * c
        h *= step
    upper = min(front + math.log(h), -1e-300)
    return math.log(-math.expm1(upper)), upper


def log_evidence_worse(seen: float, expected: float) -> float:
    """Evidence that fewer customers come than needed. Rates from 0 to 1 weighted equally."""
    if expected <= 0:
        return 0.0
    a = seen + 1
    return expected - a * math.log(expected) + math.lgamma(a) + _log_gamma_tails(a, expected)[0]


def log_evidence_better(seen: float, expected: float) -> float:
    """Evidence that more customers come than needed. Rates above 1 weighted by exp(1 - rate)."""
    a, x = seen + 1, expected + 1
    return x - a * math.log(x) + math.lgamma(a) + _log_gamma_tails(a, x)[1]


def is_worse(seen: float, expected: float, doubt: float) -> bool:
    return log_evidence_worse(seen, expected) >= -math.log(doubt)


def is_better(seen: float, expected: float, doubt: float) -> bool:
    return log_evidence_better(seen, expected) >= -math.log(doubt)


def effective_value(margins: list[float]) -> float:
    """What one customer is worth, counting a few big ones as less evidence. 0 if unknown."""
    total = sum(margins)
    return sum(m * m for m in margins) / total if total > 0 else 0.0
