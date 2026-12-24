"""Write results into the Learnings table that the marketingskills drafting skills read."""

import re
from datetime import date
from pathlib import Path

from . import LedgerError
from .report import Report

HEADER = "| Date | Learning | Evidence | Applies to | Status |"
STATUS = {"keep": "active", "stop": "active", "check": "watch"}
LEARNING = {"keep": "This angle earns back its spend", "stop": "This angle does not earn back its spend", "check": "This angle needs a closer look"}


def learnings(report: Report) -> dict[str, str]:
    rows = {}
    for e in report.lines:
        if e.verdict not in STATUS:
            continue
        i = e.idea
        text = f"{i.id}: {LEARNING[e.verdict]}: \"{i.angle or i.name}\"" + (f" for {i.audience}" if i.audience else "")
        if i.learned:
            text += f". {i.learned}"
        cells = [str(report.as_of), text, f"{e.why} ({e.spend:,.0f} {report.currency} spent, {e.customers} customers)", "ads, ad-creative, copywriting", STATUS[e.verdict]]
        rows[i.id] = "| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |"
    return rows


def sync(project: Path, report: Report, today: date) -> str:
    path = Path(project) / ".agents" / "product-marketing.md"
    rows = learnings(report)
    if not rows:
        return "No verdicts to share yet."
    if not path.exists():
        raise LedgerError(f"{path} does not exist yet. Run the product-marketing skill first; it creates that file.")
    text = path.read_text(encoding="utf-8")
    start = text.find(HEADER)
    if start < 0:
        raise LedgerError(f"{path} has no Learnings table. Add one with this first line:\n{HEADER}")
    table_start = text.index("\n", start) + 1 if "\n" in text[start:] else len(text)
    lines = text[table_start:].split("\n")
    size = next((n for n, l in enumerate(lines) if not l.startswith("|")), len(lines))
    old, rest = lines[:size], lines[size:]
    divider = old[0] if old and set(old[0]) <= set("|-: ") else "|------|----------|----------|------------|--------|"
    mine = re.compile(r"\|[^|]*\|\s*(" + "|".join(map(re.escape, rows)) + r"):")
    empty = re.compile(r"[|\s]*")
    others = [l for l in old if l != divider and not mine.match(l) and not empty.fullmatch(l)]
    # Re-running with nothing new must not touch the file.
    if [l for l in old if mine.match(l)] == list(rows.values()):
        return f"{path} is already up to date."
    text = text[:table_start] + "\n".join([divider, *rows.values(), *others, *rest])

    version = re.search(r"(\*\*Document version:\*\* v)(\d+)", text)
    if version:
        number = int(version[2]) + 1
        text = text.replace(version[0], f"{version[1]}{number}", 1)
        text = re.sub(r"(\*\*Last updated:\*\*).*", rf"\1 {today}", text, count=1)
        entry = f"- v{number} ({today}) — Learnings: results from idea-ledger for {', '.join(rows)}."
        text = re.sub(r"(## Changelog\n(?:\*.*\*\n)?)", lambda m: m[1] + entry + "\n", text, count=1)
    path.write_text(text, encoding="utf-8")
    return f"Wrote {len(rows)} learnings to {path}."
