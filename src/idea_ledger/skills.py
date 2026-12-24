"""Install skills from the two companion projects, at commits that were checked."""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import LedgerError

SOURCES = {
    "marketingskills": {
        "url": "https://github.com/coreyhaines31/marketingskills",
        "commit": "52e78c716af775e50b80f72025413872aa0b09b5",
        "license": "MIT, Copyright (c) 2025 Corey Haines",
        "skills": ["product-marketing", "customer-research", "copywriting", "ad-creative", "ads", "ab-testing", "analytics", "attribution"],
    },
    "ryze": {
        "url": "https://github.com/Ryze-AI-Adgent/marketing-engineering-skills",
        "commit": "401a57013da497525d83d044824510c62a2d079e",
        "license": "MIT, as stated in its README and plugin.json",
        "skills": ["customer-message-tester", "campaign-naming-convention-builder", "utm-tracking-generator", "meta-ads-audit", "google-ads-audit", "wasted-spend-finder", "creative-fatigue-detection", "cpa-diagnostics"],
    },
}
MARK = ".source.json"


def _git(*args):
    try:
        subprocess.run(["git", *args], check=True, capture_output=True, text=True)
    except FileNotFoundError:
        raise LedgerError("git is not installed.") from None
    except subprocess.CalledProcessError as e:
        raise LedgerError(f"git failed: {e.stderr.strip()}") from None


def install(project: Path, everything: bool = False, sources: dict = SOURCES) -> list[str]:
    target = Path(project) / ".claude" / "skills"
    messages = []
    own = target / "idea-ledger"
    own.mkdir(parents=True, exist_ok=True)
    shutil.copy(Path(__file__).parent / "skill" / "SKILL.md", own)
    for name, source in sources.items():
        with tempfile.TemporaryDirectory() as tmp:
            _git("init", "-q", tmp)
            _git("-C", tmp, "fetch", "-q", "--depth", "1", source["url"], source["commit"])
            _git("-C", tmp, "checkout", "-q", "FETCH_HEAD")
            available = sorted(p.parent.name for p in Path(tmp, "skills").glob("*/SKILL.md"))
            wanted = available if everything else source["skills"]
            done, skipped = 0, []
            for skill in wanted:
                if skill not in available:
                    raise LedgerError(f"{name} has no skill called {skill} at {source['commit'][:7]}.")
                dest = target / skill
                if dest.exists() and not _ours(dest, source["url"]):
                    skipped.append(skill)
                    continue
                shutil.rmtree(dest, ignore_errors=True)
                shutil.copytree(Path(tmp, "skills", skill), dest)
                (dest / MARK).write_text(json.dumps({k: source[k] for k in ("url", "commit", "license")}, indent=2) + "\n")
                if Path(tmp, "LICENSE").exists():
                    shutil.copy(Path(tmp, "LICENSE"), dest / "LICENSE")
                done += 1
        messages.append(f"{name}: {done} skills installed in {target}.")
        if skipped:
            messages.append(f"  Left alone, because you already have your own: {', '.join(skipped)}.")
    return messages


def _ours(folder: Path, url: str) -> bool:
    try:
        return json.loads((folder / MARK).read_text())["url"] == url
    except (OSError, ValueError, KeyError):
        return False
