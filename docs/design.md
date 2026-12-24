# Design

## Why

Marketing teams can see what each *channel* cost. Few can see what each *idea* earned, because the ad,
the email and the landing page all have different names. idea-ledger gives every campaign idea one ID,
follows that ID from ad spend to customers to 60-day margin, and says which ideas to keep.

First use: one person's own marketing work. It is open source from the start, so nothing in it may
depend on one company's data or tools.

## Goals

- idea ID → spend → customers → payback → keep or stop, from CSV exports, on your own machine.
- Never guess. What cannot be matched is shown as "unknown". What is too small to judge says "wait".
- Work alongside `coreyhaines31/marketingskills` and `Ryze-AI-Adgent/marketing-engineering-skills`.

## Not in v1

- Writing to ad accounts, live API connections, multi-touch attribution, a hosted service.

## Approaches considered

1. **Another pack of marketing prompts.** Rejected: the two projects above already do this well.
2. **A warehouse project (dbt, BigQuery).** Robust, but nobody can try it in five minutes.
3. **A small local CLI plus one agent skill (chosen).** Text files and CSV, no dependencies. The numbers
   come from tested code; the agent only explains them.

## Rules

| Rule | Why |
|---|---|
| Proof is a gate, not a score | If it is one of three factors multiplied together, an unprovable angle (5×1×5=25) beats a provable one (4×5×1=20) |
| Only customers at least 60 days old count towards payback, against spend from the same period | Recent customers have not had time to earn their margin |
| A verdict needs evidence, not a threshold | A fixed rule such as "pause at 3× target cost" stops about 1 in 8 ads that are on target (measured below) |
| Ideas that spread by word of mouth can be marked `trackable: no` | They never get "stop", because the ID gets lost when people share |
| Customer IDs are hashed on import | The folder may end up in git |
| One export covers one platform for its dates, and replaces what was there | Importing twice, or after renaming ads, cannot double-count |

## Verdicts

Let `S` be spend and `m_1..m_n` the 60-day margins of the customers an idea brought in. Margins vary, so
the customer count is adjusted: `m = Σm²/Σm` is the effective value of one customer (the larger of the
idea's own and the all-customer figure), `x = Σm/m` the effective number seen and `b = S/m` the number
needed to break even. `src/idea_ledger/stats.py` turns `x` and `b` into evidence that the idea is better or
worse than break-even.

People open this report every week, and an ordinary "under 10% likely" test stops far more good ideas when it
is repeated. The evidence used here (a mixture likelihood ratio) keeps its error rate over any number of looks.
The adjustment for uneven margins is an approximation. `docs/simulate.py` measures the result:

| True cost of a customer | Fixed rule | Repeated 10% test | idea-ledger |
|---|---:|---:|---:|
| On target (stopping is a mistake) | 13% | 25% | 5% |
| 2× target | 74% | 96% | 70% |
| 3× target | 96% | 100% | 96% |

Share of ads stopped within 12 weekly looks, spending twice the target cost a week. The fixed rule is "pause at
3× the target with no signups, or whenever the cost is above twice the target". The price of fewer mistakes is
patience: an ad at 3× the target spends about 10 times the target before it is stopped, against 7 with the fixed rule.

| Verdict | When |
|---|---|
| `keep` | Strong evidence that the idea does better than break even |
| `stop` | Strong evidence that it does worse than break even, or that a customer costs more than `target_cost` |
| `check` | Paid back before but recent cost is above target; or it looks like a stop but is marked untrackable |
| `wait` | Neither is clear yet |
| `no-spend` | Nothing was spent, so there is no payback to compute |

## Compatibility

- **Install:** a chosen set of skills is copied from a pinned commit of each project, with its source
  recorded. Ryze's plugin also registers Ryze's hosted server; copying the skills does not.
- **marketingskills:** results go into the Learnings table of `.agents/product-marketing.md`, which its
  drafting skills read before writing.
- **Ryze:** links and names follow its UTM and naming rules, and the same daily ad export feeds both.
