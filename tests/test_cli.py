import json
import subprocess
from datetime import date

import pytest

from idea_ledger import LedgerError, skills
from idea_ledger.cli import main
from idea_ledger.report import build
from idea_ledger.store import Ledger, dump_idea, parse_idea
from idea_ledger.sync import sync


@pytest.fixture
def run(tmp_path, capsys):
    def _run(*args, ok=True):
        code = main(["--project", str(tmp_path), *args])
        out = capsys.readouterr()
        assert (code == 0) == ok, out.err
        return out.out if ok else out.err
    return _run


def test_from_idea_to_active(run, tmp_path):
    run("init", "--prefix", "pl")
    assert "PL001 saved" in run("new", "side view", "--quote", "I say: \"no\"\nagain", "--angle", "a", "--audience", "b", "--offer", "c", "--alias", "SIDE20")
    assert "Fill in proof" in run("activate", "PL001", ok=False)
    path = tmp_path / "ledger" / "ideas" / "PL001.md"
    path.write_text(path.read_text().replace("proof:", "proof: a call"))
    run("activate", "pl001")
    assert Ledger(tmp_path).idea("PL001").quote == 'I say: "no" again'
    assert "already belongs to PL001" in run("new", "x", "--alias", "side20", ok=False)
    run("stop", "PL001", "--learned", "too dear")
    assert "stopped" in run("list")


def test_errors_are_readable(run, tmp_path):
    assert "Run 'idea-ledger init' first" in run("list", ok=False)
    run("init")
    assert "already a ledger" in run("init", ok=False)
    assert "Cannot read" in run("import", "orders", "nope.csv", ok=False)
    assert "--platform" in run("import", "spend", "nope.csv", ok=False)
    (tmp_path / "ledger" / "ideas" / "ID001.md").write_text("status: active\n")
    assert "ID001.md" in run("list", ok=False)


def test_bad_settings_leave_nothing_behind(run, tmp_path):
    assert "margin_rate" in run("init", "--margin-rate", "45", ok=False)
    run("init", "--margin-rate", "0.45")


def test_hand_edited_notes_survive():
    text = "---\nid: ID001\nstatus: draft\ntrackable: no\naliases: A, B\n---\n\nMy notes --- here\n"
    idea = parse_idea(text, "x")
    assert idea.aliases == ["A", "B"] and not idea.trackable
    assert parse_idea(dump_idea(idea), "x") == idea


@pytest.fixture
def shop(tmp_path, capsys):
    assert main(["demo", str(tmp_path / "shop")]) == 0
    capsys.readouterr()
    return tmp_path / "shop"


def test_demo_shows_every_kind_of_verdict(shop):
    verdicts = {e.idea.id: e.verdict for e in build(Ledger(shop)).lines}
    assert verdicts == {"BL001": "keep", "BL002": "stop", "BL003": "stop", "BL004": "wait", "BL005": "check", "BL006": "check"}


# Same headings as the template in coreyhaines31/marketingskills (MIT), so that sync is tested on the real layout.
CONTEXT = """# Product Marketing Context

**Document version:** v3
**Last updated:** 2026-11-01

## Learnings
*Decisions and tested lessons. Newest first. Keep it to about 20 active entries.*
| Date | Learning | Evidence | Applies to | Status |
|------|----------|----------|------------|--------|
| 2026-10-01 | Mine | kept | ads | active |

## Changelog
*Newest first. One line per revision: what changed and why.*
- v3 (2026-11-01) — Something.
"""


def test_sync_adds_learnings_without_touching_the_rest(shop):
    path = shop / ".agents" / "product-marketing.md"
    with pytest.raises(LedgerError, match="product-marketing skill first"):
        sync(shop, build(Ledger(shop)), date(2026, 12, 1))
    path.parent.mkdir()
    path.write_text(CONTEXT)
    sync(shop, build(Ledger(shop)), date(2026, 12, 1))
    first = path.read_text()
    assert "| BL001: This angle earns back" in first and "| 2026-10-01 | Mine | kept | ads | active |" in first
    assert "BL004" not in first.split("## Changelog")[0]  # no verdict yet
    assert "**Document version:** v4" in first and "- v4 (2026-12-01)" in first and "- v3 (2026-11-01) — Something." in first
    assert "already up to date" in sync(shop, build(Ledger(shop)), date(2026, 12, 2))
    assert path.read_text() == first


def test_skills_install_from_pinned_commit(tmp_path):
    repo = tmp_path / "upstream"
    for name in ("one", "two", "three"):
        (repo / "skills" / name).mkdir(parents=True)
        (repo / "skills" / name / "SKILL.md").write_text(name)
    (repo / "LICENSE").write_text("MIT")
    git = lambda *a: subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q"), git("add", "."), git("commit", "-qm", "x")
    source = {"x": {"url": str(repo), "commit": git("rev-parse", "HEAD"), "license": "MIT", "skills": ["one", "two"]}}
    mine = tmp_path / ".claude" / "skills" / "two"
    mine.mkdir(parents=True)
    (mine / "SKILL.md").write_text("my own")

    messages = skills.install(tmp_path, sources=source)
    assert "1 skills" in messages[0] and "two" in messages[1]
    assert (mine / "SKILL.md").read_text() == "my own"
    assert "name: idea-ledger" in (mine.parent / "idea-ledger" / "SKILL.md").read_text()
    one = mine.parent / "one"
    assert (one / "LICENSE").read_text() == "MIT" and json.loads((one / ".source.json").read_text())["commit"] == source["x"]["commit"]
    assert not (mine.parent / "three").exists()
    skills.install(tmp_path, everything=True, sources=source)
    assert (mine.parent / "three").exists()
