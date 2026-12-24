from urllib.parse import parse_qs, urlsplit

import pytest

from idea_ledger import LedgerError
from idea_ledger.links import link
from idea_ledger.match import UNKNOWN, Matcher
from idea_ledger.store import Idea

IDEAS = {"PL001": Idea("PL001", "dinner calls", aliases=["DINNER20"]), "PL014": Idea("PL014", "晚餐電話")}


@pytest.mark.parametrize("text,idea", [
    ("PL014_dinner_video_v2", "PL014"), ("meta|sales|pl14-dinner|202610", "PL014"), ("dinner20", "PL001"),
    ("pl001%5Fvideo", "PL001"), ("XPL0145", None), ("PL0145", UNKNOWN), ("pl001 vs pl014", UNKNOWN), ("", None), ("summer sale", None),
])
def test_finding_an_idea(text, idea):
    assert Matcher(IDEAS, "PL").text(text) == idea


def test_unregistered_ids_are_reported():
    m = Matcher(IDEAS, "PL")
    m.text("PL099_x")
    assert m.unregistered == {"PL099"}


def test_code_wins_over_campaign_and_url_is_the_last_resort():
    m = Matcher(IDEAS, "PL")
    row = dict(idea_hint="", code="DINNER20", campaign="pl014", content="", url="")
    assert m.order(row) == "PL001"
    assert m.order({**row, "code": "WELCOME", "campaign": "", "url": "/x?utm_campaign=pl014_y"}) == "PL014"


def test_link_round_trips_and_keeps_existing_query():
    made = link(IDEAS["PL001"], "https://shop.com/p?size=L&utm_source=old#top", "meta", "Video V2")
    parts = urlsplit(made["url"])
    query = parse_qs(parts.query)
    assert query == {"size": ["L"], "utm_source": ["facebook"], "utm_medium": ["paid-social"], "utm_campaign": ["pl001_dinner-calls"], "utm_content": ["video-v2"]}
    assert parts.fragment == "top" and made["ad_name"] == "pl001_dinner-calls_video-v2"
    assert Matcher(IDEAS, "PL").text(made["ad_name"]) == "PL001"


def test_non_latin_and_long_names_still_carry_the_id():
    assert link(IDEAS["PL014"], "https://a.co", "email")["campaign"] == "pl014"
    long = link(Idea("PL001", "word " * 60), "https://a.co", "email", "v" * 80)
    assert len(long["ad_name"]) <= 100 and long["ad_name"].startswith("pl001_")


def test_bad_url():
    with pytest.raises(LedgerError, match="https://"):
        link(IDEAS["PL001"], "shop.com", "meta")
