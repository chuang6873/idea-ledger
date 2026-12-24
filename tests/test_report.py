from datetime import date, timedelta

import pytest

from idea_ledger import LedgerError
from idea_ledger.report import build, to_markdown

END = date(2026, 11, 30)


def order(n, who, day, margin=40.0, campaign="", **extra):
    return {"order_id": str(n), "customer": who, "date": day, "revenue": margin * 2, "margin": margin, "idea_hint": "", "code": "", "campaign": campaign, "content": "", "url": "", **extra}


def spent(day, amount, ad="pl001"):
    return {"platform": "meta", "date": day, "campaign": "", "adset": "", "ad": ad, "spend": amount}


def ago(days):
    return END - timedelta(days=days)


ANCHOR = order("last", "anchor", END)  # sets the report date


def lines(ledger, spend, orders):
    ledger.write_spend(spend)
    ledger.write_orders(orders + [ANCHOR])
    report = build(ledger)
    assert report.as_of == END
    return {e.idea.id: e for e in report.lines}, report


def test_keep_and_stop(ledger):
    got, _ = lines(ledger, [spent(ago(90), 400), spent(ago(90), 2000, "pl002")],
                   [order(n, f"a{n}", ago(80), campaign="pl001") for n in range(30)] + [order(f"b{n}", f"b{n}", ago(80), campaign="pl002") for n in range(10)])
    assert (got["PL001"].verdict, got["PL001"].payback) == ("keep", 3.0)
    assert (got["PL002"].verdict, got["PL002"].payback) == ("stop", 0.2)


def test_recent_customers_and_spend_do_not_move_payback(ledger):
    got, _ = lines(ledger, [spent(ago(60), 100), spent(ago(59), 999)],
                   [order(1, "a", ago(60), campaign="pl001"), order(2, "b", ago(59), campaign="pl001")])
    assert got["PL001"].payback == 0.4


def test_only_the_first_60_days_of_a_customer_count(ledger):
    got, _ = lines(ledger, [spent(ago(100), 100)],
                   [order(1, "a", ago(100), campaign="pl001"), order(2, "a", ago(41), 10), order(3, "a", ago(40), 1000)])
    assert got["PL001"].payback == 0.5


def test_first_order_decides_the_idea(ledger):
    got, _ = lines(ledger, [spent(ago(90), 100), spent(ago(90), 100, "pl002")],
                   [order(1, "a", ago(80), campaign="pl001"), order(2, "a", ago(70), campaign="pl002")])
    assert (got["PL001"].customers, got["PL002"].customers) == (1, 0)


def test_no_customers_stops_on_target_cost_before_payback(ledger):
    got, _ = lines(ledger, [spent(ago(20), 185)], [])  # 3.7 times the target of 50
    assert got["PL001"].verdict == "stop"
    got, _ = lines(ledger, [spent(ago(20), 150)], [])  # 3 times: not yet
    assert got["PL001"].verdict == "wait"
    got, _ = lines(ledger, [spent(ago(2), 900)], [])  # too recent to judge
    assert got["PL001"].verdict == "wait"


def test_untrackable_ideas_are_never_stopped(ledger):
    idea = ledger.idea("PL001")
    idea.trackable = False
    ledger.save(idea)
    got, _ = lines(ledger, [spent(ago(20), 5000)], [])
    assert got["PL001"].verdict == "check" and "ask buyers" in got["PL001"].why


def test_worn_out_winner_becomes_check(ledger):
    got, _ = lines(ledger, [spent(ago(90), 400), spent(ago(20), 1000)], [order(n, f"a{n}", ago(80), campaign="pl001") for n in range(30)])
    assert got["PL001"].verdict == "check"


def test_one_huge_order_is_not_proof(ledger):
    got, _ = lines(ledger, [spent(ago(90), 100)], [order(1, "whale", ago(80), 400, "pl001")])
    assert got["PL001"].verdict == "wait"


def test_unknown_is_shown_and_warned_about(ledger):
    _, report = lines(ledger, [spent(ago(90), 100, "summer sale")], [order(n, f"u{n}", ago(80)) for n in range(5)])
    text = to_markdown(report)
    assert report.unknown.spend == 100 and report.unknown.customers == 6
    assert "100% of customers have no known idea" in text and "| Unknown |" in text


def test_warnings_for_gaps_in_the_data(ledger):
    _, report = lines(ledger, [spent(ago(90), 100), spent(ago(89), 5, "pl099")], [order(1, "a", ago(50))])
    text = " ".join(report.warnings)
    assert "meta spend ends on" in text and "Spend starts before the first order" in text and "PL099" in text


def test_report_stops_where_orders_stop(ledger):
    ledger.write_orders([ANCHOR])
    assert build(ledger, END + timedelta(days=30)).as_of == END


def test_fully_refunded_and_missing_data(ledger):
    with pytest.raises(LedgerError, match="No orders yet"):
        build(ledger)
    got, _ = lines(ledger, [spent(ago(90), 100)], [order(1, "a", ago(80), 0, "pl001")])
    assert got["PL001"].customers == 0
