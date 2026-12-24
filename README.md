# idea-ledger

**Give every campaign idea one ID. Follow it from ad spend to customers to payback. Then decide what to keep.**

[繁體中文](README.zh-TW.md)

Ad platforms tell you what a channel cost. They don't tell you whether "be seen from the side" beat "cheaper than
a taxi", because the ad, the email and the landing page all have different names. idea-ledger reads your CSV
exports, matches them by ID, and answers that. It runs on your computer and has no dependencies.

```
$ idea-ledger demo
```

| Idea | Verdict | Spend (USD) | Customers | Cost each | 60-day payback | Why |
|---|---|---:|---:|---:|---:|---|
| **BL002** cheaper than a taxi | **stop** | 5,315 | 84 | 63 | 0.58× | Earned back only 0.58× its spend in 60 days. |
| **BL003** gift for a rider | **stop** | 1,588 | 12 | 132 | – | 12 customers for 1,271 spent (106 each), against a target of 30. Leaves out the last 7 days of spend. |
| **BL006** winter commute | **check** | 6,875 | 234 | 29 | 1.77× | Paid back 1.77× before, but recent customers cost more than the target. |
| **BL005** club night ride | **check** | 1,595 | 14 | 114 | 0.41× | Earned back only 0.41× its spend in 60 days. But this idea spreads in ways the ID cannot follow, so ask buyers how they heard. |
| **BL001** seen from the side | **keep** | 6,107 | 283 | 22 | 1.78× | Earned back 1.78× its spend in 60 days, more than luck would explain. |
| **BL004** stolen lights | **wait** | 1,594 | 53 | 30 | – | No spend is 60 days old yet. |
| Unknown | – | 0 | 107 | – | – | No idea ID found. Not shared out between ideas. |

*A made-up shop that sells bike lights.*

## Install

You need Python 3.10 or later, and git.

```bash
pip install git+https://github.com/chuang6873/idea-ledger
```

## Use it

```bash
idea-ledger init --prefix BL --target-cost 30

# 1. Write the idea down. It cannot go live without proof.
idea-ledger new "seen from the side" --quote "Cars pull out because they never see me from the side" --audience "People who ride to work" \
  --angle "Be seen from the side" --proof "Photos from 50 m, with and without" --offer "Two lights, 30 days to return" \
  --often 5 --new 5 --alias SIDE20
idea-ledger activate BL001

# 2. Put its ID in every link and ad name.
idea-ledger link BL001 --url https://example.com/side --channel meta --variant video-v1

# 3. Each week, add fresh exports and read the report.
idea-ledger import spend meta.csv --platform meta
idea-ledger import orders orders.csv
idea-ledger report
```

**Spend** needs a date, an amount and a campaign, ad set or ad name, with one row per day. Meta and Google Ads column
names are recognised. **Orders** need an order ID, customer, date and amount, plus a margin or cost column (or set
`margin_rate`). An order is matched by discount code, `utm_campaign`, `utm_content` or landing page link.
A `margin` column should already allow for refunds.

Shopify's order export has no UTM columns. Use discount codes as aliases, or add a `utm_campaign` column from your analytics.

## How it decides

| Verdict | Meaning |
|---|---|
| **keep** | Strong evidence that it earns back more than it costs |
| **stop** | Strong evidence that it doesn't, or that customers cost more than your target |
| **check** | It worked before but not lately, or it spreads in ways an ID can't follow |
| **wait** | Not enough data to tell |

Three choices matter most:

**It is built for people who check every week.** My first version used a normal "less than 10% likely" test. In a
simulation with 12 weekly looks, it stopped 25% of ads that were exactly on target, which was worse than a simple fixed
rule. The current version keeps its error rate however often you look.

| Ad's true cost per customer | Pause at 3× target | Repeated 10% test | idea-ledger |
|---|---:|---:|---:|
| On target (stopping it is a mistake) | 13% | 25% | **5%** |
| 3× the target | 96% | 100% | **96%** |

The cost of fewer mistakes is patience: a clearly bad ad spends about 10× the target cost before it is stopped, against
7× with the fixed rule. Run `docs/simulate.py` to check these numbers, and see [docs/design.md](docs/design.md) for the method.

**It only judges customers who are 60 days old.** Last week's customers have not had time to earn their margin, so
they are left out, along with the spend from the same days.

**It doesn't guess.** Customers with no ID are listed as unknown and never shared out. A file with mixed currencies,
unclear dates or monthly totals is refused, with the fix in the message.

## Use it with Claude Code

```bash
idea-ledger skills
```

This installs a skill that runs the weekly routine with you, plus 16 skills from two other projects, copied from fixed
commits. `--all` installs every skill they have.

| Project | What it adds | How they connect |
|---|---|---|
| [marketingskills](https://github.com/coreyhaines31/marketingskills) (MIT) | Customer research, positioning, ad writing | `idea-ledger sync` puts results into the Learnings table its writing skills read first |
| [Ryze marketing-engineering-skills](https://github.com/Ryze-AI-Adgent/marketing-engineering-skills) (MIT) | Ad account audits, UTM and naming rules | Links follow its UTM rules, and the same daily ad export feeds both |

Ryze's skills will suggest connecting to Ryze's hosted server. That sends your ad account data through Ryze. You can
decline and use CSV exports.

## Limits

- It credits the idea behind a customer's **first order**. It does not split credit or prove that an ad caused the sale.
- Import your full order history. Otherwise returning customers look new.
- Ad spend is the only cost it knows. Creator fees and your time are not included.
- It never changes an ad account. Marking an idea as stopped does not pause anything.
- It has been tested on made-up files in the Meta, Google Ads and Shopify layouts, not yet on many real accounts.
  If an export is refused, please open an issue with the header row only.
- Your data stays in `ledger/data/`, which git ignores. Customer IDs are hashed when imported.

## Credits

The idea of one ID per campaign idea, and of agents that read from one shared place, comes from Greg Isenberg's
*How to Become a Marketing Engineer*. This is an independent project with its own code, text and decision rules.

MIT licensed. Run the tests with `pytest`.
