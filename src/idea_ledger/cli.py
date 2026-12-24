import argparse
import sys
from datetime import date
from pathlib import Path

from . import LedgerError, __version__, demo, links, report, skills, sync
from .importers import import_orders, import_spend
from .store import Idea, Ledger

TEXT_FIELDS = ["quote", "audience", "angle", "proof", "offer"]


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="idea-ledger", description="Follow each campaign idea from ad spend to payback.")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--project", type=Path, default=Path("."), help="folder that holds ledger/ (default: here)")
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    c = sub.add_parser("init", help="start a ledger in this folder")
    c.add_argument("--prefix", help="letters at the start of every ID (default: ID)")
    c.add_argument("--currency", help="default: USD")
    c.add_argument("--target-cost", type=float, help="the most you want to pay for one new customer")
    c.add_argument("--margin-rate", type=float, help="share of revenue you keep, if your orders have no margin column (0.45)")

    c = sub.add_parser("new", help="write down an idea and get its ID")
    c.add_argument("name")
    for f in TEXT_FIELDS:
        c.add_argument(f"--{f}", default="")
    c.add_argument("--often", type=int, choices=range(1, 6), default=0, help="how often customers say it, 1 to 5")
    c.add_argument("--new", type=int, choices=range(1, 6), default=0, help="how new it is for you, 1 to 5")
    c.add_argument("--alias", action="append", default=[], help="discount code or old campaign name that belongs to it")
    c.add_argument("--untrackable", action="store_true", help="spreads by word of mouth, so never say stop")

    sub.add_parser("list", help="every idea, best score first")
    c = sub.add_parser("activate", help="mark an idea as running; it needs proof first")
    c.add_argument("id")
    c = sub.add_parser("stop", help="mark an idea as stopped and write down why")
    c.add_argument("id")
    c.add_argument("--learned", required=True)

    c = sub.add_parser("link", help="make a tracked link and an ad name")
    c.add_argument("id")
    c.add_argument("--url", required=True)
    c.add_argument("--channel", required=True, choices=links.CHANNELS, metavar="CHANNEL", help=", ".join(links.CHANNELS))
    c.add_argument("--variant", default="", help="for example: video-v2")

    c = sub.add_parser("import", help="add ad spend or orders from a CSV export")
    c.add_argument("kind", choices=["spend", "orders"])
    c.add_argument("file", type=Path)
    c.add_argument("--platform", help="for spend: meta, google, ...")
    c.add_argument("--date-format", help="for dates like 03/12/2026: %%m/%%d/%%Y or %%d/%%m/%%Y")
    c.add_argument("--force", action="store_true", help="accept spend lower than what is already there")

    c = sub.add_parser("report", help="what each idea cost and earned, and what to do")
    c.add_argument("--as-of", type=date.fromisoformat, metavar="YYYY-MM-DD")
    sub.add_parser("sync", help="share results with the marketingskills drafting skills")

    c = sub.add_parser("skills", help="install companion skills into .claude/skills")
    c.add_argument("--all", action="store_true", help="every skill, not only the ones used here")
    c = sub.add_parser("demo", help="make an example shop and show its report")
    c.add_argument("folder", type=Path, nargs="?", default=Path("idea-ledger-demo"))
    return p


def run(a) -> str:
    if a.command == "init":
        Ledger.create(a.project, prefix=a.prefix, currency=a.currency, target_cost=a.target_cost, margin_rate=a.margin_rate)
        return "Created ledger/. Next: idea-ledger new \"name\" --quote \"what a customer said\""
    if a.command == "demo":
        ledger = demo.create(a.folder)
        return report.to_markdown(report.build(ledger)) + f"\nThe example is in {a.folder}."
    if a.command == "skills":
        return "\n".join(skills.install(a.project, a.all))

    ledger = Ledger(a.project)
    if a.command == "new":
        idea = Idea(ledger.next_id(), a.name, often=a.often, new=a.new, aliases=a.alias, trackable=not a.untrackable,
                    created=str(date.today()), **{f: getattr(a, f) for f in TEXT_FIELDS})
        for alias in a.alias:
            if "," in alias:
                raise LedgerError("An alias cannot contain a comma. Use --alias once for each.")
            for other in ledger.ideas().values():
                if alias.casefold() in (x.casefold() for x in other.aliases):
                    raise LedgerError(f"Alias '{alias}' already belongs to {other.id}.")
        ledger.save(idea)
        todo = f" Still missing: {', '.join(idea.missing)}." if idea.missing else ""
        return f"{idea.id} saved as a draft in ledger/ideas/{idea.id}.md.{todo}"
    if a.command == "list":
        ideas = sorted(ledger.ideas().values(), key=lambda i: (i.status == "stopped", not i.proof, -i.score, i.id))
        rows = [f"{i.id}  {i.status:<8} {i.score or '–':>5}  {i.name}" + (f"  (missing: {', '.join(i.missing)})" if i.missing else "") for i in ideas]
        return "\n".join(["ID     status   score  name", *rows]) if rows else "No ideas yet."
    if a.command == "activate":
        idea = ledger.idea(a.id)
        if idea.missing:
            raise LedgerError(f"{idea.id} is not ready. Fill in {', '.join(idea.missing)} in ledger/ideas/{idea.id}.md.")
        idea.status = "active"
        ledger.save(idea)
        return f"{idea.id} is active."
    if a.command == "stop":
        idea = ledger.idea(a.id)
        idea.status, idea.stopped, idea.learned = "stopped", str(date.today()), a.learned
        ledger.save(idea)
        return f"{idea.id} is marked as stopped. This does not pause any ads; do that on the ad platform."
    if a.command == "link":
        made = links.link(ledger.idea(a.id), a.url, a.channel, a.variant)
        return f"Link           {made['url']}\nAd name        {made['ad_name']}\nCampaign name  {made['campaign']}"
    if a.command == "import":
        if a.kind == "spend":
            return import_spend(ledger, a.file, a.platform or "", a.date_format, a.force)
        return import_orders(ledger, a.file, a.date_format)
    if a.command == "report":
        made = report.build(ledger, a.as_of)
        text = report.to_markdown(made)
        folder = ledger.root / "reports"
        folder.mkdir(exist_ok=True)
        (folder / f"{made.as_of}.md").write_text(text, encoding="utf-8")
        return text
    return sync.sync(a.project, report.build(ledger), date.today())


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = parser().parse_args(argv)
    try:
        print(run(args))
        return 0
    except LedgerError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
