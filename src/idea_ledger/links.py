"""Tracked links and ad names, following the Ryze UTM rules: lowercase, hyphens inside a value,
100 characters or fewer, and mediums that GA4 puts in a default channel group."""

import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from . import LedgerError
from .store import Idea

CHANNELS = {
    "meta": ("facebook", "paid-social"),
    "instagram-ads": ("instagram", "paid-social"),
    "tiktok-ads": ("tiktok", "paid-social"),
    "linkedin-ads": ("linkedin", "paid-social"),
    "google-ads": ("google", "cpc"),
    "bing-ads": ("bing", "cpc"),
    "email": ("newsletter", "email"),
    "sms": ("sms", "sms"),
    "instagram": ("instagram", "social"),
    "tiktok": ("tiktok", "social"),
    "youtube": ("youtube", "social"),
    "linkedin": ("linkedin", "social"),
    "x": ("x", "social"),
    "reddit": ("reddit", "social"),
    "creator": ("creator", "affiliate"),
    "partner": ("partner", "referral"),
}


def slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def campaign_value(idea: Idea) -> str:
    return "_".join(p for p in (idea.id.lower(), slug(idea.name)) if p)[:100].rstrip("-_")


def link(idea: Idea, url: str, channel: str, variant: str = "") -> dict[str, str]:
    if channel not in CHANNELS:
        raise LedgerError(f"Unknown channel '{channel}'. Choose from: {', '.join(CHANNELS)}.")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise LedgerError(f"'{url}' is not a full web address. It should start with https://.")
    source, medium = CHANNELS[channel]
    campaign = campaign_value(idea)
    ad = "_".join(p for p in (campaign, slug(variant)) if p)[:100].rstrip("-_")
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in ("utm_source", "utm_medium", "utm_campaign", "utm_content")]
    query += [("utm_source", source), ("utm_medium", medium), ("utm_campaign", campaign)]
    if variant:
        query.append(("utm_content", slug(variant)))
    return {"url": urlunsplit(parts._replace(query=urlencode(query))), "ad_name": ad, "campaign": campaign}
