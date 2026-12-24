"""Read ad spend and order exports. Anything unclear is an error, never a guess."""

import csv
import hashlib
import hmac
import io
import re
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from . import LedgerError
from .store import Ledger

SPEND_COLUMNS = {
    "date": ["date", "day", "reporting starts"],
    "end": ["reporting ends"],
    "spend": ["spend", "amount spent", "cost"],
    "campaign": ["campaign name", "campaign"],
    "adset": ["ad set name", "ad set", "ad group name", "ad group"],
    "ad": ["ad name", "ad"],
    "currency": ["currency", "currency code"],
}
ORDER_COLUMNS = {
    "order_id": ["order_id", "order id", "order number", "order", "name"],
    "customer": ["customer_id", "customer id", "customer", "customer email", "email"],
    "date": ["date", "order date", "created at", "created_at", "paid at"],
    "revenue": ["net revenue", "subtotal", "revenue", "amount", "total"],
    "refund": ["refunded amount", "refund", "refunds"],
    "margin": ["margin", "gross margin", "profit"],
    "cogs": ["cogs", "cost of goods", "cost of goods sold"],
    "idea_hint": ["idea", "idea id", "first idea"],
    "code": ["discount code", "discount_code", "coupon", "code"],
    "campaign": ["utm_campaign", "utm campaign", "campaign"],
    "content": ["utm_content", "utm content"],
    "url": ["landing page", "landing_page", "landing site", "landing url"],
    "currency": ["currency", "currency code"],
    "cancelled": ["cancelled at", "canceled at"],
    "status": ["financial status"],
}


def read_table(path: Path) -> list[list[str]]:
    try:
        raw = Path(path).read_bytes()
    except OSError as e:
        raise LedgerError(f"Cannot read {path}: {e.strerror}.") from None
    if raw[:2] == b"PK":
        raise LedgerError(f"{path} is an Excel file. Save it as CSV first.")
    encoding = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError:
        raise LedgerError(f"{path} is not UTF-8. Save it as 'CSV UTF-8' first.") from None
    head = "\n".join(text.splitlines()[:5])
    delimiter = max(",\t;", key=head.count)
    return list(csv.reader(io.StringIO(text), delimiter=delimiter))


def _clean(header: str) -> tuple[str, str]:
    """'Amount spent (USD)' -> ('amount spent', 'USD')"""
    m = re.fullmatch(r"\s*(.*?)\s*(?:\(([A-Za-z]{3})\))?\s*", header)
    return m[1].casefold(), (m[2] or "").upper()


def find_columns(table, wanted, required, path) -> tuple[int, dict[str, int], str]:
    """Locate the header row (some exports put a title above it) and map its columns."""
    best: dict[str, int] = {}
    for i, row in enumerate(table[:15]):
        cleaned = [_clean(h) for h in row]
        names = [name for name, _ in cleaned]
        found = {k: names.index(a) for k, options in wanted.items() for a in reversed(options) if a in names}
        if all(k in found for k in required):
            return i, found, next((c for _, c in cleaned if c), "")
        if len(found) > len(best):
            best = found
    missing = [k for k in required if k not in best]
    options = "; ".join(f"{k} (called one of: {', '.join(wanted[k])})" for k in missing)
    raise LedgerError(f"{path}: missing column {options}.")


def parse_number(text: str, where: str) -> float:
    s = re.sub(r"^(-?)\s*(?:[A-Z]{3}|[A-Z]{0,2}[$€£¥])\s*(-?)", r"\1\2", text.strip())
    negative = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("-()")
    if not re.fullmatch(r"\d+(\.\d+)?|\d{1,3}(,\d{3})+(\.\d+)?", s):
        raise LedgerError(f"{where}: cannot read '{text}' as an amount. Use the form 1234.56.")
    value = float(s.replace(",", ""))
    return -value if negative else value


def parse_date(text: str, where: str, fmt: str | None) -> date:
    text = text.strip()
    formats = [fmt] if fmt else ["%Y-%m-%d", "%Y/%m/%d", "%b %d, %Y", "%B %d, %Y", "%d %b %Y"]
    short = re.match(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}(?=$|[T ])", text)
    for candidate in ([text] if fmt or not short else [short[0]]):
        for f in formats:
            try:
                return datetime.strptime(candidate, f).date()
            except ValueError:
                pass
    hint = "" if fmt else " If your dates look like 03/12/2026, say which part is the month: --date-format %m/%d/%Y or %d/%m/%Y."
    raise LedgerError(f"{where}: cannot read '{text}' as a date.{hint}")


def _check_currency(value: str, ledger: Ledger, where: str):
    want = ledger.config["currency"]
    if value and value.upper() != want:
        raise LedgerError(f"{where}: amounts are in {value.upper()} but this ledger uses {want}. Convert them first.")


