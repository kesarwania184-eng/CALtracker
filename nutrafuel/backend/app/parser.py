"""Provider-neutral parser boundary. Never returns nutrition values."""
import re
from typing import Protocol

from .calculator import GRAM_UNITS, UNIT_ALIASES
from .schemas import ParsedCandidate, ParseResponse

LINE = re.compile(r"^\s*(?:[-*•]\s*)?(?P<qty>\d+(?:\.\d+)?)\s*(?P<unit>kg|g|grams?|ml|l|tsp|teaspoons?|tbsp|tablespoons?|cups?|pieces?|pcs?)?\s+(?:of\s+)?(?P<name>[^,(]+?)\s*(?:[,(]\s*(?P<note>[^)]*)\)?)?\s*$", re.I)

UNITS = r"kg|g|grams?|ml|l|tsp|teaspoons?|tbsp|tablespoons?|cups?|pieces?|pcs?"
# Name-first lines such as "rice 150 g", "rice: 150g", "paneer - 200 gram"
LINE_NAME_FIRST = re.compile(
    rf"^\s*(?:[-*•]\s*)?(?P<name>[^\d,:()\-–]+?)\s*[:,\-–]?\s*(?P<qty>\d+(?:\.\d+)?)\s*(?P<unit>{UNITS})?\s*$", re.I)


class RecipeParser(Protocol):
    name: str

    def parse(self, text: str) -> ParseResponse: ...


class RuleBasedParser:
    """No-credential fallback for simple lines like '200 g paneer' or '2 tbsp ghee'."""

    name = "rule-based"

    def parse(self, text: str) -> ParseResponse:
        candidates, unparsed = [], []
        for raw in text.splitlines():
            if not raw.strip():
                continue
            m = LINE.match(raw) or LINE_NAME_FIRST.match(raw)
            if not m:
                unparsed.append(raw.strip())
                continue
            unit = (m.group("unit") or "").lower() or None
            issue = None if (unit in GRAM_UNITS or unit in UNIT_ALIASES) else "This unit isn't supported yet. Please enter grams."
            candidates.append(ParsedCandidate(
                name=m.group("name").strip(), quantity=float(m.group("qty")), unit=unit or "unspecified",
                prep_note=(m.groupdict().get("note") or None), original=raw.strip(), issue=issue))
        return ParseResponse(candidates=candidates, unparsed_lines=unparsed, parser=self.name)


def get_parser() -> RecipeParser:
    # Future: return an AI-backed parser when configured; always fall back to rule-based.
    return RuleBasedParser()
