"""Find which idea a name, link or discount code belongs to."""

import re
from urllib.parse import parse_qsl, unquote_plus, urlsplit

from .store import Idea

UNKNOWN = ""


class Matcher:
    def __init__(self, ideas: dict[str, Idea], prefix: str):
        self.ideas = ideas
        self.aliases = {a.casefold(): i.id for i in ideas.values() for a in i.aliases}
        # An ID counts only as a whole token: PL014 is in "pl014_video", not in "xpl0145".
        self.pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(prefix)}(\d+)(?![A-Za-z0-9])", re.I)
        self.by_number = {}
        for idea_id in ideas:
            token = self.pattern.fullmatch(idea_id)
            if token:
                self.by_number[int(token[1])] = idea_id
        self.unregistered: set[str] = set()

    def text(self, value: str) -> str | None:
        """The idea in one piece of text. None: nothing there. UNKNOWN: there, but not usable."""
        value = unquote_plus(value or "").strip()
        if not value:
            return None
        if value.casefold() in self.aliases:
            return self.aliases[value.casefold()]
        tokens = {int(m[1]): m[0].upper() for m in self.pattern.finditer(value)}
        if not tokens:
            return None
        if len(tokens) > 1:
            return UNKNOWN
        number, token = next(iter(tokens.items()))
        if number not in self.by_number:
            self.unregistered.add(token)
            return UNKNOWN
        return self.by_number[number]

    def first(self, *values: str) -> str:
        """The first value that mentions an idea decides."""
        for value in values:
            found = self.text(value)
            if found is not None:
                return found
        return UNKNOWN

    def spend(self, row: dict) -> str:
        return self.first(row["ad"], row["adset"], row["campaign"])

    def order(self, row: dict) -> str:
        query = dict(parse_qsl(urlsplit(row["url"]).query)) if row["url"] else {}
        return self.first(
            row["idea_hint"], row["code"], row["campaign"], row["content"],
            query.get("utm_campaign", ""), query.get("utm_content", ""),
        )
