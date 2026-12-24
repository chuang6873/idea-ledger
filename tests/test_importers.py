import pytest

from idea_ledger import LedgerError
from idea_ledger.importers import import_orders, import_spend, parse_number

META = "Campaign name,Day,Ad name,Amount spent (USD)\n"


def test_meta_export_with_total_row(ledger, write):
    f = write(META + ",,,30.00\npl001_a,2026-10-01,v1,10.00\npl001_a,2026-10-02,v1,20.00\n")
    assert "2 rows, 2026-10-01 to 2026-10-02, 30.00 USD" in import_spend(ledger, f, "Meta")
    assert [r["spend"] for r in ledger.spend()] == [10, 20]


def test_google_export_utf16_tabs_and_title_rows(ledger, write):
    f = write('Campaign report\n"October 1, 2026 - October 2, 2026"\nDay\tCampaign\tCurrency code\tCost\n'
              '"Oct 1, 2026"\tPL002 search\tUSD\t"1,200.50"\nTotal: Account\t --\tUSD\t"1,200.50"\n', encoding="utf-16")
    import_spend(ledger, f, "google")
    assert [(r["campaign"], r["spend"]) for r in ledger.spend()] == [("PL002 search", 1200.5)]


def test_importing_twice_or_after_renaming_does_not_double(ledger, write):
    import_spend(ledger, write(META + "old,2026-10-01,v1,10\n"), "meta")
    import_spend(ledger, write(META + "new,2026-10-01,v1,10\n"), "meta")
    assert [r["campaign"] for r in ledger.spend()] == ["new"]


def test_other_platforms_and_dates_are_kept(ledger, write):
    import_spend(ledger, write(META + "a,2026-10-01,v1,10\n"), "meta")
    import_spend(ledger, write(META + "a,2026-10-01,v1,10\n"), "tiktok")
    import_spend(ledger, write(META + "a,2026-10-02,v1,10\n"), "meta")
    assert len(ledger.spend()) == 3


def test_partial_export_is_refused_unless_forced(ledger, write):
    import_spend(ledger, write(META + "a,2026-10-01,v1,10\nb,2026-10-01,v1,90\n"), "meta")
    partial = write(META + "a,2026-10-01,v1,10\n")
    with pytest.raises(LedgerError, match="would lose spend"):
        import_spend(ledger, partial, "meta")
    import_spend(ledger, partial, "meta", force=True)
    assert len(ledger.spend()) == 1


@pytest.mark.parametrize("text,message", [
    ("Campaign name,Reporting starts,Reporting ends,Amount spent (USD)\na,2026-10-01,2026-10-31,10\n", "daily breakdown"),
    ("Campaign name,Day,Amount spent (EUR)\na,2026-10-01,10\n", "EUR"),
    ("Campaign name,Day,Cost\na,03/12/2026,10\n", "--date-format"),
    ("Campaign name,Day,Cost\na,2026-10-01,\"12,50\"\n", "cannot read '12,50'"),
    ("Day,Cost\n2026-10-01,10\n", "needs a campaign"),
    ("Day,Campaign\n2026-10-01,a\n", "missing column spend"),
    ("", "missing column"),
])
def test_unclear_spend_files_are_refused(ledger, write, text, message):
    with pytest.raises(LedgerError, match=message):
        import_spend(ledger, write(text), "meta")
    assert ledger.spend() == []


SHOPIFY = "Name,Email,Financial Status,Currency,Subtotal,Total,Discount Code,Refunded Amount,Created at,Lineitem name,Cancelled at\n"


def test_shopify_export(ledger, write):
    ledger.config["margin_rate"] = 0.5
    text = import_orders(ledger, write(SHOPIFY
        + "#1,Ann@x.com,paid,USD,100.00,110.00,DINNER,20.00,2026-10-01 09:00:00 -0500,Lamp,\n"
        + "#1,Ann@x.com,,,,,,,2026-10-01 09:00:00 -0500,Bulb,\n"
        + "#2,ann@x.com ,paid,USD,50.00,55.00,,0.00,2026-10-05 09:00:00 -0500,Bulb,\n"
        + "#3,bo@x.com,voided,USD,50.00,55.00,,0.00,2026-10-05 09:00:00 -0500,Bulb,\n"))
    a, b = ledger.orders()
    assert (a["revenue"], a["code"], b["revenue"]) == (80, "DINNER", 50)
    assert a["customer"] == b["customer"]
    assert "1 cancelled" in text
    assert "ann" not in (ledger.root / "data" / "orders.csv").read_text().lower()


def test_order_cancelled_later_is_removed(ledger, write):
    ledger.config["margin_rate"] = 0.5
    import_orders(ledger, write(SHOPIFY + "#1,a@x.com,paid,USD,100,100,,0,2026-10-01,Lamp,\n"))
    import_orders(ledger, write(SHOPIFY + "#1,a@x.com,paid,USD,100,100,,0,2026-10-01,Lamp,2026-10-03\n"))
    assert ledger.orders() == []


def test_margin_is_required_and_cogs_works(ledger, write):
    with pytest.raises(LedgerError, match="margin, not revenue"):
        import_orders(ledger, write("order_id,customer,date,revenue\n1,a,2026-10-01,100\n"))
    import_orders(ledger, write("order_id,customer,date,revenue,refund,cogs\n1,a,2026-10-01,100,10,30\n"))
    assert ledger.orders()[0]["margin"] == 60


def test_repeated_order_with_amounts_is_refused(ledger, write):
    with pytest.raises(LedgerError, match="appears twice"):
        import_orders(ledger, write("order_id,customer,date,revenue,margin\n1,a,2026-10-01,10,5\n1,a,2026-10-01,10,5\n"))


@pytest.mark.parametrize("text,value", [("$1,234.50", 1234.5), ("(12.00)", -12), ("-$3", -3), ("NT$90", 90), ("USD 7", 7)])
def test_numbers(text, value):
    assert parse_number(text, "") == value