def import_spend(ledger: Ledger, path: Path, platform: str, date_format: str | None = None, force: bool = False) -> str:
    platform = platform.strip().lower()
    if not platform:
        raise LedgerError("Say which platform the spend is from, for example --platform meta.")
    table = read_table(path)
    header, col, currency = find_columns(table, SPEND_COLUMNS, ["date", "spend"], path)
    if not {"campaign", "adset", "ad"} & set(col):
        raise LedgerError(f"{path}: needs a campaign, ad set or ad name column, because the idea ID is in the name.")
    _check_currency(currency, ledger, str(path))

    totals: dict = defaultdict(float)
    count = 0
    for n, row in enumerate(table[header + 1:], header + 2):
        get = lambda k: row[col[k]].strip() if k in col and col[k] < len(row) else ""
        names = [get("campaign"), get("adset"), get("ad")]
        # Summary rows have no date, or a date and no names.
        if not get("date") or get("date").lower().startswith("total") or not any(names):
            continue
        where = f"{path}, line {n}"
        day = parse_date(get("date"), where, date_format)
        if get("end") and parse_date(get("end"), where, date_format) != day:
            raise LedgerError(f"{where}: this row covers several days. Export again with a daily breakdown.")
        _check_currency(get("currency"), ledger, where)
        amount = parse_number(get("spend"), where) if get("spend") not in ("", "--") else 0.0
        if amount < 0:
            raise LedgerError(f"{where}: spend is negative ({get('spend')}).")
        totals[(platform, day, *names)] += amount
        count += 1
    if not count:
        raise LedgerError(f"{path}: no spend rows found.")

    first, last = min(k[1] for k in totals), max(k[1] for k in totals)
    existing = ledger.spend()
    in_period = lambda r: r["platform"] == platform and first <= r["date"] <= last
    same = [r for r in existing if in_period(r)]
    before, after = sum(r["spend"] for r in same), sum(totals.values())
    if after < before * 0.98 and not force:
        raise LedgerError(
            f"{path} has {after:,.2f} of {platform} spend for {first} to {last}, but the ledger already has {before:,.2f}. "
            "An export replaces that period, so this would lose spend. Export the whole account, or add --force if the lower number is right."
        )
    kept = [r for r in existing if not in_period(r)]
    new = [dict(zip(["platform", "date", "campaign", "adset", "ad"], k), spend=round(v, 6)) for k, v in totals.items()]
    ledger.write_spend(kept + new)
    replaced = f" Replaced {before:,.2f} already there." if same else ""
    return f"{platform}: {count} rows, {first} to {last}, {after:,.2f} {ledger.config['currency']} spent.{replaced}"


def import_orders(ledger: Ledger, path: Path, date_format: str | None = None) -> str:
    table = read_table(path)
    header, col, currency = find_columns(table, ORDER_COLUMNS, ["order_id", "customer", "date", "revenue"], path)
    _check_currency(currency, ledger, str(path))
    if "margin" not in col and "cogs" not in col and ledger.config["margin_rate"] is None:
        raise LedgerError(
            f"{path}: payback needs margin, not revenue. Add a margin or cogs column, or set margin_rate in ledger/config.json "
            "(for example 0.45 if you keep 45% after product costs)."
        )
    key = ledger.key
    orders = {r["order_id"]: r for r in ledger.orders()}
    seen: set[str] = set()
    removed = no_customer = 0
    for n, row in enumerate(table[header + 1:], header + 2):
        get = lambda k: row[col[k]].strip() if k in col and col[k] < len(row) else ""
        order_id, where = get("order_id"), f"{path}, line {n}"
        if not order_id:
            continue
        if order_id in seen:
            if get("revenue"):
                raise LedgerError(f"{where}: order {order_id} appears twice with an amount. Export one row per order.")
            continue  # Shopify repeats the order for each extra product, without the amounts
        seen.add(order_id)
        if get("cancelled") or get("status").lower() == "voided":
            orders.pop(order_id, None)
            removed += 1
            continue
        if not get("customer"):
            no_customer += 1
        _check_currency(get("currency"), ledger, where)
        amount = lambda k: parse_number(get(k), where) if get(k) else 0.0
        revenue = parse_number(get("revenue"), where) - abs(amount("refund"))
        if "margin" in col:
            margin = parse_number(get("margin"), where)
        elif "cogs" in col:
            margin = revenue - parse_number(get("cogs"), where)
        else:
            margin = None  # worked out from margin_rate when reporting
        # Without a customer, the order can only be its own customer.
        who = get("customer").casefold() or f"order:{order_id}"
        orders[order_id] = {
            "order_id": order_id,
            "customer": hmac.new(key, who.encode(), hashlib.sha256).hexdigest()[:16],
            "date": parse_date(get("date"), where, date_format),
            "revenue": round(revenue, 6),
            "margin": None if margin is None else round(margin, 6),
            **{k: get(k) for k in ("idea_hint", "code", "campaign", "content", "url")},
        }
    if not seen:
        raise LedgerError(f"{path}: no orders found.")
    ledger.write_orders(list(orders.values()))
    used = ", ".join(f"{k}='{table[header][i].strip()}'" for k, i in col.items() if k in ("customer", "revenue", "margin", "cogs"))
    text = f"{len(seen) - removed} orders read ({used}). The ledger now has {len(orders)}."
    if removed:
        text += f" {removed} cancelled or voided orders left out."
    if no_customer:
        text += f" {no_customer} orders have no customer, so each counts as a new one."
    return text
