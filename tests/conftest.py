import pytest

from idea_ledger.store import Idea, Ledger


@pytest.fixture
def ledger(tmp_path):
    ledger = Ledger.create(tmp_path, prefix="PL", target_cost=50)
    for n, name in ((1, "side view"), (2, "cheaper than a taxi")):
        ledger.save(Idea(f"PL00{n}", name, "active", "q", "commuters", f"angle {n}", "p", "o"))
    return ledger


@pytest.fixture
def write(tmp_path):
    def _write(text, name="file.csv", encoding="utf-8"):
        path = tmp_path / name
        path.write_bytes(text.encode(encoding))
        return path
    return _write
