"""A made-up shop that sells bike lights, with one idea for each kind of verdict."""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

from .importers import import_orders, import_spend
from .store import Idea, Ledger

START, END = date(2026, 7, 1), date(2026, 11, 30)
IDEAS = [
    # idea, spend a day, chance of a customer a day, first day, last day, channel; then a change late on
    (Idea("BL001", "seen from the side", "active", "Cars pull out because they never see me from the side", "People who ride to work", "Be seen from the side", "Photos from 50 m, with and without", "Two lights, 30 days to return", 5, 4), 40, 1.75, 0, 152, "meta"),
    (Idea("BL002", "cheaper than a taxi", "active", "One flat battery and I am paying for a taxi", "People who ride to work", "One charge lasts all week", "Battery test, 11 hours", "Free charger", 3, 3), 35, 0.55, 0, 152, "meta"),
    (Idea("BL003", "gift for a rider", "active", "I never know what to buy him", "Partners of riders", "A gift they will use every day", "312 gift orders last year", "Gift box included", 3, 5), 45, 0.35, 118, 152, "meta"),
    (Idea("BL004", "stolen lights", "active", "Third set stolen this year", "City riders", "Locks to the bike", "Video of 60 seconds with a crowbar", "Free replacement if stolen", 4, 5), 30, 1.0, 100, 152, "google"),
    (Idea("BL005", "club night ride", "active", "Half the club had the same light by spring", "Riding clubs", "What your club rides with", "Three clubs, named", "Club code, 10% off", 2, 4, trackable=False, aliases=["CLUBNIGHT"]), 12, 0.13, 20, 152, "meta"),
    (Idea("BL006", "winter commute", "active", "It is dark both ways now", "People who ride to work", "Dark both ways", "Lux readings at 7am and 5pm", "Two lights, 30 days to return", 4, 2), 45, 1.9, 0, 152, "google"),
    (Idea("BL007", "lightest on the market", "draft", "I count every gram", "Racers", "The lightest light", "", "Two lights, 30 days to return", 2, 5), 0, 0, 0, 0, ""),
]


def create(folder: Path) -> Ledger:
    folder = Path(folder)
    ledger = Ledger.create(folder, prefix="BL", target_cost=30)
    rng = random.Random(7)
    spend = {"meta": [], "google": []}
    orders = []
    customers = 0

    def new_customer(day, idea, channel):
        nonlocal customers
        customers += 1
        who, when, first = f"rider{customers}@example.com", day, True
        while when <= END:
            revenue = rng.choice([49, 49, 49, 79, 79, 119])
            code = "CLUBNIGHT" if first and idea == "BL005" and rng.random() < 0.7 else ""
            campaign = f"{idea.lower()}_ad" if first and idea and not code else ""
            orders.append([f"#{1000 + len(orders)}", who, when, revenue, round(revenue * 0.48, 2), code, campaign])
            if rng.random() > 0.15:
                break
            when, first = when + timedelta(days=rng.randint(10, 70)), False

    for n in range((END - START).days + 1):
        day = START + timedelta(days=n)
        for idea, cost, rate, first, last, channel in IDEAS:
            if not channel or not first <= n <= last:
                continue
            if idea.id == "BL006" and n > 95:  # worked at first, then wore out
                rate = 0.7
            amount = round(cost * rng.uniform(0.85, 1.15), 2)
            spend[channel].append([day, f"{idea.id.lower()}_{idea.name.replace(' ', '-')}", amount])
            for _ in range(8):
                if rng.random() < rate / 8:
                    new_customer(day, idea.id, channel)
        if rng.random() < 0.6:
            new_customer(day, "", "")

    for idea, *_ in IDEAS:
        idea.created = str(START)
        ledger.save(idea)
    exports = folder / "exports"
    exports.mkdir(exist_ok=True)
    _write(exports / "meta-ads.csv", ["Day", "Campaign name", "Amount spent (USD)"], spend["meta"])
    _write(exports / "google-ads.csv", ["Day", "Campaign", "Cost"], spend["google"])
    _write(exports / "orders.csv", ["Order ID", "Email", "Date", "Subtotal", "Margin", "Discount code", "utm_campaign"], orders)
    import_spend(ledger, exports / "meta-ads.csv", "meta")
    import_spend(ledger, exports / "google-ads.csv", "google")
    import_orders(ledger, exports / "orders.csv")
    return ledger


def _write(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([header, *rows])
