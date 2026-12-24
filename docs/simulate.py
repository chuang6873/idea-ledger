"""How often does each stopping rule kill a good ad, and how often does it catch a bad one?

Run: PYTHONPATH=src python docs/simulate.py
Fixed: pause at 3x the target cost if there are no signups or the cost is above twice the target.
P-value: pause when so few signups would be under 10% likely for an ad on target.
Evidence: the rule idea-ledger uses.
Each ad spends twice the target cost a week and is checked once a week for 12 weeks.
"""

import math
import random

from idea_ledger.stats import is_worse

ADS, WEEKS, SPEND = 20_000, 12, 2.0  # spend per week, in units of the target cost


def poisson(rng, mean):
    limit, k, p = math.exp(-mean), 0, rng.random()
    while p > limit:
        k, p = k + 1, p * rng.random()
    return k


def fixed(spend, n):
    return spend >= 3 and (n == 0 or spend / n > 2)


def p_value(spend, n):
    term = total = math.exp(-spend)
    for k in range(1, n + 1):
        term *= spend / k
        total += term
    return total < 0.1


def evidence(spend, n):
    return is_worse(n, spend, 0.1)


def stopped(rule, true_cost, seed=1):
    """Share of ads stopped at any weekly look, and the average spend by then."""
    rng, hits, spent = random.Random(seed), 0, 0.0
    for _ in range(ADS):
        n = 0
        for week in range(1, WEEKS + 1):
            n += poisson(rng, SPEND / true_cost)
            if rule(SPEND * week, n):
                hits += 1
                break
        spent += SPEND * week
    return hits / ADS, spent / ADS


if __name__ == "__main__":
    print("| True cost of a customer | Fixed | P-value | Evidence |")
    print("|---|---:|---:|---:|")
    for cost in (0.5, 1.0, 1.5, 2.0, 3.0, 5.0):
        cells = [f"{share:.0%} ({spent:.0f}x)" for share, spent in (stopped(r, cost) for r in (fixed, p_value, evidence))]
        print(f"| {cost}x target | {' | '.join(cells)} |")
