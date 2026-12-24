"""The ledger folder: settings, one Markdown file per idea, and two data files."""

import csv
import json
import re
import secrets
from dataclasses import dataclass, field, fields
from datetime import date
from pathlib import Path

from . import LedgerError

DEFAULTS = {
    "prefix": "ID",
    "currency": "USD",
    "payback_days": 60,
    "conversion_lag_days": 7,
    "confidence": 0.9,
    "target_cost": None,
    "margin_rate": None,
}
SPEND_FIELDS = ["platform", "date", "campaign", "adset", "ad", "spend"]
ORDER_FIELDS = ["order_id", "customer", "date", "revenue", "margin", "idea_hint", "code", "campaign", "content", "url"]
STATUSES = ("draft", "active", "stopped")


@dataclass
class Idea:
    id: str
    name: str = ""
    status: str = "draft"
    quote: str = ""
    audience: str = ""
    angle: str = ""
    proof: str = ""
    offer: str = ""
    often: int = 0
    new: int = 0
    trackable: bool = True
    aliases: list[str] = field(default_factory=list)
    created: str = ""
    stopped: str = ""
    learned: str = ""
    notes: str = ""

    @property
    def score(self) -> int:
        return self.often * self.new

    @property
    def missing(self) -> list[str]:
        return [f for f in ("quote", "audience", "angle", "proof", "offer") if not getattr(self, f)]


def _one_line(text: str) -> str:
    return " ".join(str(text).split())


def dump_idea(idea: Idea) -> str:
    lines = ["---"]
    for f in fields(Idea):
        if f.name == "notes":
            continue
        value = getattr(idea, f.name)
        if isinstance(value, bool):
            value = "yes" if value else "no"
        elif isinstance(value, list):
            value = ", ".join(value)
        lines.append(f"{f.name}: {_one_line(value)}".rstrip())
    return "\n".join(lines) + "\n---\n" + (f"\n{idea.notes.strip()}\n" if idea.notes.strip() else "")


def parse_idea(text: str, where: str) -> Idea:
    match = re.match(r"\ufeff?---\s*\n(.*?)\n---\s*(?:\n|$)(.*)", text, re.S)
    if not match:
        raise LedgerError(f"{where}: expected settings between two '---' lines at the top.")
    known = {f.name for f in fields(Idea)}
    values: dict = {"notes": match[2].strip()}
    for line in match[1].splitlines():
        if not line.strip():
            continue
        key, colon, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if not colon or key not in known:
            raise LedgerError(f"{where}: unknown line '{line.strip()}'.")
        if key == "aliases":
            values[key] = [a.strip() for a in value.split(",") if a.strip()]
        elif key == "trackable":
            if value.lower() not in ("yes", "no", ""):
                raise LedgerError(f"{where}: trackable must be yes or no.")
            values[key] = value.lower() != "no"
        elif key in ("often", "new"):
            if value not in ("", "0", "1", "2", "3", "4", "5"):
                raise LedgerError(f"{where}: {key} must be a whole number from 1 to 5.")
            values[key] = int(value or 0)
        else:
            values[key] = value
    if values.get("status") not in STATUSES:
        raise LedgerError(f"{where}: status must be one of {', '.join(STATUSES)}.")
    return Idea(**values)


