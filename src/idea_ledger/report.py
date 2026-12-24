"""Join spend, orders and ideas, then decide what the evidence supports."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import LedgerError
from .match import UNKNOWN, Matcher
from .stats import effective_value, is_better, is_worse
from .store import Idea, Ledger


@dataclass
class Line:
    idea: Idea | None
    spend: float = 0.0            # everything to date
    customers: int = 0
    old_spend: float = 0.0        # old enough to judge
    old_margins: list[float] = field(default_factory=list)
    settled_spend: float = 0.0    # leaves out the last few days, whose buyers may still be deciding
    recent_spend: float = 0.0     # settled, but not old enough for payback
    recent_customers: int = 0
    verdict: str = ""
    why: str = ""

    @property
    def payback(self) -> float | None:
        return sum(self.old_margins) / self.old_spend if self.old_spend > 0 else None


@dataclass
class Report:
    as_of: date
    lines: list[Line]
    unknown: Line
    warnings: list[str]
    currency: str
    payback_days: int


def judge(line: Line, everyone: list[float], config: dict) -> tuple[str, str]:
    doubt = 1 - config["confidence"]
    target, days = config["target_cost"], config["payback_days"]

    def over_target(spend, customers):
        return bool(target and spend > 0) and is_worse(customers, spend / target, doubt)

    if line.spend <= 0:
        return "no-spend", "Nothing spent, so there is no payback to work out."

    result, why = "wait", ""
    value = max(effective_value(line.old_margins), effective_value(everyone))
    if line.old_spend > 0 and value > 0:
        needed, seen = line.old_spend / value, max(0.0, sum(line.old_margins)) / value
        if is_better(seen, needed, doubt):
            result, why = "keep", f"Earned back {line.payback:.2f}× its spend in {days} days, more than luck would explain."
        elif is_worse(seen, needed, doubt):
            result, why = "stop", f"Earned back only {line.payback:.2f}× its spend in {days} days."
        else:
            why = f"Payback is {line.payback:.2f}×, but on too little data to be sure."
    if result == "keep" and over_target(line.recent_spend, line.recent_customers):
        return "check", f"Paid back {line.payback:.2f}× before, but recent customers cost more than the target."
    if result == "wait" and over_target(line.settled_spend, line.customers):
        cost = f"{line.settled_spend / line.customers:,.0f} each" if line.customers else "none so far"
        result, why = "stop", f"{line.customers} customers for {line.settled_spend:,.0f} spent ({cost}), against a target of {target:,.0f}. Leaves out the last {config['conversion_lag_days']} days of spend."
    if result == "wait" and not why:
        why = f"No spend is {days} days old yet." if line.old_spend <= 0 else "No customer is old enough to know what one is worth."
    if result == "stop" and not line.idea.trackable:
        return "check", why + " But this idea spreads in ways the ID cannot follow, so ask buyers how they heard."
    return result, why


def build(ledger: Ledger, as_of: date | None = None) -> Report:
    config, ideas = ledger.config, ledger.ideas()
    spend, orders = ledger.spend(), ledger.orders()
    if not orders:
        raise LedgerError("No orders yet. Add them with 'idea-ledger import orders FILE'.")
    warnings = []
    last_order = max(o["date"] for o in orders)
    latest = min(date.today(), last_order)
    if as_of and as_of > last_order:
        warnings.append(f"Orders end on {last_order}, so the report stops there and not on {as_of}.")
    as_of = min(as_of, last_order) if as_of else latest
    old = as_of - timedelta(days=config["payback_days"])
    settled = as_of - timedelta(days=config["conversion_lag_days"])

    matcher = Matcher(ideas, config["prefix"])
    lines = {i: Line(idea) for i, idea in ideas.items()}
    unknown = Line(None)

    def line(idea_id):
        return unknown if idea_id == UNKNOWN else lines[idea_id]

    for row in spend:
        if row["date"] > as_of:
            continue
        entry = line(matcher.spend(row))
        entry.spend += row["spend"]
        if row["date"] <= old:
            entry.old_spend += row["spend"]
        if row["date"] <= settled:
            entry.settled_spend += row["spend"]
            if row["date"] > old:
                entry.recent_spend += row["spend"]

    by_customer = defaultdict(list)
    for order in orders:
        if order["date"] <= as_of:
            by_customer[order["customer"]].append(order)
    everyone: list[float] = []
    for history in by_customer.values():
        history.sort(key=lambda o: (o["date"], o["order_id"]))
        start = history[0]["date"]
        window = [o for o in history if (o["date"] - start).days < config["payback_days"]]
        # The first order decides which idea brought this customer in.
        entry = line(matcher.order(history[0]))
        paying = sum(o["revenue"] for o in window) > 0
        entry.customers += paying
        if start <= old:
            margin = sum(_margin(o, config) for o in window)
            entry.old_margins.append(margin)
            everyone.append(margin)
        else:
            entry.recent_customers += paying

    for entry in lines.values():
        entry.verdict, entry.why = judge(entry, everyone, config)

    if not spend:
        warnings.append("No ad spend yet. Add it with 'idea-ledger import spend FILE --platform NAME'.")
    for platform in sorted({r["platform"] for r in spend}):
        end = max(r["date"] for r in spend if r["platform"] == platform)
        if (as_of - end).days > 7:
            warnings.append(f"{platform} spend ends on {end}. If those ads kept running, import the rest or payback will look too good.")
    first_order = min(o["date"] for o in orders)
    if spend and min(r["date"] for r in spend) < first_order:
        warnings.append(f"Spend starts before the first order in the ledger ({first_order}). Import older orders or payback will look too low.")
    warnings.append(f"A customer is new if their first order here is their first ever. Orders start on {first_order}; import your full history, or returning customers will count as new.")
    if matcher.unregistered:
        warnings.append(f"IDs in the data with no idea file: {', '.join(sorted(matcher.unregistered))}.")
    total = unknown.customers + sum(e.customers for e in lines.values())
    if total and unknown.customers / total > 0.25:
        warnings.append(f"{unknown.customers / total:.0%} of customers have no known idea. Some may belong to ideas marked stop, so look closer before you cut.")
    if config["target_cost"] is None:
        warnings.append("No target_cost in ledger/config.json, so ideas cannot be stopped before their spend is old enough for payback.")

    order = {"stop": 0, "check": 1, "keep": 2, "wait": 3, "no-spend": 4}
    shown = [e for e in lines.values() if e.spend or e.customers or e.idea.status == "active"]
    shown.sort(key=lambda e: (order[e.verdict], -e.spend))
    return Report(as_of, shown, unknown, warnings, config["currency"], config["payback_days"])


def _margin(order: dict, config: dict) -> float:
    if order["margin"] is not None:
        return order["margin"]
    if config["margin_rate"] is None:
        raise LedgerError("Some orders have no margin. Set margin_rate in ledger/config.json.")
    return order["revenue"] * config["margin_rate"]


def to_markdown(r: Report) -> str:
    d = r.payback_days
    out = [
        f"# Idea report, {r.as_of}", "",
        f"| Idea | Verdict | Spend ({r.currency}) | Customers | Cost each | {d}-day payback | Why |",
        "|---|---|---:|---:|---:|---:|---|",
    ]

    def row(name, verdict, e, why):
        cost = f"{e.spend / e.customers:,.0f}" if e.customers and e.spend else "–"
        payback = f"{e.payback:.2f}×" if e.payback is not None else "–"
        return f"| {name} | {verdict} | {e.spend:,.0f} | {e.customers} | {cost} | {payback} | {why} |"

    cell = lambda s: s.replace("|", "\\|")
    for e in r.lines:
        stopped = " (stopped)" if e.idea.status == "stopped" else ""
        out.append(row(f"**{e.idea.id}** {cell(e.idea.name)}{stopped}", f"**{e.verdict}**", e, e.why))
    if r.unknown.spend or r.unknown.customers:
        out.append(row("Unknown", "–", r.unknown, "No idea ID found. Not shared out between ideas."))
    out += [
        "",
        f"Payback is {d}-day margin divided by spend, using only spend and customers at least {d} days old. "
        "Above 1.00× the money came back.",
        "", "## Before you act", "",
    ]
    out += [f"- {w}" for w in r.warnings]
    return "\n".join(out) + "\n"