class Ledger:
    def __init__(self, project: Path):
        self.project = Path(project)
        self.root = self.project / "ledger"
        path = self.root / "config.json"
        if not path.exists():
            raise LedgerError(f"No ledger in {self.project.resolve()}. Run 'idea-ledger init' first.")
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise LedgerError(f"{path}: not valid JSON ({e}).") from None
        unknown = set(loaded) - set(DEFAULTS)
        if unknown:
            raise LedgerError(f"{path}: unknown setting '{sorted(unknown)[0]}'.")
        self.config = {**DEFAULTS, **loaded}
        self._check_config(path)

    def _check_config(self, path):
        c = self.config

        def number(key, low, high, optional=False):
            v = c[key]
            if optional and v is None:
                return
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not low < v <= high:
                raise LedgerError(f"{path}: {key} must be a number above {low} and at most {high}.")

        number("payback_days", 0, 3650)
        number("conversion_lag_days", -1, 365)
        number("confidence", 0.5, 0.999)
        number("target_cost", 0, 1e12, optional=True)
        number("margin_rate", 0, 1, optional=True)
        if not re.fullmatch(r"[A-Za-z]{1,8}", str(c["prefix"])):
            raise LedgerError(f"{path}: prefix must be 1 to 8 letters.")

    @classmethod
    def create(cls, project: Path, **settings) -> "Ledger":
        root = Path(project) / "ledger"
        if (root / "config.json").exists():
            raise LedgerError(f"There is already a ledger in {Path(project).resolve()}.")
        (root / "ideas").mkdir(parents=True, exist_ok=True)
        (root / "data").mkdir(exist_ok=True)
        config = {**DEFAULTS, **{k: v for k, v in settings.items() if v is not None}}
        config["prefix"] = config["prefix"].upper()
        config["currency"] = config["currency"].upper()
        path = root / "config.json"
        path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        (root / ".gitignore").write_text("# sales data and the key that hides customer IDs\ndata/\nreports/\n", encoding="utf-8")
        try:
            return cls(project)
        except LedgerError:
            path.unlink()
            raise

    @property
    def key(self) -> bytes:
        path = self.root / "data" / "customer.key"
        if not path.exists():
            path.parent.mkdir(exist_ok=True)
            path.write_text(secrets.token_hex(32), encoding="utf-8")
        return path.read_text(encoding="utf-8").strip().encode()

    # ideas

    def ideas(self) -> dict[str, Idea]:
        found: dict[str, Idea] = {}
        for path in sorted((self.root / "ideas").glob("*.md")):
            idea = parse_idea(path.read_text(encoding="utf-8"), path.name)
            if idea.id != path.stem:
                raise LedgerError(f"{path.name}: the id inside is '{idea.id}'. It must match the file name.")
            found[idea.id] = idea
        owner: dict[str, str] = {}
        for idea in found.values():
            for alias in idea.aliases:
                other = owner.setdefault(alias.casefold(), idea.id)
                if other != idea.id:
                    raise LedgerError(f"Alias '{alias}' is on both {other} and {idea.id}. It can only belong to one.")
        return found

    def idea(self, idea_id: str) -> Idea:
        ideas = self.ideas()
        if idea_id.upper() not in ideas:
            raise LedgerError(f"No idea called {idea_id}. Run 'idea-ledger list' to see them.")
        return ideas[idea_id.upper()]

    def save(self, idea: Idea):
        (self.root / "ideas" / f"{idea.id}.md").write_text(dump_idea(idea), encoding="utf-8")

    def next_id(self) -> str:
        prefix = self.config["prefix"].upper()
        numbers = [int(i[len(prefix):]) for i in self.ideas() if re.fullmatch(rf"{prefix}\d+", i)]
        return f"{prefix}{max(numbers, default=0) + 1:03d}"

    # data

    def _read(self, name: str, columns: list[str]) -> list[dict]:
        path = self.root / "data" / name
        if not path.exists():
            return []
        with path.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        for row in rows:
            row["date"] = date.fromisoformat(row["date"])
            for key in ("spend", "revenue", "margin"):
                if key in row:
                    row[key] = float(row[key]) if row[key] != "" else None
        return rows

    def _write(self, name: str, columns: list[str], rows: list[dict]):
        path = self.root / "data" / name
        path.parent.mkdir(exist_ok=True)
        temp = path.with_suffix(".tmp")
        with temp.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, columns)
            writer.writeheader()
            for row in rows:
                writer.writerow({k: "" if row[k] is None else row[k] for k in columns})
        temp.replace(path)

    def spend(self) -> list[dict]:
        return self._read("spend.csv", SPEND_FIELDS)

    def orders(self) -> list[dict]:
        return self._read("orders.csv", ORDER_FIELDS)

    def write_spend(self, rows: list[dict]):
        self._write("spend.csv", SPEND_FIELDS, sorted(rows, key=lambda r: (r["platform"], r["date"], r["campaign"], r["ad"])))

    def write_orders(self, rows: list[dict]):
        self._write("orders.csv", ORDER_FIELDS, sorted(rows, key=lambda r: (r["date"], r["order_id"])))
